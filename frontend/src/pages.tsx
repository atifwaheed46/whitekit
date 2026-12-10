import { type ReactNode, useEffect, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  CircleStop,
  ClipboardCheck,
  CodeXml,
  FileText,
  Globe2,
  Plus,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import {
  api,
  formatTime,
  label,
  money,
  relative,
  type FindingDetail,
  type Identity,
  type Item,
  type Overview,
} from './api'
import * as forms from './forms'
import { Chart } from './overview'
import {
  Badge,
  Empty,
  ErrorBox,
  FilterBar,
  FindingsTable,
  type FormSpec,
  LinkButton,
  PageHeader,
  Table,
} from './ui'

type Open = (spec: FormSpec | Promise<FormSpec>) => void
type Mutate = (path: string, data?: object, method?: string) => Promise<void>
type Go = (path: string) => void

function useLoad<T>(path: string, revision: number) {
  const [state, setState] = useState<{ data?: T; error?: string; path?: string }>({})
  useEffect(() => {
    let active = true
    api<T>(path)
      .then((data) => {
        if (active) setState({ data, path })
      })
      .catch((error) => {
        if (active) setState({ error: String(error.message), path })
      })
    return () => {
      active = false
    }
  }, [path, revision])
  return state.path === path ? state : {}
}

const button = (text: string, action: () => void, major = false) => (
  <button className={`button ${major ? 'primary' : 'small'}`} onClick={action}>
    {major && <Plus size={16} />}
    {text}
  </button>
)
const name = (item: Item) => item.title || item.name || item.external_reference || item.id.slice(0, 8)
const rows = (items: Item[], query: string) =>
  items.filter((item) => JSON.stringify(item).toLowerCase().includes(query.trim().toLowerCase()))
const step = (item: Item, go: Go) => button('Open finding', () => go(`/findings/${item.finding_id}`))
const readable = (value?: string) => (value ? String(label(value)) : '—')
const editableEvidence = [
  'candidate',
  'evidence_pending',
  'evidence_review',
  'validation_pending',
  'validation_approved',
  'insufficient_evidence',
  'validation_failed',
  'needs_researcher_review',
]
const actions: Record<string, string[]> = {
  queued: ['start', 'cancel'],
  running: ['pause', 'complete', 'cancel'],
  paused: ['resume', 'cancel'],
  timed_out: ['retry', 'cancel'],
}

export function FindingsPage({
  go,
  open,
  revision,
  initialQuery,
}: {
  go: Go
  open: Open
  revision: number
  initialQuery: string
}) {
  const state = useLoad<Item[]>('/findings', revision)
  const [query, setQuery] = useState(initialQuery)
  useEffect(() => setQuery(initialQuery), [initialQuery])
  const visible = rows(state.data || [], query)
  return (
    <>
      <PageHeader
        title="Findings"
        description="Track candidates, evidence reviews, and disclosure decisions."
        action={button('New finding', () => open(forms.newFinding()), true)}
      />
      {state.error ? (
        <ErrorBox message={state.error} />
      ) : (
        <div className="panel">
          <FilterBar count={visible.length} query={query} setQuery={setQuery} />
          <FindingsTable rows={visible} go={go} />
        </div>
      )}
    </>
  )
}

export function DetailPage({
  id,
  go,
  open,
  revision,
  demo,
}: {
  id: string
  go: Go
  open: Open
  revision: number
  demo: boolean
}) {
  const state = useLoad<FindingDetail>(`/findings/${id}`, revision)
  if (state.error) return <ErrorBox message={state.error} />
  const item = state.data
  if (!item) return <p className="muted">Loading finding…</p>
  return (
    <>
      <button className="back" onClick={() => go('/findings')}>
        <ArrowLeft size={16} />
        Findings
      </button>
      <PageHeader
        title={item.title || 'Finding'}
        description={`${item.asset?.name} · ${item.asset?.version} · ${item.program_name}`}
        action={<Badge value={item.status} />}
      />
      <div className="detail-summary panel">
        <p>{item.summary}</p>
        <div className="detail-fields">
          <div>
            <small>Classification</small>
            <strong>{item.category}</strong>
          </div>
          <div>
            <small>Preliminary severity</small>
            <Badge value={item.severity} />
          </div>
          <div>
            <small>Scope authorization</small>
            <Badge value={item.authorized ? 'verified' : 'out_of_scope'} />
          </div>
          <div>
            <small>Finding ID</small>
            <code>{item.id}</code>
          </div>
        </div>
      </div>
      <div className="detail-actions">
        {item.options.length > 0 && button('Record review decision', () => open(forms.review(item)), true)}
        {editableEvidence.includes(item.status || '') && (
          <button className="button" onClick={() => open(forms.evidenceForm(item))}>
            <Upload size={16} />
            Attach evidence
          </button>
        )}
        {item.status === 'report_draft' && button('Prepare report', () => open(forms.reportForm(item)), true)}
        {item.status === 'approved_for_manual_submission' &&
          button('Record manual submission', () => open(forms.submissionForm(item)), true)}
        {item.submission_options.length > 0 &&
          button('Update submission', () => open(forms.submissionStatus(item)))}
        {button('Add research note', () => open(forms.memoryForm(item)))}
        {!demo && button('Request checklist', () => open(forms.agentCheck(item)))}
      </div>
      <div className="detail-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Private evidence</h2>
              <p>Attachments and integrity checks</p>
            </div>
            <ShieldCheck size={18} className="muted" />
          </div>
          <Table
            rows={item.evidence}
            columns={[
              {
                title: 'Attachment',
                value: (row) => (
                  <div className="stack">
                    <strong>{row.name}</strong>
                    <small>{row.description}</small>
                    <code title={row.sha256}>{row.sha256?.slice(0, 18)}…</code>
                  </div>
                ),
              },
              {
                title: 'Download',
                value: (row) => <LinkButton href={`/api/evidence/${row.id}/file`}>Download</LinkButton>,
              },
            ]}
          />
        </section>
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Review history</h2>
              <p>Recorded decisions and reviewer attribution</p>
            </div>
            <ClipboardCheck size={18} className="muted" />
          </div>
          {!item.reviews.length ? (
            <Empty />
          ) : (
            <div className="notes-list">
              {item.reviews.map((row) => (
                <article key={row.id}>
                  <strong>{label(row.stage)}</strong>
                  <Badge value={row.decision} />
                  <p>{row.rationale}</p>
                  {Object.entries(row.details || {}).map(([key, value]) => (
                    <small key={key}>
                      {label(key)} · {value}
                    </small>
                  ))}
                  <small>
                    {formatTime(row.created_at)} · Reviewer {row.reviewer_id?.slice(0, 8)}
                  </small>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
      {item.report && (
        <section className="panel detail-section">
          <div className="panel-heading">
            <div>
              <h2>Disclosure report</h2>
              <p>
                Revision {item.report.revision} · {item.report.approved_at ? 'Approved' : 'Draft'}
              </p>
            </div>
            <div className="inline">
              {['md', 'html', 'pdf'].map((format) => (
                <LinkButton key={format} href={`/api/reports/${item.report?.id}/export/${format}`}>
                  {format.toUpperCase()}
                </LinkButton>
              ))}
            </div>
          </div>
          <div className="notes-list report-preview">
            {Object.entries(item.report.snapshot || {}).map(([heading, value]) => (
              <article key={heading}>
                <strong>{heading}</strong>
                <p>{value}</p>
              </article>
            ))}
          </div>
        </section>
      )}
      {item.submission && (
        <section className="panel detail-section">
          <div className="panel-heading">
            <div>
              <h2>Submission history</h2>
              <p>{item.submission.external_reference}</p>
            </div>
            <Badge value={item.submission.status} />
          </div>
          <div className="notes-list">
            {item.submission_history.map((row) => (
              <article key={row.id}>
                <Badge value={row.status} />
                <p>{row.notes}</p>
                <small>{formatTime(row.created_at)}</small>
              </article>
            ))}
          </div>
        </section>
      )}
      {item.agent_runs.length > 0 && (
        <section className="panel detail-section">
          <div className="panel-heading">
            <h2>Checklist runs</h2>
          </div>
          <Table
            rows={item.agent_runs}
            columns={[
              { title: 'Status', value: (row) => <Badge value={row.status} /> },
              { title: 'Advisory result', value: (row) => label(row.result?.decision) },
              { title: 'Requested', value: (row) => formatTime(row.created_at) },
            ]}
          />
        </section>
      )}
    </>
  )
}

export function EnginePage({
  engine,
  open,
  revision,
  admin,
}: {
  engine: 'software' | 'web'
  open: Open
  revision: number
  admin: boolean
}) {
  const state = useLoad<Item[]>('/records/assets', revision)
  const assets = state.data?.filter((item) => item.engine === engine) || []
  const software = engine === 'software'
  return (
    <>
      <PageHeader
        title={software ? 'Software review' : 'Website & API review'}
        description={
          software
            ? 'Review evidence for registered WordPress releases, npm packages, and dependencies.'
            : 'Review website files and other evidence for registered websites and APIs.'
        }
        action={button('Register asset', () => open(forms.newAsset(engine)), true)}
      />
      {state.error && <ErrorBox message={state.error} />}
      <div className="panel">
        <div className="panel-heading">
          <div>
            <h2>Registered assets</h2>
            <p>Exact assets and releases used for scope decisions</p>
          </div>
          {software ? <CodeXml size={19} /> : <Globe2 size={19} />}
        </div>
        <Table
          rows={assets}
          columns={[
            {
              title: 'Asset',
              value: (item) => (
                <div className="stack">
                  <strong>{item.name}</strong>
                  <small>{item.identifier}</small>
                </div>
              ),
            },
            { title: 'Ecosystem', value: (item) => label(item.ecosystem) },
            { title: 'Version', value: (item) => <code>{item.version}</code> },
            {
              title: 'Actions',
              value: (item) => (
                <div className="inline">
                  {admin && button('Authorize', () => open(forms.newAuthorization(item)))}
                  {button('New job', () => open(forms.newJob(item)))}
                </div>
              ),
            },
          ]}
        />
      </div>
    </>
  )
}

export function ProgramsPage({
  open,
  mutate,
  revision,
  admin,
}: {
  open: Open
  mutate: Mutate
  revision: number
  admin: boolean
}) {
  const programs = useLoad<Item[]>('/records/programs', revision)
  const rules = useLoad<Item[]>('/records/rules', revision)
  const assets = useLoad<Item[]>('/records/assets', revision)
  const authorizations = useLoad<Item[]>('/records/authorizations', revision)
  const error = programs.error || rules.error || assets.error || authorizations.error
  const program = (id?: string) => programs.data?.find((value) => value.id === id)?.name || '—'
  const asset = (id?: string) => assets.data?.find((value) => value.id === id)
  return (
    <>
      <PageHeader
        title="Research programs"
        description="Register official rules, document eligibility, and grant asset-specific review scope."
        action={admin ? button('Register program', () => open(forms.newProgram()), true) : undefined}
      />
      {error && <ErrorBox message={error} />}
      <section className="panel detail-section">
        <div className="panel-heading">
          <h2>Programs</h2>
        </div>
        <Table
          rows={programs.data || []}
          columns={[
            { title: 'Program', value: (item) => <strong>{item.name}</strong> },
            { title: 'Official URL', value: (item) => item.url },
            {
              title: 'Rules',
              value: (item) => (admin ? button('Record rules', () => open(forms.newRule(item))) : '—'),
            },
          ]}
        />
      </section>
      <section className="panel detail-section">
        <div className="panel-heading">
          <h2>Rules revisions</h2>
        </div>
        <Table
          rows={rules.data || []}
          columns={[
            { title: 'Program', value: (item) => program(item.program_id) },
            { title: 'Revision', value: (item) => item.version },
            {
              title: 'Recorded verification',
              value: (item) => (
                <div className="stack">
                  <Badge value={item.status} />
                  {item.verified_at && <small>{formatTime(item.verified_at)}</small>}
                </div>
              ),
            },
            {
              title: 'Scope and requirements',
              value: (item) => (
                <details>
                  <summary>View rules</summary>
                  <div className="stack">
                    <small>{item.source_url}</small>
                    <small>{item.allowed_ecosystems?.map(label).join(', ')}</small>
                    <small>Exclusions: {item.excluded_targets?.join(', ') || 'None recorded'}</small>
                    <small>
                      Eligible categories: {item.eligible_categories?.join(', ') || 'None recorded'}
                    </small>
                    <small>{item.limitations}</small>
                    <small>{item.reporting_requirements}</small>
                  </div>
                </details>
              ),
            },
          ]}
        />
      </section>
      <section className="panel detail-section">
        <div className="panel-heading">
          <h2>Review authorizations</h2>
          {admin && button('Grant authorization', () => open(forms.newAuthorization()))}
        </div>
        <Table
          rows={authorizations.data || []}
          columns={[
            {
              title: 'Asset',
              value: (item) => (
                <div className="stack">
                  <strong>
                    {asset(item.asset_id)?.name} · {asset(item.asset_id)?.version}
                  </strong>
                  <small>{item.basis}</small>
                </div>
              ),
            },
            { title: 'Expiration', value: (item) => formatTime(item.expires_at) },
            { title: 'Status', value: (item) => <Badge value={item.status} /> },
            {
              title: 'Action',
              value: (item) =>
                !item.revoked_at && admin
                  ? button('Revoke', () => {
                      void mutate(`/authorizations/${item.id}/revoke`)
                    })
                  : '—',
            },
          ]}
        />
      </section>
    </>
  )
}

export function JobsPage({
  open,
  mutate,
  revision,
  admin,
}: {
  open: Open
  mutate: Mutate
  revision: number
  admin: boolean
}) {
  const state = useLoad<Item[]>('/records/jobs', revision)
  const assets = useLoad<Item[]>('/records/assets', revision)
  const [query, setQuery] = useState('')
  const visible = rows(state.data || [], query)
  return (
    <>
      <PageHeader
        title="Research jobs"
        description="Schedule and track authorized, researcher-controlled evidence review."
        action={button('New research job', () => open(forms.newJob()), true)}
      />
      {state.error ? (
        <ErrorBox message={state.error} />
      ) : (
        <div className="panel">
          <FilterBar count={visible.length} query={query} setQuery={setQuery} />
          <Table
            rows={visible}
            columns={[
              {
                title: 'Job',
                value: (item) => (
                  <div className="stack">
                    <strong>{item.title}</strong>
                    <small>{assets.data?.find((row) => row.id === item.asset_id)?.name}</small>
                  </div>
                ),
              },
              { title: 'State', value: (item) => <Badge value={item.status} /> },
              { title: 'Priority', value: (item) => item.priority },
              { title: 'Deadline', value: (item) => formatTime(item.deadline) },
              {
                title: 'Actions',
                value: (item) => (
                  <div className="inline">
                    {(actions[item.status || ''] || []).map((action) => (
                      <button
                        key={action}
                        className="button small"
                        onClick={() => {
                          void mutate(`/jobs/${item.id}/actions`, { action })
                        }}
                      >
                        {label(action)}
                      </button>
                    ))}
                    {item.status === 'running' && button('Add finding', () => open(forms.newFinding(item)))}
                    {admin && button('Renew authorization', () => open(forms.renewAuthorization(item)))}
                  </div>
                ),
              },
            ]}
          />
        </div>
      )}
    </>
  )
}

const collectionNames: Record<string, [string, string]> = {
  evidence: ['Evidence', 'Private, checksum-verified case attachments.'],
  reviews: ['Validation records', 'Researcher-recorded approvals, outcomes, and supporting observations.'],
  reports: ['Reports', 'Versioned responsible disclosure drafts and approvals.'],
  submissions: ['Submissions', 'Manually recorded disclosures and subsequent program decisions.'],
  payments: ['Bounty tracking', 'Payments received and attributed to a recorded submission.'],
  memory: ['Research memory', 'Document review lessons and feedback for future cases.'],
  audit: ['Audit logs', 'Attributed workspace events and their timestamps.'],
  notifications: ['Notifications', 'Telegram delivery records and retry status.'],
}

export function RecordsPage({
  collection,
  go,
  open,
  revision,
}: {
  collection: string
  go: Go
  open: Open
  revision: number
}) {
  const state = useLoad<Item[]>(`/records/${collection}`, revision)
  const [query, setQuery] = useState('')
  const [title, subtitle] = collectionNames[collection]
  const visible = rows(
    state.data?.filter((item) => collection !== 'reviews' || item.stage?.startsWith('validation_')) || [],
    query,
  )
  const date = { title: 'Recorded', value: (item: Item) => formatTime(item.created_at) }
  const jump = { title: 'Case', value: (item: Item) => (item.finding_id ? step(item, go) : '—') }
  const columns = {
    evidence: [
      {
        title: 'File',
        value: (item: Item) => (
          <div className="stack">
            <strong>{item.name}</strong>
            <small>{item.description}</small>
          </div>
        ),
      },
      { title: 'Size', value: (item: Item) => `${item.size} B` },
      jump,
      {
        title: 'Export',
        value: (item: Item) => <LinkButton href={`/api/evidence/${item.id}/file`}>Download</LinkButton>,
      },
    ],
    reviews: [
      { title: 'Stage', value: (item: Item) => readable(item.stage) },
      { title: 'Decision', value: (item: Item) => <Badge value={item.decision} /> },
      { title: 'Rationale', value: (item: Item) => item.rationale },
      date,
      jump,
    ],
    reports: [
      { title: 'Report', value: (item: Item) => item.snapshot?.Title },
      { title: 'Revision', value: (item: Item) => item.revision },
      { title: 'State', value: (item: Item) => <Badge value={item.approved_at ? 'approved' : 'draft'} /> },
      jump,
      {
        title: 'Export',
        value: (item: Item) => <LinkButton href={`/api/reports/${item.id}/export/pdf`}>PDF</LinkButton>,
      },
    ],
    submissions: [
      { title: 'Program reference', value: name },
      { title: 'Status', value: (item: Item) => <Badge value={item.status} /> },
      date,
      jump,
    ],
    payments: [
      { title: 'Received', value: (item: Item) => money(item.amount_minor || 0, item.currency) },
      { title: 'Submission ID', value: (item: Item) => item.submission_id },
      date,
    ],
    memory: [
      { title: 'Category', value: (item: Item) => readable(item.category) },
      { title: 'Research note', value: (item: Item) => item.note },
      date,
      jump,
    ],
    audit: [
      { title: 'Event', value: (item: Item) => item.action },
      { title: 'Record', value: (item: Item) => <code>{item.object_id}</code> },
      { title: 'Actor', value: (item: Item) => <code>{item.actor_id?.slice(0, 8) || 'System'}</code> },
      {
        title: 'Details',
        value: (item: Item) =>
          Object.entries(item.details || {})
            .map(([key, value]) => `${label(key)}: ${value}`)
            .join(' · '),
      },
      date,
    ],
    notifications: [
      { title: 'Event', value: (item: Item) => readable(item.kind) },
      { title: 'Status', value: (item: Item) => <Badge value={item.status} /> },
      { title: 'Attempts', value: (item: Item) => item.attempts },
      date,
    ],
  }[collection] || [date]
  return (
    <>
      <PageHeader
        title={title}
        description={subtitle}
        action={
          collection === 'memory'
            ? button('Add research note', () => open(forms.memoryForm()), true)
            : collection === 'payments'
              ? button('Record payment', () => open(forms.paymentForm()), true)
              : undefined
        }
      />
      {state.error ? (
        <ErrorBox message={state.error} />
      ) : (
        <div className="panel">
          <FilterBar count={visible.length} query={query} setQuery={setQuery} />
          <Table rows={visible} columns={columns} />
        </div>
      )}
    </>
  )
}

export function AgentsPage({ revision, open, admin }: { revision: number; open: Open; admin: boolean }) {
  const state = useLoad<Item[]>('/agents', revision)
  const [query, setQuery] = useState('')
  const visible = rows(state.data || [], query)
  return (
    <>
      <PageHeader
        title="AI agents"
        description="Configure advisory checklist roles, model limits, and permitted review stages."
      />
      {state.error ? (
        <ErrorBox message={state.error} />
      ) : (
        <div className="panel">
          <FilterBar count={visible.length} query={query} setQuery={setQuery} />
          <Table
            rows={visible}
            columns={[
              {
                title: 'Review role',
                value: (item) => (
                  <div className="stack">
                    <strong>{item.name}</strong>
                    <small>Revision {item.version}</small>
                  </div>
                ),
              },
              { title: 'Engine', value: (item) => label(item.engine) },
              { title: 'Stage', value: (item) => item.stages?.map(label).join(', ') },
              { title: 'Model', value: (item) => item.model },
              { title: 'State', value: (item) => <Badge value={item.enabled ? 'enabled' : 'disabled'} /> },
              ...(admin
                ? [
                    {
                      title: 'Configuration',
                      value: (item: Item) => button('Configure', () => open(forms.configAgent(item))),
                    },
                  ]
                : []),
            ]}
          />
        </div>
      )}
    </>
  )
}

export function MetricsPage({
  usage,
  overview,
  revision,
}: {
  usage: boolean
  overview: Overview
  revision: number
}) {
  const runs = useLoad<Item[]>('/records/agent-runs', revision)
  const metrics = usage
    ? [
        ['Model requests', overview.usage.requests],
        ['Input tokens', overview.usage.input_tokens],
        ['Output tokens', overview.usage.output_tokens],
        ['Estimated cost', `$${(overview.usage.estimated_micros / 1e6).toFixed(4)}`],
        ['Daily budget', `$${(overview.usage.daily_budget_micros / 1e6).toFixed(2)}`],
        ['Monthly budget', `$${(overview.usage.monthly_budget_micros / 1e6).toFixed(2)}`],
        ['Daily budget used', `$${(overview.usage.daily_charged_micros / 1e6).toFixed(4)}`],
        ['Monthly budget used', `$${(overview.usage.monthly_charged_micros / 1e6).toFixed(4)}`],
      ]
    : [
        ['Submissions recorded', Object.values(overview.submissions).reduce((sum, count) => sum + count, 0)],
        ['Accepted', overview.metrics.accepted],
        ['Rejected', overview.metrics.rejected],
        ['Duplicates', overview.metrics.duplicates],
        ['Validation success', rate('validated_rate')],
        ['False-positive rate', rate('false_positive_rate')],
        ['Evidence completeness', rate('evidence_completeness')],
        ['Acceptance rate', rate('acceptance_rate')],
        ['Duplicate rate', rate('duplicate_rate')],
        ['Approval frequency', rate('approval_frequency')],
        ['Checklist reliability', rate('agent_reliability')],
        ['Average time to approval', metric('average_approval_hours', (value) => `${value}h`)],
        [
          'AI cost per verified case',
          metric('micros_per_verified_case', (value) => `$${(value / 1e6).toFixed(4)}`),
        ],
        [
          'AI cost per accepted submission',
          metric('micros_per_accepted_submission', (value) => `$${(value / 1e6).toFixed(4)}`),
        ],
      ]

  function metric(key: string, format: (value: number) => string) {
    const value = overview.metrics[key]
    return value == null ? '—' : format(value)
  }

  function rate(key: string) {
    return metric(key, (value) => `${value}%`)
  }
  return (
    <>
      <PageHeader
        title={usage ? 'AI usage & costs' : 'Analytics'}
        description={
          usage
            ? 'Provider-reported token counts and costs estimated from configured pricing.'
            : 'Recorded intake, review, and disclosure outcomes.'
        }
      />
      <div className="metrics-grid secondary-metrics">
        {metrics.map(([key, value]) => (
          <div className="panel metric" key={key}>
            <div className="metric-top">{key}</div>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      {usage ? (
        <div className="panel">
          <Table
            rows={runs.data || []}
            columns={[
              { title: 'Provider', value: (item) => label(item.provider) },
              { title: 'Status', value: (item) => <Badge value={item.status} /> },
              { title: 'Input tokens', value: (item) => item.input_tokens ?? '—' },
              { title: 'Output tokens', value: (item) => item.output_tokens ?? '—' },
              {
                title: 'Estimate',
                value: (item) =>
                  item.estimated_micros == null ? '—' : `$${(item.estimated_micros / 1e6).toFixed(4)}`,
              },
            ]}
          />
        </div>
      ) : (
        <div className="detail-grid">
          <Chart activity={overview.activity} />
          <div className="panel">
            <div className="panel-heading">
              <h2>Received rewards</h2>
            </div>
            {Object.entries(overview.earnings_minor).length ? (
              <div className="notes-list">
                {Object.entries(overview.earnings_minor).map(([currency, amount]) => (
                  <article key={currency}>
                    <strong>{money(amount, currency)}</strong>
                  </article>
                ))}
              </div>
            ) : (
              <Empty>No payments recorded.</Empty>
            )}
          </div>
        </div>
      )}
    </>
  )
}

export function SettingsPage({
  identity,
  overview,
  mutate,
  go,
}: {
  identity: Identity
  overview: Overview
  mutate: Mutate
  go: Go
}) {
  const card = (icon: ReactNode, title: string, desc: string, right?: ReactNode) => (
    <div className="setting">
      <span className="engine-icon software">{icon}</span>
      <div>
        <strong>{title}</strong>
        <p>{desc}</p>
      </div>
      {right}
    </div>
  )
  return (
    <>
      <PageHeader
        title="Settings"
        description="Workspace access, emergency controls, and notification records."
      />
      <div className="panel">
        {card(<ShieldCheck size={19} />, 'Signed-in account', `${identity.email} · ${identity.role}`)}
        {card(
          <CircleStop size={19} />,
          'Emergency stop',
          overview.stopped ? 'Review execution is paused.' : 'Research review workflows are available.',
          identity.role === 'admin' ? (
            <button
              className={`button ${overview.stopped ? 'primary' : 'danger'}`}
              onClick={() => {
                void mutate('/control', { stopped: !overview.stopped }, 'PUT')
              }}
            >
              {overview.stopped ? 'Clear emergency stop' : 'Activate emergency stop'}
            </button>
          ) : (
            <Badge value={overview.stopped ? 'paused' : 'running'} />
          ),
        )}
        {identity.role === 'admin' &&
          card(
            <FileText size={19} />,
            'Notification history',
            'Review delivery and retry records.',
            <button className="button" onClick={() => go('/notifications')}>
              Open history
              <ArrowRight size={15} />
            </button>,
          )}
      </div>
    </>
  )
}
