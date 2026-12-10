import { api, label, type FindingDetail, type Item } from './api'
import type { Field, FormSpec } from './ui'

const records = (collection: string) => api<Item[]>(`/records/${collection}`)
export const text = (key: string, title: string, value?: string): Field => ({ key, label: title, value })
export const area = (key: string, title: string): Field => ({ key, label: title, type: 'area' })
export const select = (key: string, title: string, choices: string[], value?: string): Field => ({
  key,
  label: title,
  type: 'select',
  options: choices.map((choice) => ({ value: choice, text: String(label(choice)) })),
  value,
})
export const ref = (
  key: string,
  title: string,
  choices: Item[],
  caption: (item: Item) => string,
  value?: string,
): Field => ({
  key,
  label: title,
  type: 'select',
  options: choices.map((item) => ({ value: item.id, text: caption(item) })),
  value,
})
const optional = (field: Field): Field => ({ ...field, optional: true })
const number = (key: string, title: string, value?: number): Field => ({
  key,
  label: title,
  type: 'number',
  value,
})
const check = (key: string, title: string, value = false): Field => ({
  key,
  label: title,
  type: 'checkbox',
  value,
})
const names = (items: Item[]) => (id?: string) =>
  items.find((item) => item.id === id)?.name || 'Unknown program'
const ecosystems = [
  'wordpress_plugin',
  'wordpress_theme',
  'wordpress_core',
  'npm',
  'dependency',
  'web',
  'api',
]
const split = (value: unknown) =>
  String(value ?? '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
const form = (title: string, path: string, fields: Field[], map?: FormSpec['map']): FormSpec => ({
  title,
  path,
  fields,
  map,
})

export const newProgram = () =>
  form('Register program', '/programs', [text('name', 'Program name'), text('url', 'Official program URL')])

export async function newRule(item?: Item) {
  const [programs, catalog] = await Promise.all([
    records('programs'),
    api<Record<string, string[]>>('/catalog'),
  ])
  if (!programs.length) throw new Error('Register a program before creating its rules.')
  const id = item?.id || programs[0].id
  const allowed = select('allowed_ecosystems', 'Allowed ecosystems', ecosystems)
  const categories = select(
    'eligible_categories',
    'Eligible categories',
    [...new Set([...catalog.software, ...catalog.web])].sort(),
  )
  return form(
    'Record current rules',
    `/programs/${id}/rules`,
    [
      { ...text('source_url', 'Official rules URL'), hint: `Program: ${names(programs)(id)}` },
      text('version', 'Rules revision'),
      { ...allowed, type: 'multi' },
      optional({ ...categories, type: 'multi' }),
      optional({
        ...area('excluded_targets', 'Excluded asset identifiers'),
        hint: 'Enter one exact identifier or origin per line.',
      }),
      area('limitations', 'Scope and review limitations'),
      area('reporting_requirements', 'Reporting requirements'),
      check('verified', 'I checked this revision against the official rules'),
    ],
    (data) => ({ ...data, excluded_targets: split(data.excluded_targets) }),
  )
}

export async function newAsset(engine: 'software' | 'web') {
  const programs = await records('programs')
  if (!programs.length) throw new Error('Register a research program before adding an asset.')
  return form(
    engine === 'software' ? 'Register software release' : 'Register application or API',
    `/engines/${engine}/assets`,
    [
      ref(
        'program_id',
        'Program',
        programs,
        (item) => item.name || '',
        programs.find((item) => item.name === 'Patchstack' && engine === 'software')?.id,
      ),
      select('ecosystem', 'Ecosystem', engine === 'software' ? ecosystems.slice(0, 5) : ecosystems.slice(5)),
      text('name', 'Display name'),
      engine === 'software'
        ? text('identifier', 'Package or plugin identifier')
        : text('origin', 'Application origin'),
      text('version', engine === 'software' ? 'Release version' : 'Release label'),
    ],
  )
}

export async function newAuthorization(asset?: Item) {
  const [assets, rules, programs] = await Promise.all([
    records('assets'),
    records('rules'),
    records('programs'),
  ])
  const eligible = rules.filter(
    (rule) => rule.status === 'verified' && (!asset || rule.program_id === asset.program_id),
  )
  if (!assets.length || !eligible.length)
    throw new Error('Register the asset and verify its current program rules first.')
  return form('Grant review authorization', '/authorizations', [
    ref(
      'asset_id',
      'Exact asset and release',
      asset ? [asset] : assets,
      (item) => `${item.name} · ${item.version}`,
      asset?.id,
    ),
    ref(
      'rule_id',
      'Current rule revision',
      eligible,
      (item) => `${names(programs)(item.program_id)} · ${item.version}`,
      eligible.length === 1 ? eligible[0].id : undefined,
    ),
    { key: 'expires_at', label: 'Expiration (local time)', type: 'date' },
    area('basis', 'Authorization basis'),
  ])
}

export async function newJob(asset?: Item) {
  const [assets, authorizations] = await Promise.all([records('assets'), records('authorizations')])
  const current = authorizations.filter((item) => item.status === 'verified')
  const options = current.filter((item) => !asset || item.asset_id === asset.id)
  if (!options.length)
    throw new Error('Grant a current asset authorization in Research programs before creating a job.')
  const idempotency = crypto.randomUUID()
  return form(
    'New research job',
    '/jobs',
    [
      text('title', 'Review job title'),
      ref(
        'authorization_id',
        'Authorized asset and release',
        options,
        (item) => {
          const match = assets.find((value) => value.id === item.asset_id)
          return `${match?.name} · ${match?.version} · expires ${item.expires_at?.slice(0, 10)}`
        },
        options.length === 1 ? options[0].id : undefined,
      ),
      number('priority', 'Priority (1–5)', 3),
      number('timeout_hours', 'Timeout in hours', 48),
    ],
    (data) => ({
      ...data,
      asset_id: options.find((item) => item.id === data.authorization_id)?.asset_id,
      idempotency_key: idempotency,
    }),
  )
}

export async function newFinding(job?: Item) {
  const [jobs, assets, catalog] = await Promise.all([
    records('jobs'),
    records('assets'),
    api<Record<string, string[]>>('/catalog'),
  ])
  const available = jobs.filter((item) => item.status === 'running' && (!job || item.id === job.id))
  if (!available.length) throw new Error('Start an authorized research job before recording a finding.')
  const engine = job && assets.find((item) => item.id === job.asset_id)?.engine
  const categories = engine ? catalog[engine] : [...new Set([...catalog.software, ...catalog.web])].sort()
  return form('Record candidate finding', '/findings', [
    ref(
      'job_id',
      'Running review job',
      available,
      (item) => item.title || '',
      job?.id ?? (available.length === 1 ? available[0].id : undefined),
    ),
    text('title', 'Finding title'),
    select('category', 'Security classification', categories),
    area('summary', 'Researcher-supplied summary'),
  ])
}

export async function renewAuthorization(job: Item) {
  const current = (await records('authorizations')).filter(
    (item) => item.asset_id === job.asset_id && item.status === 'verified',
  )
  if (!current.length)
    throw new Error('Grant a current authorization for this exact asset and release first.')
  return {
    ...form('Renew review authorization', `/jobs/${job.id}/authorization`, [
      ref(
        'authorization_id',
        'Current authorization',
        current,
        (item) => `Expires ${item.expires_at?.slice(0, 10)} · ${item.id.slice(0, 8)}`,
        current.length === 1 ? current[0].id : undefined,
      ),
    ]),
    method: 'PUT',
  }
}

export const review = (item: FindingDetail): FormSpec => {
  const evidence = ref('evidence_ids', 'Supporting evidence', item.evidence, (row) => row.name || row.id)
  const extra =
    item.status === 'duplicate_review'
      ? [optional(text('source', 'Sources reviewed'))]
      : item.status === 'severity_assessment'
        ? [
            optional(
              select('severity', 'Preliminary severity', [
                'undetermined',
                'none',
                'low',
                'medium',
                'high',
                'critical',
              ]),
            ),
            optional(text('cwe', 'CWE identifier')),
            optional(select('cvss_version', 'CVSS version', ['3.1', '4.0'])),
            optional(area('prerequisites', 'Prerequisites')),
            optional(area('uncertainty', 'Uncertainty')),
          ]
        : []
  return form(
    'Record review decision',
    `/findings/${item.id}/reviews`,
    [
      select('decision', 'Decision', item.options, item.options.length === 1 ? item.options[0] : undefined),
      area('rationale', 'Rationale and observations'),
      ...(item.evidence.length ? [optional({ ...evidence, type: 'multi' })] : []),
      ...extra,
    ],
    (data) => ({ ...data, expected_status: item.status }),
  )
}

export const evidenceForm = (item: Item): FormSpec => ({
  ...form('Attach private evidence', `/findings/${item.id}/evidence`, [
    { key: 'file', label: 'Evidence file (up to 5 MiB)', type: 'file' },
    area('description', 'What this file documents'),
  ]),
  multipart: true,
  action: 'Attach evidence',
})

export const reportForm = (item: Item) =>
  form('Prepare disclosure draft', `/findings/${item.id}/report`, [
    area('environment', 'Research environment and versions'),
    area('remediation', 'Recommended remediation'),
    area('limitations', 'Research limitations'),
    area('disclosure', 'Disclosure notes'),
  ])

export const submissionForm = (item: Item) =>
  form('Record manual submission', `/findings/${item.id}/submission`, [
    text('external_reference', 'Program reference or ticket'),
    area('notes', 'Submission notes'),
  ])

export const submissionStatus = (item: FindingDetail) =>
  form('Update submission', `/submissions/${item.submission?.id}/status`, [
    select('status', 'Program status', item.submission_options),
    area('notes', 'Program update and researcher notes'),
  ])

export async function paymentForm() {
  const submissions = (await records('submissions')).filter((item) =>
    ['accepted', 'resolved', 'cve_assigned', 'reward_pending', 'reward_paid'].includes(item.status || ''),
  )
  if (!submissions.length) throw new Error('Record an accepted program submission before tracking a payment.')
  return form('Record a received payment', '/payments', [
    ref('submission_id', 'Submission', submissions, (item) => item.external_reference || item.id),
    number('amount_minor', 'Amount in minor currency units'),
    text('currency', 'ISO currency (for example USD)'),
    text('reference', 'Payment reference'),
  ])
}

export async function memoryForm(item?: Item) {
  const findings = item ? [item] : await api<Item[]>('/findings')
  return form('Add research note', '/memory', [
    optional(ref('finding_id', 'Related finding', findings, (item) => item.title || item.id, item?.id)),
    select('category', 'Note type', [
      'general',
      'false_positive',
      'duplicate',
      'accepted_feedback',
      'rejected_feedback',
      'evidence_quality',
      'reporting',
      'agent_observation',
      'benchmark',
    ]),
    area('note', 'Research note'),
  ])
}

export const configAgent = (item: Item) =>
  form('Configure review role', `/agents/${item.id}/configuration`, [
    check('enabled', 'Enable the role', item.enabled),
    text('model', 'Configured provider model', item.model),
    number('budget_micros', 'Daily role budget in USD millionths', item.budget_micros),
    number('timeout_seconds', 'Request timeout (1–30 seconds)', item.timeout_seconds),
  ])

export async function agentCheck(item: FindingDetail) {
  const agents = (await api<Item[]>('/agents')).filter(
    (agent) =>
      agent.enabled &&
      agent.stages?.includes(item.status || '') &&
      ['shared', item.asset?.engine].includes(agent.engine),
  )
  if (!agents.length) throw new Error('No enabled review roles match this case stage.')
  return form(
    'Request an advisory checklist',
    '/agents/checks',
    [ref('agent_id', 'Review role', agents, (agent) => agent.name || '')],
    (data) => ({ ...data, finding_id: item.id }),
  )
}
