export interface Identity {
  email: string
  role: 'admin' | 'researcher'
  csrf: string
  demo: boolean
}

export interface Item {
  id: string
  created_at: string
  name?: string
  title?: string
  status?: string
  engine?: string
  ecosystem?: string
  identifier?: string
  version?: string | number
  summary?: string
  severity?: string | null
  program_id?: string
  program_name?: string
  url?: string
  source_url?: string
  category?: string
  asset_id?: string
  rule_id?: string
  job_id?: string
  finding_id?: string
  submission_id?: string
  asset?: Item
  description?: string
  updated_at?: string
  verified_at?: string
  expires_at?: string
  revoked_at?: string
  sha256?: string
  size?: number
  decision?: string
  stage?: string
  rationale?: string
  reviewer_id?: string
  revision?: number
  approved_at?: string
  snapshot?: Record<string, string>
  external_reference?: string
  currency?: string
  amount_minor?: number
  note?: string
  notes?: string
  action?: string
  object_id?: string
  actor_id?: string
  details?: Record<string, string>
  enabled?: boolean
  model?: string
  stages?: string[]
  budget_micros?: number
  timeout_seconds?: number
  provider?: string
  kind?: string
  attempts?: number
  estimated_micros?: number
  input_tokens?: number
  output_tokens?: number
  priority?: number
  deadline?: string
  allowed_ecosystems?: string[]
  excluded_targets?: string[]
  eligible_categories?: string[]
  reporting_requirements?: string
  limitations?: string
  basis?: string
  result?: Record<string, string>
}

export interface FindingDetail extends Item {
  authorized: boolean
  options: string[]
  evidence: Item[]
  reviews: Item[]
  report: Item | null
  submission: Item | null
  submission_options: string[]
  submission_history: Item[]
  agent_runs: Item[]
}

export interface Overview {
  jobs: Record<string, number>
  findings: Record<string, number>
  submissions: Record<string, number>
  engine_counts: Record<string, number>
  earnings_minor: Record<string, number>
  activity: { day: string; findings: number; reviews: number }[]
  stopped: boolean
  demo: boolean
  agent_count: number
  latest_findings: Item[]
  recent_events: Item[]
  usage: Record<string, number>
  metrics: Record<string, number | null>
}

export async function api<T>(
  path: string,
  options?: { method?: string; csrf?: string; data?: object },
): Promise<T> {
  const form = options?.data instanceof FormData
  const response = await fetch(`/api${path}`, {
    method: options?.method ?? 'GET',
    headers: {
      ...(options?.csrf ? { 'X-CSRF-Token': options.csrf } : {}),
      ...(options?.data && !form ? { 'Content-Type': 'application/json' } : {}),
    },
    body: form ? (options.data as FormData) : options?.data ? JSON.stringify(options.data) : undefined,
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    const error = Array.isArray(payload.detail)
      ? payload.detail
          .map(
            (entry: { field: string; message: string }) =>
              `${entry.field.replace('body.', '')} · ${entry.message}`,
          )
          .join(', ')
      : payload.detail
    throw new Error(error || `Request failed (${response.status})`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const label = (value?: string | number | null) =>
  typeof value === 'string'
    ? value.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())
    : (value ?? '—')

export const relative = (value?: string) => {
  if (!value) return '—'
  const minutes = Math.max(0, Math.round((Date.now() - Date.parse(value)) / 60000))
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ago`
  return `${Math.floor(minutes / 1440)}d ago`
}

export const formatTime = (value?: string) => (value ? new Date(value).toLocaleString() : '—')
export const money = (minor: number, currency = 'USD') => {
  const formatter = new Intl.NumberFormat('en', { style: 'currency', currency })
  return formatter.format(minor / 10 ** (formatter.resolvedOptions().maximumFractionDigits ?? 2))
}
