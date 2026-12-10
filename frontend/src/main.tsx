import { type FormEvent, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity,
  Archive,
  Bell,
  Bot,
  ChartNoAxesCombined,
  ChevronDown,
  ClipboardCheck,
  CodeXml,
  FileArchive,
  FileCheck2,
  FileSearch,
  Globe2,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Menu,
  Search,
  Send,
  Settings2,
  Shield,
  ShieldCheck,
  Wallet,
  X,
  Zap,
} from 'lucide-react'
import { api, type Identity, type Overview } from './api'
import { newJob } from './forms'
import { OverviewPage } from './overview'
import {
  AgentsPage,
  DetailPage,
  EnginePage,
  FindingsPage,
  JobsPage,
  MetricsPage,
  ProgramsPage,
  RecordsPage,
  SettingsPage,
} from './pages'
import { Editor, ErrorBox, type FormSpec } from './ui'
import './styles.css'

const nav = [
  {
    name: 'Workspace',
    links: [
      { label: 'Overview', path: '/', icon: LayoutDashboard },
      { label: 'Research programs', path: '/programs', icon: ShieldCheck },
      { label: 'Research jobs', path: '/jobs', icon: ListTodo },
      { label: 'AI agents', path: '/agents', icon: Bot },
    ],
  },
  {
    name: 'Research engines',
    links: [
      { label: 'Patchstack engine', path: '/patchstack', icon: CodeXml },
      { label: 'Web research engine', path: '/web', icon: Globe2 },
    ],
  },
  {
    name: 'Case management',
    links: [
      { label: 'Findings', path: '/findings', icon: FileSearch },
      { label: 'Evidence', path: '/evidence', icon: FileArchive },
      { label: 'Validation records', path: '/validation', icon: ClipboardCheck },
      { label: 'Reports', path: '/reports', icon: FileCheck2 },
      { label: 'Submissions', path: '/submissions', icon: Send },
      { label: 'Bounty tracking', path: '/bounties', icon: Wallet },
      { label: 'Research memory', path: '/memory', icon: Archive },
    ],
  },
  {
    name: 'Operations',
    links: [
      { label: 'Analytics', path: '/analytics', icon: ChartNoAxesCombined },
      { label: 'AI usage & costs', path: '/usage', icon: Zap },
      { label: 'Audit logs', path: '/audit', icon: Activity, admin: true },
      { label: 'Settings', path: '/settings', icon: Settings2 },
    ],
  },
]

const collections: Record<string, string> = {
  '/evidence': 'evidence',
  '/validation': 'reviews',
  '/reports': 'reports',
  '/submissions': 'submissions',
  '/bounties': 'payments',
  '/memory': 'memory',
  '/audit': 'audit',
  '/notifications': 'notifications',
}

function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <Shield size={20} />
        <i />
      </span>
      <div>
        <strong>Research Console</strong>
        <small>Patchstack workspace</small>
      </div>
    </div>
  )
}

function LoginPage({ demo, login }: { demo: boolean; login: (identity: Identity) => void }) {
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  async function authenticate(data?: FormData) {
    setPending(true)
    setError('')
    try {
      login(
        await api<Identity>(data ? '/session' : '/demo-session', {
          method: 'POST',
          data: data ? { email: data.get('email'), password: data.get('password') } : undefined,
        }),
      )
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Sign-in failed')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="login-screen">
      <div className="panel login-panel">
        <Brand />
        <div>
          <h1>Sign in</h1>
          <p>Access the private research workspace.</p>
        </div>
        {error && <ErrorBox message={error} />}
        {demo ? (
          <>
            <div className="notice">This workspace contains synthetic demonstration records.</div>
            <button
              className="button primary"
              disabled={pending}
              onClick={() => {
                void authenticate()
              }}
            >
              {pending ? 'Opening…' : 'Open demo workspace'}
            </button>
          </>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault()
              void authenticate(new FormData(event.currentTarget))
            }}
          >
            <label className="field">
              <span>Email</span>
              <input type="email" name="email" autoComplete="username" required />
            </label>
            <label className="field">
              <span>Password</span>
              <input type="password" name="password" autoComplete="current-password" required />
            </label>
            <button className="button primary" disabled={pending}>
              {pending ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}

function Workspace({ identity, onExit }: { identity: Identity; onExit: () => void }) {
  const [path, setPath] = useState(location.pathname)
  const [query, setQuery] = useState(new URLSearchParams(location.search).get('q') || '')
  const [search, setSearch] = useState('')
  const [overview, setOverview] = useState<Overview>()
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [form, setForm] = useState<FormSpec>()
  const [mobile, setMobile] = useState(false)
  const [profile, setProfile] = useState(false)
  const isAdmin = identity.role === 'admin'

  function syncRoute() {
    setPath(location.pathname)
    setQuery(new URLSearchParams(location.search).get('q') || '')
  }

  function go(target: string) {
    if (target !== location.pathname + location.search) history.pushState(null, '', target)
    syncRoute()
    setError('')
    setMobile(false)
    setProfile(false)
    window.scrollTo(0, 0)
  }

  useEffect(() => {
    window.addEventListener('popstate', syncRoute)
    return () => window.removeEventListener('popstate', syncRoute)
  }, [])

  useEffect(() => {
    let active = true
    api<Overview>('/overview')
      .then((data) => {
        if (active) setOverview(data)
      })
      .catch((error) => {
        if (active) setError(error.message)
      })
    return () => {
      active = false
    }
  }, [revision])

  async function open(next: FormSpec | Promise<FormSpec>) {
    try {
      setError('')
      setForm(await next)
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Unable to open this action')
    }
  }

  async function mutate(target: string, payload?: object, method = 'POST') {
    try {
      setError('')
      await api(target, { method, data: payload, csrf: identity.csrf })
      setRevision((current) => current + 1)
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Unable to update the record')
    }
  }

  async function save(spec: FormSpec, data: object) {
    let target = spec.path
    if (target === '/payments') {
      const { submission_id, ...rest } = data as Record<string, unknown>
      target = `/submissions/${submission_id}/payments`
      data = rest
    } else if (target === '/agents/checks') {
      const { agent_id, ...rest } = data as Record<string, unknown>
      target = `/agents/${agent_id}/checks`
      data = rest
    }
    await api(target, { method: spec.method || 'POST', data, csrf: identity.csrf })
    setForm(undefined)
    setRevision((current) => current + 1)
  }

  function searchFindings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    go(`/findings?q=${encodeURIComponent(search.trim())}`)
  }

  async function logout() {
    try {
      await api('/session', { method: 'DELETE', csrf: identity.csrf })
      onExit()
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Unable to sign out')
    }
  }

  const shared = { go, open, mutate, revision, admin: isAdmin }
  const display = path.startsWith('/findings/')
    ? 'Finding detail'
    : (nav.flatMap((section) => section.links).find((link) => link.path === path)?.label ??
      (path === '/notifications' ? 'Notifications' : 'Workspace'))
  let page
  if (path.startsWith('/findings/'))
    page = <DetailPage {...shared} id={path.split('/')[2]} demo={identity.demo} />
  else if (path === '/findings') page = <FindingsPage {...shared} initialQuery={query} />
  else if (path === '/programs') page = <ProgramsPage {...shared} />
  else if (path === '/patchstack' || path === '/web')
    page = <EnginePage {...shared} engine={path === '/patchstack' ? 'software' : 'web'} />
  else if (path === '/jobs') page = <JobsPage {...shared} />
  else if (path === '/agents') page = <AgentsPage {...shared} />
  else if (collections[path]) page = <RecordsPage key={path} {...shared} collection={collections[path]} />
  else if (!overview) page = <p className="muted">Loading workspace…</p>
  else if (path === '/')
    page = (
      <OverviewPage
        data={overview}
        go={go}
        onNew={() => {
          void open(newJob())
        }}
      />
    )
  else if (path === '/settings')
    page = <SettingsPage identity={identity} overview={overview} mutate={mutate} go={go} />
  else if (path === '/analytics' || path === '/usage')
    page = <MetricsPage usage={path === '/usage'} overview={overview} revision={revision} />
  else
    page = (
      <div className="panel empty">
        <strong>Page unavailable</strong>
        <button className="button" onClick={() => go('/')}>
          Back to overview
        </button>
      </div>
    )

  return (
    <div className="app-shell">
      {mobile && (
        <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobile(false)} />
      )}
      <aside className={`sidebar ${mobile ? 'mobile-open' : ''}`}>
        <button className="brand-button" onClick={() => go('/')}>
          <Brand />
        </button>
        <nav aria-label="Workspace navigation">
          {nav.map((section) => (
            <div className="nav-section" key={section.name}>
              <div className="nav-title">{section.name}</div>
              {section.links
                .filter((link) => !('admin' in link) || isAdmin)
                .map((link) => {
                  const selected =
                    path === link.path || (link.path !== '/' && path.startsWith(`${link.path}/`))
                  return (
                    <a
                      key={link.path}
                      className={selected ? 'active' : ''}
                      href={link.path}
                      aria-current={selected ? 'page' : undefined}
                      onClick={(event) => {
                        event.preventDefault()
                        go(link.path)
                      }}
                    >
                      <link.icon size={16} />
                      {link.label}
                    </a>
                  )
                })}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <i className={overview?.stopped ? 'stopped' : ''} />
          {overview?.stopped ? 'Emergency stop active' : 'Private workspace'}
          <Shield size={13} />
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumbs">
            <button
              className="icon-btn mobile-toggle"
              aria-label="Open navigation"
              onClick={() => setMobile((value) => !value)}
            >
              {mobile ? <X size={20} /> : <Menu size={20} />}
            </button>
            <span>Workspace</span>
            <span className="crumb-divider">/</span>
            <strong>{display}</strong>
          </div>
          <div className="top-actions">
            <form className="global-search" onSubmit={searchFindings}>
              <Search size={16} />
              <input
                aria-label="Search findings"
                placeholder="Search findings…"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </form>
            {isAdmin && (
              <button
                className="icon-btn notification-button"
                aria-label="Notification history"
                onClick={() => go('/notifications')}
              >
                <Bell size={18} />
              </button>
            )}
            <div className="profile">
              <button
                className="profile-toggle"
                onClick={() => setProfile((value) => !value)}
                aria-expanded={profile}
                aria-label="Account menu"
              >
                <span className="avatar">
                  {identity.demo ? 'RC' : identity.email.slice(0, 2).toUpperCase()}
                </span>
                <ChevronDown size={13} />
              </button>
              {profile && (
                <div className="profile-menu panel">
                  <strong>{identity.email}</strong>
                  <button onClick={() => go('/settings')}>
                    <Settings2 size={15} />
                    Settings
                  </button>
                  <button
                    onClick={() => {
                      void logout()
                    }}
                  >
                    <LogOut size={15} />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main>
          {identity.demo && (
            <div className="demo-note">
              <span />
              Demonstration workspace<span className="demo-divider">·</span>Synthetic data
            </div>
          )}
          {error && (
            <div className="page-error">
              <ErrorBox message={error} />
            </div>
          )}
          {page}
        </main>
      </div>
      {form && (
        <Editor key={form.path + form.title} form={form} onClose={() => setForm(undefined)} onSave={save} />
      )}
    </div>
  )
}

function App() {
  const [identity, setIdentity] = useState<Identity | null>()
  const [demo, setDemo] = useState(false)
  useEffect(() => {
    api<Identity>('/session')
      .then(setIdentity)
      .catch(() => setIdentity(null))
    api<{ demo: boolean }>('/config')
      .then((data) => setDemo(data.demo))
      .catch(() => {})
  }, [])
  if (identity === undefined)
    return (
      <div className="login-screen">
        <p className="muted">Loading Research Console…</p>
      </div>
    )
  return identity ? (
    <Workspace identity={identity} onExit={() => setIdentity(null)} />
  ) : (
    <LoginPage demo={demo} login={setIdentity} />
  )
}

createRoot(document.getElementById('root')!).render(<App />)
