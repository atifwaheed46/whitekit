import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { ArrowDownUp, ChevronRight, CircleAlert, ExternalLink, FileSearch, X } from 'lucide-react'
import { label, relative, type Item } from './api'

export function Badge({ value }: { value?: string | null }) {
  if (!value) return <span className="muted">—</span>
  const tone = [
    'critical',
    'high',
    'rejected',
    'cancelled',
    'invalid',
    'validation_failed',
    'out_of_scope',
  ].includes(value)
    ? 'red'
    : [
          'medium',
          'awaiting_human_approval',
          'validation_pending',
          'paused',
          'duplicate_review',
          'needs_researcher_review',
        ].includes(value)
      ? 'amber'
      : [
            'low',
            'running',
            'completed',
            'accepted',
            'approved_for_manual_submission',
            'verified',
            'delivered',
          ].includes(value)
        ? 'green'
        : ['independent_verification', 'evidence_review', 'queued', 'under_review', 'submitted'].includes(
              value,
            )
          ? 'blue'
          : 'neutral'
  return (
    <span className={`badge ${tone}`}>
      <i />
      {label(value)}
    </span>
  )
}

export function Empty({ children = 'No records yet.' }: { children?: ReactNode }) {
  return (
    <div className="empty">
      <FileSearch size={24} />
      <span>{children}</span>
    </div>
  )
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div className="error" role="alert">
      <CircleAlert size={16} />
      {message}
    </div>
  )
}

export interface Field {
  key: string
  label: string
  type?: 'text' | 'area' | 'select' | 'number' | 'date' | 'checkbox' | 'file' | 'multi'
  options?: { value: string; text: string }[]
  optional?: boolean
  value?: string | number | boolean
  hint?: string
}

export interface FormSpec {
  title: string
  action?: string
  path: string
  fields: Field[]
  method?: string
  multipart?: boolean
  map?: (data: Record<string, unknown>) => object
}

export function Editor({
  form,
  onClose,
  onSave,
}: {
  form: FormSpec
  onClose: () => void
  onSave: (form: FormSpec, data: object) => Promise<void>
}) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const obj: Record<string, unknown> = {}
    setError('')
    setSaving(true)
    try {
      for (const field of form.fields) {
        const value = values.get(field.key)
        if (field.type === 'checkbox') obj[field.key] = value === 'on'
        else if (field.type === 'multi') obj[field.key] = values.getAll(field.key)
        else if ((value === '' || value === null) && field.optional) continue
        else if (field.type === 'number') obj[field.key] = Number(value)
        else if (field.type === 'date') obj[field.key] = new Date(String(value)).toISOString()
        else obj[field.key] = typeof value === 'string' ? value.trim() : value
      }
      await onSave(form, form.multipart ? values : (form.map?.(obj) ?? obj))
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Request failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.preventDefault()
        if (!saving) onClose()
      }}
      className="modal"
    >
      <form onSubmit={submit}>
        <div className="modal-head">
          <h2>{form.title}</h2>
          <button className="icon-btn" type="button" aria-label="Close" onClick={onClose} disabled={saving}>
            <X size={19} />
          </button>
        </div>
        <div className="modal-body">
          {error && <ErrorBox message={error} />}
          {form.fields.map((field) => (
            <label className={field.type === 'checkbox' ? 'field check' : 'field'} key={field.key}>
              <span>
                {field.label}
                {field.optional && field.type !== 'checkbox' && <small>Optional</small>}
              </span>
              {field.type === 'area' ? (
                <textarea
                  name={field.key}
                  rows={4}
                  maxLength={6000}
                  defaultValue={String(field.value ?? '')}
                  required={!field.optional}
                />
              ) : field.type === 'select' || field.type === 'multi' ? (
                <select
                  name={field.key}
                  multiple={field.type === 'multi'}
                  defaultValue={field.type === 'multi' ? [] : String(field.value ?? '')}
                  required={!field.optional}
                >
                  {field.type === 'select' && <option value="">Select an option</option>}
                  {field.options?.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.text}
                    </option>
                  ))}
                </select>
              ) : field.type === 'checkbox' ? (
                <input name={field.key} type="checkbox" defaultChecked={Boolean(field.value)} />
              ) : field.type === 'file' ? (
                <input type="file" name={field.key} required={!field.optional} />
              ) : (
                <input
                  name={field.key}
                  type={field.type === 'date' ? 'datetime-local' : (field.type ?? 'text')}
                  defaultValue={String(field.value ?? '')}
                  required={!field.optional}
                />
              )}
              {field.hint && <small className="hint">{field.hint}</small>}
            </label>
          ))}
        </div>
        <div className="modal-foot">
          <button type="button" className="button" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button className="button primary" disabled={saving}>
            {saving ? 'Saving…' : form.action || 'Save record'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

export interface Column {
  title: string
  value: (item: Item) => ReactNode
}
export function Table({ columns, rows }: { columns: Column[]; rows: Item[] }) {
  if (!rows.length) return <Empty />
  return (
    <div className="scroll-table">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.title}>{column.title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              {columns.map((column) => (
                <td key={column.title}>{column.value(row)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function FindingsTable({ rows, go }: { rows: Item[]; go: (path: string) => void }) {
  return (
    <Table
      rows={rows}
      columns={[
        {
          title: 'Finding',
          value: (item) => (
            <button className="finding-link" onClick={() => go(`/findings/${item.id}`)}>
              <span className="row-icon">
                <FileSearch size={16} />
              </span>
              <span>
                <strong>{item.title}</strong>
                <small>
                  {item.asset?.name} · v{item.asset?.version}
                </small>
              </span>
            </button>
          ),
        },
        {
          title: 'Engine',
          value: (item) => (
            <span className="engine-label">
              <i className={item.asset?.engine === 'web' ? 'web-dot' : ''} />
              {item.asset?.engine === 'web' ? 'Web' : 'Patchstack'}
            </span>
          ),
        },
        { title: 'Severity', value: (item) => <Badge value={item.severity} /> },
        { title: 'Status', value: (item) => <Badge value={item.status} /> },
        { title: 'Updated', value: (item) => <span className="secondary">{relative(item.updated_at)}</span> },
        {
          title: 'Open',
          value: (item) => (
            <button
              className="icon-btn"
              aria-label={`Open ${item.title}`}
              onClick={() => go(`/findings/${item.id}`)}
            >
              <ChevronRight size={16} />
            </button>
          ),
        },
      ]}
    />
  )
}

export function LinkButton({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="button small" href={href}>
      <ExternalLink size={14} />
      {children}
    </a>
  )
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="page-title">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  )
}

export function FilterBar({
  count,
  query,
  setQuery,
}: {
  count: number
  query: string
  setQuery: (query: string) => void
}) {
  return (
    <div className="filter-bar">
      <span>
        <ArrowDownUp size={14} />
        {count} records
      </span>
      <input
        aria-label="Filter records"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Filter records…"
      />
    </div>
  )
}
