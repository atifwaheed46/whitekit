import { type ReactNode, useState } from 'react'
import {
  Activity,
  ArrowRight,
  Bot,
  ChevronDown,
  ClipboardCheck,
  CodeXml,
  Crosshair,
  FileSearch,
  Globe2,
  Plus,
  Server,
  ShieldCheck,
  Wallet,
} from 'lucide-react'
import { type Item, type Overview, label, money, relative } from './api'
import { Badge, Empty, FindingsTable, PageHeader } from './ui'

const reviewStages = [
  'evidence_review',
  'validation_pending',
  'validation_approved',
  'independent_verification',
  'false_positive_review',
  'duplicate_review',
  'severity_assessment',
  'eligibility_review',
  'report_quality_review',
  'awaiting_human_approval',
]
const supers = (value: number) => String(value).padStart(2, '0')

export function Chart({ activity }: { activity: Overview['activity'] }) {
  const [series, setSeries] = useState<'both' | 'findings' | 'reviews'>('both')
  const max = Math.max(4, ...activity.flatMap((day) => [day.findings, day.reviews]))
  const y = (value: number) => 156 - (value / max) * 126
  const x = (index: number) => 44 + index * 91
  const coords = (name: 'findings' | 'reviews') =>
    activity.map((day, index) => `${x(index)},${y(day[name])}`).join(' ')
  return (
    <div className="panel chart-panel">
      <div className="panel-heading">
        <div>
          <h2>Research activity</h2>
          <p>Finding intake and review decisions</p>
        </div>
        <label className="chart-select">
          <span className="sr-only">Chart series</span>
          <select value={series} onChange={(event) => setSeries(event.target.value as typeof series)}>
            <option value="both">Last 7 days</option>
            <option value="findings">Findings only</option>
            <option value="reviews">Reviews only</option>
          </select>
          <ChevronDown size={13} />
        </label>
      </div>
      <svg
        viewBox="0 0 610 193"
        className="chart"
        role="img"
        aria-label={activity
          .map((day) => `${day.day}: ${day.findings} findings, ${day.reviews} reviews`)
          .join('; ')}
      >
        <defs>
          <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#36d0aa" stopOpacity=".19" />
            <stop offset="100%" stopColor="#36d0aa" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((tick) => (
          <g key={tick}>
            <line x1="44" x2="590" y1={y((max * tick) / 4)} y2={y((max * tick) / 4)} className="chart-grid" />
            <text x="28" y={y((max * tick) / 4) + 4} textAnchor="end">
              {Number(((max * tick) / 4).toFixed(1))}
            </text>
          </g>
        ))}
        {series !== 'reviews' && (
          <>
            <polygon points={`44,156 ${coords('findings')} 590,156`} fill="url(#area)" />
            <polyline className="chart-findings" points={coords('findings')} />
            {activity.map((day, index) => (
              <circle key={day.day} cx={x(index)} cy={y(day.findings)} r="3.5" className="chart-point" />
            ))}
          </>
        )}
        {series !== 'findings' && <polyline className="chart-reviews" points={coords('reviews')} />}
        {activity.map((day, index) => (
          <text key={day.day} x={x(index)} y="181" textAnchor="middle">
            {day.day}
          </text>
        ))}
      </svg>
      <div className="chart-legend">
        <span>
          <i />
          Findings created
        </span>
        <span>
          <i />
          Review decisions
        </span>
      </div>
    </div>
  )
}

function Metric({
  name,
  figure,
  foot,
  icon,
  tone,
}: {
  name: string
  figure: ReactNode
  foot: ReactNode
  icon: ReactNode
  tone: string
}) {
  return (
    <div className="panel metric">
      <div className="metric-top">
        <span>{name}</span>
        <span className={`metric-icon ${tone}`}>{icon}</span>
      </div>
      <strong>{figure}</strong>
      <div className="metric-foot">{foot}</div>
    </div>
  )
}

export function earnings(data: Overview) {
  const entries = Object.entries(data.earnings_minor)
  return entries.length === 1
    ? money(entries[0][1], entries[0][0])
    : entries.length
      ? `${entries.length} currencies`
      : '0'
}

function eventName(event: Item) {
  if (event.action === 'finding.transition' && event.details?.to) return label(event.details.to)
  return (
    (
      {
        'evidence.uploaded': 'Evidence added',
        'report.revision_created': 'Report draft created',
        'finding.created': 'Finding created',
        'job.created': 'Review job created',
      } as Record<string, string>
    )[event.action || ''] || label(event.action?.replaceAll('.', ' '))
  )
}

export function OverviewPage({
  data,
  go,
  onNew,
}: {
  data: Overview
  go: (path: string) => void
  onNew: () => void
}) {
  const pending = reviewStages.reduce((sum, status) => sum + (data.findings[status] || 0), 0)
  const approved = data.findings.awaiting_human_approval || 0
  const totalFindings = Object.values(data.findings).reduce((sum, count) => sum + count, 0)
  const active = data.jobs.running || 0
  return (
    <>
      <PageHeader
        title="Overview"
        description="Track research jobs, review evidence, and manage disclosures."
        action={
          <button className="button primary" onClick={onNew}>
            <Plus size={17} />
            New research job
          </button>
        }
      />
      {data.stopped && (
        <div className="notice">
          <CircleStop />
          Emergency stop is active. Review execution is paused.
        </div>
      )}
      <div className="metrics-grid">
        <Metric
          name="Active research jobs"
          figure={supers(active)}
          foot={
            <>
              <b>{data.jobs.queued || 0}</b> queued for review
            </>
          }
          icon={<Crosshair size={17} />}
          tone="green"
        />
        <Metric
          name="Candidate findings"
          figure={supers(data.findings.candidate || 0)}
          foot={
            <>
              <b>{totalFindings}</b> findings across both engines
            </>
          }
          icon={<FileSearch size={17} />}
          tone="blue"
        />
        <Metric
          name="Pending reviews"
          figure={supers(pending)}
          foot={
            <>
              <b className="amber-text">{approved}</b> awaiting your approval
            </>
          }
          icon={<ClipboardCheck size={17} />}
          tone="amber"
        />
        <Metric
          name="Recorded bounties"
          figure={earnings(data)}
          foot={
            <>
              <b>{data.metrics.accepted || 0}</b> accepted submissions
            </>
          }
          icon={<Wallet size={17} />}
          tone="purple"
        />
      </div>
      <div className="overview-middle">
        <Chart activity={data.activity} />
        <div className="panel engines-panel">
          <div className="panel-heading">
            <div>
              <h2>Research engines</h2>
              <p>Intake and review queues</p>
            </div>
            <Activity size={17} className="muted" />
          </div>
          {[
            {
              path: '/software',
              icon: <CodeXml size={19} />,
              engine: 'software',
              title: 'Software review',
              desc: 'WordPress, npm & dependencies',
            },
            {
              path: '/web',
              icon: <Globe2 size={18} />,
              engine: 'web',
              title: 'Web research',
              desc: 'Application & API evidence',
            },
          ].map((engine) => (
            <button key={engine.engine} className="engine-card" onClick={() => go(engine.path)}>
              <span className={`engine-icon ${engine.engine}`}>{engine.icon}</span>
              <span>
                <strong>{engine.title}</strong>
                <small>{engine.desc}</small>
              </span>
              <span className="engine-jobs">
                {data.engine_counts[engine.engine] || 0}
                <small>jobs</small>
              </span>
            </button>
          ))}
          <button className="engine-agents" onClick={() => go('/agents')}>
            <Bot size={16} />
            <span>{data.agent_count} registered review roles</span>
            <ArrowRight size={15} />
          </button>
          <button className="engine-agents" onClick={() => go('/usage')}>
            <Activity size={15} />
            <span>
              {data.usage.requests} model requests · $${(data.usage.estimated_micros / 1e6).toFixed(2)}{' '}
              estimated
            </span>
            <ArrowRight size={15} />
          </button>
        </div>
      </div>
      <div className="overview-bottom">
        <div className="panel latest">
          <div className="panel-heading">
            <div>
              <h2>Recent findings</h2>
              <p>Latest changes across both engines</p>
            </div>
            <button className="button small" onClick={() => go('/findings')}>
              View all
              <ArrowRight size={14} />
            </button>
          </div>
          <FindingsTable rows={data.latest_findings} go={go} />
        </div>
        <div className="panel activity-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent activity</h2>
              <p>Changes recorded in the workspace</p>
            </div>
            <Activity size={17} className="muted" />
          </div>
          {!data.recent_events.length && <Empty />}
          <div className="timeline">
            {data.recent_events.slice(0, 4).map((event) => (
              <div className="timeline-item" key={event.id}>
                <span className="timeline-dot">
                  {event.action?.startsWith('report') ? (
                    <ClipboardCheck size={14} />
                  ) : event.action?.startsWith('evidence') ? (
                    <Server size={14} />
                  ) : (
                    <ShieldCheck size={14} />
                  )}
                </span>
                <div>
                  <strong>{eventName(event)}</strong>
                  <small>
                    {event.details?.title || label(event.action?.split('.')[0])} ·{' '}
                    {relative(event.created_at)}
                  </small>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  )
}

function CircleStop() {
  return (
    <span>
      <Badge value="paused" />
    </span>
  )
}
