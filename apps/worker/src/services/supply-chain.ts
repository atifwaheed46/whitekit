// Copyright (C) 2026 Keygraph, Inc.
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License version 3
// as published by the Free Software Foundation.

/**
 * Optional supply-chain preflight.
 *
 * The stage is deliberately deterministic: it inspects package manifests,
 * lockfiles, lifecycle scripts, and registry metadata without executing
 * third-party package scripts. Detect-and-remove mode edits only a temporary
 * copy of the repository and uses package-manager flags that disable scripts.
 */

import { execFile } from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import { promisify } from 'node:util';
import { load as parseYaml } from 'js-yaml';
import { INTERNAL_DIR, WORKSPACES_DIR } from '../paths.js';
import type { ActivityLogger } from '../types/activity-logger.js';
import type { SupplyChainInput } from '../types/config.js';
import { ErrorCode } from '../types/errors.js';
import { err, ok, type Result } from '../types/result.js';
import { atomicWrite, ensureDirectory } from '../utils/file-io.js';
import { PentestError } from './error-handling.js';

const execFileAsync = promisify(execFile);

const MAX_PACKAGE_JSON_FILES = 500;
const MAX_LOCKFILES = 100;
const MAX_METADATA_PACKAGES = 100;
const METADATA_CONCURRENCY = 4;
const COMMAND_TIMEOUT_MS = 120_000;
const METADATA_TIMEOUT_MS = 10_000;
const LIFECYCLE_SCRIPT_NAMES = ['preinstall', 'install', 'postinstall', 'prepare'] as const;

const SKIPPED_DIRECTORIES = new Set(['node_modules', '.git', '.whitekit']);

type FindingStatus = 'confirmed' | 'suspicious' | 'needs-review';
type RecommendedAction = 'remove' | 'review';

interface PackageRecord {
  readonly packageName: string;
  readonly version: string;
  readonly direct: boolean;
  readonly manifestPath: string;
  readonly source: 'package.json' | 'package-lock.json' | 'pnpm-lock.yaml';
  readonly dependencyPath: string;
  readonly hasInstallScript?: boolean;
  readonly scripts?: Readonly<Record<string, string>>;
}

interface SupplyChainFinding {
  readonly packageName: string;
  readonly version: string;
  readonly status: FindingStatus;
  readonly direct: boolean;
  readonly manifestPath: string;
  readonly source: PackageRecord['source'];
  readonly dependencyPath: string;
  readonly evidence: readonly string[];
  readonly lifecycleScripts: Readonly<Record<string, string>>;
  readonly recommendedAction: RecommendedAction;
  readonly removed: boolean;
  readonly removalMessage?: string;
}

interface SupplyChainReport {
  readonly schemaVersion: 1;
  readonly generatedAt: string;
  readonly repoPath: string;
  readonly mode: SupplyChainInput['mode'];
  readonly status: 'clean' | 'findings' | 'removed';
  readonly findingCount: number;
  readonly removedCount: number;
  readonly findings: readonly SupplyChainFinding[];
  readonly warnings: readonly string[];
  readonly repair: {
    readonly attempted: boolean;
    readonly repairedRepoPath?: string;
    readonly error?: string;
  };
}

interface SupplyChainPreflightInput {
  readonly repoPath: string;
  readonly sessionId: string;
  readonly auditDir?: string;
  readonly config: SupplyChainInput;
  readonly logger: ActivityLogger;
}

interface SupplyChainPreflightResult {
  readonly repoPath: string;
  readonly reportPath: string;
  readonly status: 'clean' | 'findings' | 'removed';
  readonly findingCount: number;
  readonly removedCount: number;
}

interface RepoFiles {
  readonly packageJsonPaths: readonly string[];
  readonly packageLockPaths: readonly string[];
  readonly pnpmLockPaths: readonly string[];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isSafeSessionId(value: string): boolean {
  return /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}$/.test(value);
}

function readStringRecord(value: unknown): Record<string, string> {
  if (!isRecord(value)) return {};
  const result: Record<string, string> = {};
  for (const [key, item] of Object.entries(value)) {
    if (typeof item === 'string') result[key] = item;
  }
  return result;
}

function sanitizeCommand(command: string): string {
  return command
    .replace(
      /((?:NPM_TOKEN|GITHUB_TOKEN|AWS_[A-Z0-9_]+|[A-Z_]*(?:TOKEN|KEY|SECRET))\s*[=:]\s*)[^\s;]+/gi,
      '$1<redacted>',
    )
    .replace(/(authorization\s*:\s*bearer\s+)\S+/gi, '$1<redacted>')
    .replace(/(https?:\/\/)[^@\s/]+:[^@\s/]+@/gi, '$1<redacted>@');
}

function packageNameFromNodeModulesPath(value: string): string | undefined {
  const marker = 'node_modules/';
  const index = value.lastIndexOf(marker);
  if (index === -1) return undefined;
  const rest = value.slice(index + marker.length);
  const parts = rest.split('/');
  if (parts[0]?.startsWith('@') && parts[1]) return `${parts[0]}/${parts[1]}`;
  return parts[0] || undefined;
}

function packageNameFromPnpmKey(value: string): string | undefined {
  const normalized = value.replace(/^\/+/, '').replace(/\(.*/, '');
  const separator = normalized.lastIndexOf('@');
  if (separator <= 0) return undefined;
  return normalized.slice(0, separator);
}

function packageVersionFromPnpmKey(value: string): string {
  const normalized = value.replace(/^\/+/, '').replace(/\(.*/, '');
  const separator = normalized.lastIndexOf('@');
  if (separator <= 0) return 'unknown';
  return normalized.slice(separator + 1) || 'unknown';
}

function packageNameFromPackageJsonSpec(value: string): string | undefined {
  const trimmed = value.trim();
  if (!trimmed || trimmed.startsWith('git') || trimmed.startsWith('http') || trimmed.startsWith('file:')) {
    return undefined;
  }
  if (trimmed.startsWith('npm:')) {
    const alias = trimmed.slice(4);
    const separator = alias.lastIndexOf('@');
    return separator > 0 ? alias.slice(0, separator) : alias;
  }
  return trimmed;
}

async function findRepoFiles(repoPath: string): Promise<RepoFiles> {
  const packageJsonPaths: string[] = [];
  const packageLockPaths: string[] = [];
  const pnpmLockPaths: string[] = [];

  async function walk(dir: string, depth: number): Promise<void> {
    if (depth > 8) return;

    const entries = await fs.readdir(dir, { withFileTypes: true });
    for (const entry of entries) {
      if (entry.isDirectory()) {
        if (!SKIPPED_DIRECTORIES.has(entry.name)) {
          await walk(path.join(dir, entry.name), depth + 1);
        }
        continue;
      }
      if (!entry.isFile()) continue;
      const fullPath = path.join(dir, entry.name);
      if (entry.name === 'package.json' && packageJsonPaths.length < MAX_PACKAGE_JSON_FILES) {
        packageJsonPaths.push(fullPath);
      } else if (entry.name === 'package-lock.json' && packageLockPaths.length < MAX_LOCKFILES) {
        packageLockPaths.push(fullPath);
      } else if (entry.name === 'pnpm-lock.yaml' && pnpmLockPaths.length < MAX_LOCKFILES) {
        pnpmLockPaths.push(fullPath);
      }
    }
  }

  await walk(repoPath, 0);
  return { packageJsonPaths, packageLockPaths, pnpmLockPaths };
}

async function readPackageJson(
  repoPath: string,
  manifestPath: string,
  logger: ActivityLogger,
): Promise<PackageRecord[]> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(await fs.readFile(manifestPath, 'utf8'));
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    logger.warn('Could not parse package.json during supply-chain detection', {
      manifestPath: path.relative(repoPath, manifestPath),
      error: detail,
    });
    return [];
  }

  if (!isRecord(parsed)) return [];
  const records: PackageRecord[] = [];
  const relativeManifest = path.relative(repoPath, manifestPath).split(path.sep).join('/');
  const dependencyFields = ['dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'] as const;

  for (const field of dependencyFields) {
    const deps = parsed[field];
    if (!isRecord(deps)) continue;
    for (const [packageName, spec] of Object.entries(deps)) {
      if (typeof spec !== 'string') continue;
      const normalizedName = packageNameFromPackageJsonSpec(packageName);
      if (!normalizedName) continue;
      records.push({
        packageName: normalizedName,
        version: spec,
        direct: true,
        manifestPath: relativeManifest,
        source: 'package.json',
        dependencyPath: normalizedName,
      });
    }
  }

  return records;
}

async function readPackageLock(
  repoPath: string,
  lockPath: string,
  logger: ActivityLogger,
): Promise<PackageRecord[]> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(await fs.readFile(lockPath, 'utf8'));
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    logger.warn('Could not parse package-lock.json during supply-chain detection', {
      lockPath: path.relative(repoPath, lockPath),
      error: detail,
    });
    return [];
  }

  if (!isRecord(parsed) || !isRecord(parsed.packages)) return [];
  const records: PackageRecord[] = [];
  const relativeLock = path.relative(repoPath, lockPath).split(path.sep).join('/');

  for (const [entryPath, entryValue] of Object.entries(parsed.packages)) {
    if (!entryPath || !isRecord(entryValue)) continue;
    const packageName = packageNameFromNodeModulesPath(entryPath);
    if (!packageName) continue;
    const version = typeof entryValue.version === 'string' ? entryValue.version : 'unknown';
    records.push({
      packageName,
      version,
      direct: false,
      manifestPath: relativeLock,
      source: 'package-lock.json',
      dependencyPath: packageName,
      ...(typeof entryValue.hasInstallScript === 'boolean' && {
        hasInstallScript: entryValue.hasInstallScript,
      }),
    });
  }

  return records;
}

async function readPnpmLock(
  repoPath: string,
  lockPath: string,
  logger: ActivityLogger,
): Promise<PackageRecord[]> {
  let parsed: unknown;
  try {
    parsed = parseYaml(await fs.readFile(lockPath, 'utf8'));
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    logger.warn('Could not parse pnpm-lock.yaml during supply-chain detection', {
      lockPath: path.relative(repoPath, lockPath),
      error: detail,
    });
    return [];
  }

  if (!isRecord(parsed)) return [];
  const packageEntries = isRecord(parsed.packages) ? parsed.packages : {};
  const snapshotEntries = isRecord(parsed.snapshots) ? parsed.snapshots : {};
  const entries = { ...packageEntries, ...snapshotEntries };
  const records: PackageRecord[] = [];
  const relativeLock = path.relative(repoPath, lockPath).split(path.sep).join('/');

  for (const key of Object.keys(entries)) {
    const packageName = packageNameFromPnpmKey(key);
    if (!packageName) continue;
    records.push({
      packageName,
      version: packageVersionFromPnpmKey(key),
      direct: false,
      manifestPath: relativeLock,
      source: 'pnpm-lock.yaml',
      dependencyPath: packageName,
    });
  }

  return records;
}

function mergePackageRecords(records: readonly PackageRecord[]): PackageRecord[] {
  const directNames = new Set(records.filter((record) => record.direct).map((record) => record.packageName));
  const merged = new Map<string, PackageRecord>();

  for (const record of records) {
    const key = `${record.packageName}@${record.version}:${record.source}:${record.manifestPath}`;
    const existing = merged.get(key);
    if (existing) {
      merged.set(key, {
        ...existing,
        direct: existing.direct || record.direct || directNames.has(record.packageName),
        ...(existing.hasInstallScript === undefined && record.hasInstallScript !== undefined
          ? { hasInstallScript: record.hasInstallScript }
          : {}),
      });
      continue;
    }
    merged.set(key, {
      ...record,
      direct: record.direct || directNames.has(record.packageName),
    });
  }

  return [...merged.values()];
}

function parseRegistryScripts(output: string): Readonly<Record<string, string>> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(output);
  } catch {
    return {};
  }

  if (!isRecord(parsed)) return {};
  if (isRecord(parsed.scripts)) return readStringRecord(parsed.scripts);
  return readStringRecord(parsed);
}

async function fetchRegistryScripts(
  repoPath: string,
  record: PackageRecord,
  logger: ActivityLogger,
): Promise<Readonly<Record<string, string>>> {
  const spec = record.version === 'unknown' ? record.packageName : `${record.packageName}@${record.version}`;
  try {
    const { stdout } = await execFileAsync('npm', ['view', spec, 'scripts', '--json', '--silent'], {
      cwd: repoPath,
      timeout: METADATA_TIMEOUT_MS,
      maxBuffer: 1024 * 1024,
    });
    return parseRegistryScripts(stdout);
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    logger.warn('Could not read registry lifecycle scripts', {
      packageName: record.packageName,
      version: record.version,
      error: detail,
    });
    return {};
  }
}

async function mapWithConcurrency<T, R>(
  values: readonly T[],
  concurrency: number,
  mapper: (value: T) => Promise<R>,
): Promise<R[]> {
  const result: R[] = [];
  let nextIndex = 0;

  async function worker(): Promise<void> {
    while (nextIndex < values.length) {
      const index = nextIndex;
      nextIndex++;
      result[index] = await mapper(values[index] as T);
    }
  }

  await Promise.all(Array.from({ length: Math.min(concurrency, values.length) }, () => worker()));
  return result;
}

async function attachRegistryScripts(
  repoPath: string,
  records: readonly PackageRecord[],
  logger: ActivityLogger,
): Promise<PackageRecord[]> {
  const prioritized = [...records].sort((left, right) => Number(right.direct) - Number(left.direct));
  if (prioritized.length > MAX_METADATA_PACKAGES) {
    logger.warn('Supply-chain metadata scan is capped', {
      packageCount: prioritized.length,
      scannedPackageCount: MAX_METADATA_PACKAGES,
    });
  }
  const selected = prioritized.slice(0, MAX_METADATA_PACKAGES);

  const scripts = await mapWithConcurrency(selected, METADATA_CONCURRENCY, (record) =>
    fetchRegistryScripts(repoPath, record, logger),
  );
  const scriptsByKey = new Map<string, Readonly<Record<string, string>>>();
  selected.forEach((record, index) => {
    scriptsByKey.set(`${record.packageName}@${record.version}:${record.source}:${record.manifestPath}`, scripts[index] ?? {});
  });

  return records.map((record) => {
    const registryScripts = scriptsByKey.get(
      `${record.packageName}@${record.version}:${record.source}:${record.manifestPath}`,
    );
    return registryScripts && Object.keys(registryScripts).length > 0
      ? { ...record, scripts: registryScripts }
      : record;
  });
}

function analyzeScripts(scripts: Readonly<Record<string, string>>): {
  status: FindingStatus;
  evidence: readonly string[];
} {
  const evidence: string[] = [];
  let status: FindingStatus = 'needs-review';

  for (const [scriptName, command] of Object.entries(scripts)) {
    evidence.push(`${scriptName}: ${sanitizeCommand(command)}`);

    const confirmed =
      /(?:curl|wget)[^\n]*(?:\|\s*(?:ba)?sh\b|python\b|node\b)/i.test(command) ||
      /\/dev\/tcp\//i.test(command) ||
      /\bnc\b[^\n]*\s-e\b/i.test(command) ||
      /base64\s+(?:-d|--decode)/i.test(command) ||
      /rm\s+-rf\s+\/(?:\s|$)/i.test(command);
    if (confirmed) {
      status = 'confirmed';
      evidence.push(`Confirmed malicious command pattern in ${scriptName}`);
      continue;
    }

    const suspicious =
      /(?:curl|wget|https?:\/\/)/i.test(command) ||
      /process\.env|aws_|npm_token|github_token|ssh|credential/i.test(command) ||
      /child_process|exec\(|spawn\(|node\s+-e|bash\s+-c|powershell/i.test(command) ||
      /fs\.(?:write|unlink|chmod)|chmod|rm\s+-rf/i.test(command);
    if (suspicious && status !== 'confirmed') {
      status = 'suspicious';
      evidence.push(`Suspicious command pattern in ${scriptName}`);
    }
  }

  return { status, evidence };
}

function findingFromRecord(record: PackageRecord): SupplyChainFinding | null {
  const scripts = Object.fromEntries(
    LIFECYCLE_SCRIPT_NAMES.flatMap((name) => {
      const command = record.scripts?.[name];
      return command ? [[name, sanitizeCommand(command)] as const] : [];
    }),
  );
  const hasLifecycleScript = Object.keys(scripts).length > 0;
  const hasInstallScript = record.hasInstallScript === true;

  if (!hasLifecycleScript && !hasInstallScript) return null;

  const analysis = analyzeScripts(scripts);
  let status = analysis.status;
  const evidence = [...analysis.evidence];

  if (hasInstallScript && !hasLifecycleScript) {
    status = 'needs-review';
    evidence.push('Lockfile marks the package as having an install script');
  }

  const recommendedAction: RecommendedAction = status === 'confirmed' ? 'remove' : 'review';
  return {
    packageName: record.packageName,
    version: record.version,
    status,
    direct: record.direct,
    manifestPath: record.manifestPath,
    source: record.source,
    dependencyPath: record.dependencyPath,
    evidence,
    lifecycleScripts: scripts,
    recommendedAction,
    removed: false,
  };
}

function renderMarkdown(report: SupplyChainReport): string {
  const lines = [
    '# Supply-chain preflight',
    '',
    `- Status: ${report.status}`,
    `- Mode: ${report.mode}`,
    `- Findings: ${report.findingCount}`,
    `- Removed: ${report.removedCount}`,
    '',
  ];

  if (report.findings.length === 0) {
    lines.push('No suspicious third-party lifecycle scripts were detected.');
  } else {
    lines.push('| Package | Version | Status | Direct | Action |');
    lines.push('| --- | --- | --- | --- | --- |');
    for (const finding of report.findings) {
      lines.push(
        `| ${finding.packageName} | ${finding.version} | ${finding.status} | ${finding.direct ? 'yes' : 'no'} | ${finding.recommendedAction} |`,
      );
    }
    lines.push('');
    for (const finding of report.findings) {
      lines.push(`## ${finding.packageName}@${finding.version}`);
      lines.push('');
      lines.push(`- Status: ${finding.status}`);
      lines.push(`- Direct dependency: ${finding.direct ? 'yes' : 'no'}`);
      lines.push(`- Source: ${finding.source}`);
      lines.push(`- Manifest: ${finding.manifestPath}`);
      lines.push(`- Removed: ${finding.removed ? 'yes' : 'no'}`);
      if (finding.removalMessage) lines.push(`- Removal: ${finding.removalMessage}`);
      lines.push('- Evidence:');
      for (const evidence of finding.evidence) lines.push(`  - ${evidence}`);
      lines.push('');
    }
  }

  if (report.warnings.length > 0) {
    lines.push('## Warnings');
    lines.push('');
    for (const warning of report.warnings) lines.push(`- ${warning}`);
  }

  return `${lines.join('\n')}\n`;
}

async function writeReport(
  auditDir: string,
  sessionId: string,
  report: SupplyChainReport,
): Promise<string> {
  const reportDir = path.join(auditDir, sessionId, INTERNAL_DIR, 'supply-chain');
  await ensureDirectory(reportDir);
  const jsonPath = path.join(reportDir, 'report.json');
  const markdownPath = path.join(reportDir, 'report.md');
  await atomicWrite(jsonPath, report);
  await atomicWrite(markdownPath, renderMarkdown(report));
  return markdownPath;
}

function packageManagerAt(packageLockExists: boolean, pnpmLockExists: boolean): 'npm' | 'pnpm' | null {
  if (pnpmLockExists) return 'pnpm';
  if (packageLockExists) return 'npm';
  return null;
}

async function runPackageManager(
  cwd: string,
  packageManager: 'npm' | 'pnpm',
  command: 'remove' | 'install',
  packageName?: string,
): Promise<void> {
  if (packageManager === 'npm') {
    const args =
      command === 'remove'
        ? ['uninstall', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund', packageName ?? '']
        : ['install', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund'];
    await execFileAsync('npm', args.filter(Boolean), {
      cwd,
      timeout: COMMAND_TIMEOUT_MS,
      maxBuffer: 2 * 1024 * 1024,
    });
    return;
  }

  const args =
    command === 'remove'
      ? ['remove', '--lockfile-only', '--ignore-scripts', packageName ?? '']
      : ['install', '--lockfile-only', '--ignore-scripts'];
  await execFileAsync(
    'npm',
    ['exec', '--yes', '--ignore-scripts', '--package=pnpm@10.33.0', '--', 'pnpm', ...args.filter(Boolean)],
    {
      cwd,
      timeout: COMMAND_TIMEOUT_MS,
      maxBuffer: 2 * 1024 * 1024,
    },
  );
}

async function packageAbsent(
  repoPath: string,
  packageName: string,
  packageLockExists: boolean,
  pnpmLockExists: boolean,
): Promise<boolean> {
  const manifestPath = path.join(repoPath, 'package.json');
  try {
    const manifest = JSON.parse(await fs.readFile(manifestPath, 'utf8')) as unknown;
    if (isRecord(manifest)) {
      for (const field of ['dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies']) {
        const deps = manifest[field];
        if (isRecord(deps) && deps[packageName] !== undefined) return false;
      }
    }
  } catch {
    return false;
  }

  if (packageLockExists) {
    try {
      const lock = JSON.parse(await fs.readFile(path.join(repoPath, 'package-lock.json'), 'utf8')) as unknown;
      if (JSON.stringify(lock).includes(packageName)) return false;
    } catch {
      return false;
    }
  }

  if (pnpmLockExists) {
    try {
      const lock = parseYaml(await fs.readFile(path.join(repoPath, 'pnpm-lock.yaml'), 'utf8')) as unknown;
      if (JSON.stringify(lock).includes(packageName)) return false;
    } catch {
      return false;
    }
  }

  return true;
}

async function repairRepository(
  repoPath: string,
  sessionId: string,
  auditDir: string,
  findings: readonly SupplyChainFinding[],
): Promise<{ repairedRepoPath: string; removedCount: number }> {
  const repairRoot = path.join(auditDir, sessionId, INTERNAL_DIR, 'supply-chain-repair');
  await fs.rm(repairRoot, { recursive: true, force: true });
  await fs.mkdir(repairRoot, { recursive: true });
  await fs.cp(repoPath, repairRoot, {
    recursive: true,
    filter: (source) => {
      const relative = path.relative(repoPath, source);
      if (!relative) return true;
      return !relative.split(path.sep).some((segment) => SKIPPED_DIRECTORIES.has(segment));
    },
  });

  const packageLockExists = await fs
    .access(path.join(repairRoot, 'package-lock.json'))
    .then(() => true)
    .catch(() => false);
  const pnpmLockExists = await fs
    .access(path.join(repairRoot, 'pnpm-lock.yaml'))
    .then(() => true)
    .catch(() => false);
  const packageManager = packageManagerAt(packageLockExists, pnpmLockExists);
  if (!packageManager) {
    throw new PentestError(
      'Supply-chain removal requires npm or pnpm lockfiles',
      'config',
      false,
      { repoPath, packageLockExists, pnpmLockExists },
      ErrorCode.SUPPLY_CHAIN_REPAIR_FAILED,
    );
  }

  let removedCount = 0;
  for (const finding of findings) {
    if (finding.status !== 'confirmed' || !finding.direct) continue;
    await runPackageManager(repairRoot, packageManager, 'remove', finding.packageName);
    await runPackageManager(repairRoot, packageManager, 'install');
    const absent = await packageAbsent(repairRoot, finding.packageName, packageLockExists, pnpmLockExists);
    if (!absent) {
      throw new PentestError(
        `Package ${finding.packageName} remained after repair`,
        'validation',
        false,
        { packageName: finding.packageName, repoPath: repairRoot },
        ErrorCode.SUPPLY_CHAIN_REPAIR_FAILED,
      );
    }
    removedCount++;
  }

  return { repairedRepoPath: repairRoot, removedCount };
}

export async function runSupplyChainPreflight(
  input: SupplyChainPreflightInput,
): Promise<Result<SupplyChainPreflightResult, PentestError>> {
  const { repoPath, sessionId, auditDir = WORKSPACES_DIR, config, logger } = input;
  if (!isSafeSessionId(sessionId)) {
    return err(
      new PentestError(
        'Invalid supply-chain workspace identifier',
        'config',
        false,
        { sessionId },
        ErrorCode.SUPPLY_CHAIN_DETECTION_FAILED,
      ),
    );
  }
  const warnings: string[] = [];
  let files: RepoFiles;
  try {
    files = await findRepoFiles(repoPath);
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    return err(
      new PentestError(
        `Supply-chain detection failed: ${detail}`,
        'filesystem',
        false,
        { repoPath, sessionId, detail },
        ErrorCode.SUPPLY_CHAIN_DETECTION_FAILED,
      ),
    );
  }
  const records: PackageRecord[] = [];

  for (const manifestPath of files.packageJsonPaths) {
    records.push(...(await readPackageJson(repoPath, manifestPath, logger)));
  }
  for (const lockPath of files.packageLockPaths) {
    records.push(...(await readPackageLock(repoPath, lockPath, logger)));
  }
  for (const lockPath of files.pnpmLockPaths) {
    records.push(...(await readPnpmLock(repoPath, lockPath, logger)));
  }

  const merged = mergePackageRecords(records);
  const withScripts = await attachRegistryScripts(repoPath, merged, logger);
  const findings = withScripts
    .map(findingFromRecord)
    .filter((finding): finding is SupplyChainFinding => finding !== null);

  let repairedRepoPath = repoPath;
  let removedCount = 0;
  let repairError: string | undefined;
  let repairAttempted = false;

  if (config.mode === 'detect-and-remove') {
    const removable = findings.filter((finding) => finding.status === 'confirmed' && finding.direct);
    if (removable.length > 0) {
      repairAttempted = true;
      try {
        const repair = await repairRepository(repoPath, sessionId, auditDir, removable);
        repairedRepoPath = repair.repairedRepoPath;
        removedCount = repair.removedCount;
      } catch (error) {
        const detail = error instanceof Error ? error.message : String(error);
        repairError = sanitizeCommand(detail);
        logger.error('Supply-chain repair failed', { error: repairError });
      }
    }
  }

  const updatedFindings = findings.map((finding) => {
    if (finding.status !== 'confirmed' || !finding.direct || config.mode !== 'detect-and-remove') return finding;
    if (repairError) {
      return { ...finding, removalMessage: `Removal failed: ${repairError}` };
    }
    return { ...finding, removed: true, removalMessage: 'Removed from the repair copy' };
  });

  const status =
    removedCount > 0 ? 'removed' : updatedFindings.length > 0 ? 'findings' : 'clean';
  const report: SupplyChainReport = {
    schemaVersion: 1,
    generatedAt: new Date().toISOString(),
    repoPath,
    mode: config.mode,
    status,
    findingCount: updatedFindings.length,
    removedCount,
    findings: updatedFindings,
    warnings,
    repair: {
      attempted: repairAttempted,
      ...(repairedRepoPath !== repoPath && { repairedRepoPath }),
      ...(repairError && { error: repairError }),
    },
  };
  let reportPath: string;
  try {
    reportPath = await writeReport(auditDir, sessionId, report);
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    return err(
      new PentestError(
        `Supply-chain report write failed: ${detail}`,
        'filesystem',
        false,
        { repoPath, sessionId, detail },
        ErrorCode.SUPPLY_CHAIN_DETECTION_FAILED,
      ),
    );
  }

  if (repairError) {
    return err(
      new PentestError(
        `Supply-chain repair failed: ${repairError}`,
        'validation',
        false,
        { repoPath, sessionId, reportPath, repairError },
        ErrorCode.SUPPLY_CHAIN_REPAIR_FAILED,
      ),
    );
  }

  return ok({
    repoPath: repairedRepoPath,
    reportPath,
    status,
    findingCount: updatedFindings.length,
    removedCount,
  });
}
