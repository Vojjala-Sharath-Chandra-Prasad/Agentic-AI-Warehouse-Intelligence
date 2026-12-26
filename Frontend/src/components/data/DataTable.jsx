import { useMemo, useRef, useState } from 'react'
import { ArrowUpDown, Download, Eye, Inbox, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import Dialog from '../common/Dialog'
import PlaceAutocompleteInput from '../map/PlaceAutocompleteInput'
import { Badge } from '../tables/Records'

function csvEscape(val) {
  const text = String(val ?? '')
  // Prevent untrusted cell text from becoming a spreadsheet formula.
  const safe = typeof val === 'string' && /^\s*[=+@-]/.test(text) ? "'" + text : text
  return /[",\r\n]/.test(safe) ? '"' + safe.replaceAll('"', '""') + '"' : safe
}

export default function DataTable({
  dataset,
  config,
  records,
  warehouses = [],
  onCreate,
  onUpdate,
  onDelete,
  onFocusMap,
}) {
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('')
  const [sortKey, setSortKey] = useState(config.columns[0][0])
  const [sortDir, setSortDir] = useState('asc')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  const [formState, setFormState] = useState(null) // null | { mode: 'add'|'edit', row }
  const [viewRow, setViewRow] = useState(null)
  const [deleteRow, setDeleteRow] = useState(null)
  const [formError, setFormError] = useState('')
  const [busy, setBusy] = useState(false)
  const [placeText, setPlaceText] = useState('')
  const formRef = useRef(null)

  const filterKey = config.filterKey
  const filterOptions = useMemo(
    () => [...new Set(records.map(r => r[filterKey]).filter(Boolean))],
    [records, filterKey]
  )

  const activeFilter = filterOptions.includes(filter) ? filter : ''
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = records.filter(row => {
      if (activeFilter && String(row[filterKey] ?? '') !== activeFilter) return false
      if (!q) return true
      return Object.values(row).some(v => String(v ?? '').toLowerCase().includes(q))
    })
    return [...list].sort((a, b) => {
      const av = a[sortKey] ?? ''
      const bv = b[sortKey] ?? ''
      if (typeof av === 'number' && typeof bv === 'number') {
        return sortDir === 'asc' ? av - bv : bv - av
      }
      const cmp = String(av).localeCompare(String(bv), undefined, { numeric: true, sensitivity: 'base' })
      return sortDir === 'asc' ? cmp : -cmp
    })
  }, [records, query, activeFilter, filterKey, sortKey, sortDir])

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const safePage = Math.min(page, totalPages)
  const visible = filtered.slice((safePage - 1) * pageSize, safePage * pageSize)

  function toggleSort(key) {
    if (sortKey === key) setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    else { setSortKey(key); setSortDir('asc') }
    setPage(1)
  }

  function exportCsv() {
    const keys = config.fields.map(field => field.key)
    const lines = [keys.join(',')]
    for (const row of filtered) {
      lines.push(keys.map(k => csvEscape(row[k])).join(','))
    }
    const blob = new Blob(['\uFEFF', lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${dataset}-records.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  function exportJson() {
    const blob = new Blob([JSON.stringify(filtered, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${dataset}-records.json`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function submitForm(event) {
    event.preventDefault()
    if (busy || !formState) return
    const raw = Object.fromEntries(new FormData(event.currentTarget))
    const payload = {}
    const original = formState.row
    // Disabled warehouse selectors are absent from the browser's FormData.
    if (dataset === 'inventory' && original.id) raw.facility_id = original.facility_id
    if (original.geometry) payload.geometry = original.geometry
    for (const field of config.fields) {
      const val = String(raw[field.key] ?? '').trim()
      if (!val && !field.optional) {
        setFormError(`${field.label} is required.`)
        return
      }
      if (!val) continue
      if (field.type === 'number' || field.type === 'warehouse_select') {
        payload[field.key] = Number(val)
      } else {
        payload[field.key] = val
      }
    }
    if ((payload.latitude == null) !== (payload.longitude == null)) {
      setFormError('Enter latitude and longitude together.')
      return
    }
    if (payload.geometry?.type === 'Point') {
      payload.geometry = { type: 'Point', coordinates: [payload.longitude, payload.latitude] }
    }
    if (dataset === 'warehouses' && Number(payload.used) > Number(payload.capacity)) {
      setFormError('Occupied area cannot exceed warehouse capacity.')
      return
    }
    setFormError('')
    setBusy(true)
    try {
      if (formState.mode === 'edit') {
        await onUpdate(formState.row.id, formState.row.version, payload)
      } else {
        await onCreate(payload)
      }
      setFormState(null)
    } catch (err) {
      const detail = err.response?.data?.detail
      setFormError(typeof detail === 'string' ? detail : 'Could not save record. Check your entries and retry.')
    } finally {
      setBusy(false)
    }
  }

  async function confirmDelete() {
    if (!deleteRow || busy) return
    setFormError('')
    setBusy(true)
    try {
      await onDelete(deleteRow.id)
      setDeleteRow(null)
    } catch (err) {
      const detail = err.response?.data?.detail
      setFormError(typeof detail === 'string' ? detail : 'Could not delete record.')
    } finally {
      setBusy(false)
    }
  }

  const sortedColumn = config.columns.find(([key]) => key === sortKey)[1]
  return (
    <section className="surface records" aria-label={config.title + ' records'}>
      <div className="dm-toolbar">
        <div>
          <h2>{config.title} Records ({filtered.length})</h2>
        </div>
        <div className="dm-controls">
          <div className="filters">
            <label>
              <Search size={16} aria-hidden="true" />
              <input
                type="search"
                aria-label={'Search ' + config.title}
                placeholder={'Search ' + config.title.toLowerCase() + '…'}
                value={query}
                onChange={e => { setQuery(e.target.value); setPage(1) }}
              />
            </label>
            <select aria-label={config.filterLabel} value={activeFilter}
              onChange={e => { setFilter(e.target.value); setPage(1) }}>
              <option value="">{config.filterLabel}</option>
              {filterOptions.map(opt => <option key={opt} value={opt}>{opt}</option>)}
            </select>
          </div>
          <div className="dm-mobile-sort">
            <select aria-label="Sort column" value={sortKey} onChange={e => toggleSort(e.target.value)}>
              {config.columns.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
            <button className="dm-btn-secondary" onClick={() => toggleSort(sortKey)} aria-label={'Reverse sort by ' + sortedColumn}>
              {sortDir === 'asc' ? 'Ascending' : 'Descending'}
            </button>
          </div>
          <button type="button" className="dm-btn-secondary" onClick={exportCsv} disabled={!filtered.length}>
            <Download size={14} /> Export CSV
          </button>
          <button type="button" className="dm-btn-secondary" onClick={exportJson} disabled={!filtered.length}>
            <Download size={14} /> Export JSON
          </button>
          <button
            type="button"
            className="primary"
            onClick={() => {
              setFormError('')
              setPlaceText('')
              setFormState({ mode: 'add', row: dataset === 'warehouses' ? { used: 0 } : {} })
            }}
          >
            <Plus size={16} /> Add record
          </button>
        </div>
      </div>

      {visible.length ? (
        <div className="scroll-table">
          <table>
            <thead>
              <tr>
                {config.columns.map(([key, label]) => (
                  <th key={key} aria-sort={key === sortKey ? sortDir === 'asc' ? 'ascending' : 'descending' : undefined}>
                    <button type="button" className="dm-sort-btn" onClick={() => toggleSort(key)}>
                      {label}
                      {key === sortKey ? <span aria-hidden="true">{sortDir === 'asc' ? '↑' : '↓'}</span> : <ArrowUpDown size={13} aria-hidden="true" />}
                    </button>
                  </th>
                ))}
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map(row => (
                <tr key={row.id}>
                  {config.columns.map(([key, label, format]) => (
                    <td key={key} data-label={label} title={String(row[key] ?? '')}>
                      {key === 'status'
                        ? <Badge value={row[key]} />
                        : format ? format(row[key], row) : (row[key] ?? '—')}
                    </td>
                  ))}
                  <td data-label="Actions">
                    <div className="dm-row-actions">
                      <button type="button" className="dm-icon-btn" onClick={() => setViewRow(row)}
                        aria-label={'View details for ' + (row[config.columns[0][0]] || row.id)}>
                        <Eye size={13} /> View
                      </button>
                      {onFocusMap && (
                        <button type="button" className="dm-icon-btn" onClick={() => onFocusMap(row)}>
                          Map
                        </button>
                      )}
                      <button type="button" className="dm-icon-btn" onClick={() => {
                        setFormError('')
                        setPlaceText(String(row.land_location || row.city || ''))
                        setFormState({ mode: 'edit', row })
                      }} aria-label={'Edit ' + (row[config.columns[0][0]] || row.id)}>
                        <Pencil size={13} /> Edit
                      </button>
                      <button type="button" className="dm-icon-btn danger" onClick={() => {
                        setFormError('')
                        setDeleteRow(row)
                      }} aria-label={'Delete ' + (row[config.columns[0][0]] || row.id)}>
                        <Trash2 size={13} /> Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty">
          <Inbox />
          {query || activeFilter
            ? 'No matching records. Adjust search or filter criteria.'
            : `No ${config.title.toLowerCase()} records yet. Add a record or upload a file above.`}
        </div>
      )}

      <div className="dm-pager">
        <span>
          Showing {filtered.length ? (safePage - 1) * pageSize + 1 : 0}–{Math.min(safePage * pageSize, filtered.length)} of {filtered.length}
        </span>
        <div className="dm-pager-btns">
          <select aria-label="Rows per page" value={pageSize} onChange={e => { setPageSize(Number(e.target.value)); setPage(1) }}>
            {[5, 10, 25, 50].map(n => <option key={n} value={n}>{n} / page</option>)}
          </select>
          <button type="button" disabled={safePage <= 1} onClick={() => setPage(safePage - 1)}>Previous</button>
          <span>Page {safePage} of {totalPages}</span>
          <button type="button" disabled={safePage >= totalPages} onClick={() => setPage(p => Math.min(totalPages, p + 1))}>Next</button>
        </div>
      </div>

      {formState && (
        <Dialog title={(formState.mode === 'edit' ? 'Edit ' : 'Add ') + config.title} close={() => !busy && setFormState(null)}>
          <form ref={formRef} className="editor" onSubmit={submitForm}>
            {formState.row.geometry && formState.row.geometry.type !== 'Point' && <p className="muted">Coordinates come from the imported shape. Editing these details preserves its boundary or route.</p>}
            {config.fields.map(field => {
              const initial = formState.row?.[field.key] ?? ''
              if ((dataset === 'land' && field.key === 'land_location') || (dataset === 'warehouses' && field.key === 'city')) {
                return (
                  <label key={field.key}>{field.label}
                    <PlaceAutocompleteInput
                      name={field.key}
                      required={!field.optional}
                      value={placeText || initial}
                      onChangeText={setPlaceText}
                      onPlaceSelect={p => {
                        if (!p) return
                        const locLabel = p.formatted_address || p.name || ''
                        setPlaceText(locLabel)
                        const el = formRef.current
                        if (!el) return
                        if (el.elements.city && p.city && field.key !== 'city') el.elements.city.value = p.city
                        if (el.elements.latitude && p.latitude != null) el.elements.latitude.value = String(p.latitude)
                        if (el.elements.longitude && p.longitude != null) el.elements.longitude.value = String(p.longitude)
                      }}
                      placeholder={field.placeholder || 'Search location via Google Places…'}
                    />
                  </label>
                )
              }
              if (field.type === 'warehouse_select') {
                return (
                  <label key={field.key}>{field.label}
                    <select name={field.key} defaultValue={initial} required={!field.optional}
                      disabled={formState.mode === 'edit' && dataset === 'inventory'}>
                      <option value="" disabled>Select warehouse</option>
                      {warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
                    </select>
                  </label>
                )
              }
              if (field.options) {
                return (
                  <label key={field.key}>{field.label}
                    <select name={field.key} defaultValue={initial || field.options[0]} required={!field.optional}>
                      {field.options.map(opt => <option key={opt} value={opt}>{opt}</option>)}
                    </select>
                  </label>
                )
              }
              if (field.multiline) {
                return (
                  <label key={field.key}>{field.label}{field.optional ? ' (optional)' : ''}
                    <textarea name={field.key} defaultValue={initial} rows={3} maxLength={field.maxLength} required={!field.optional} />
                  </label>
                )
              }
              return (
                <label key={field.key}>{field.label}{field.optional ? ' (optional)' : ''}
                  <input
                    name={field.key}
                    type={field.type || 'text'}
                    defaultValue={initial}
                    required={!field.optional}
                    placeholder={field.placeholder}
                    min={field.min}
                    max={field.max}
                    readOnly={Boolean(formState.row.geometry && formState.row.geometry.type !== 'Point' && /^(start_|end_|latitude|longitude)/.test(field.key))}
                    step={field.step && field.step < 1 && !/cost|price|capacity|used|area_m2/.test(field.key) ? 'any' : field.step}
                    maxLength={field.maxLength}
                  />
                </label>
              )
            })}
            {formError && <p className="auth-error" role="alert">{formError}</p>}
            <button type="submit" className="primary" disabled={busy}>
              {busy ? 'Saving…' : formState.mode === 'edit' ? 'Save changes' : 'Save record'}
            </button>
          </form>
        </Dialog>
      )}

      {viewRow && (
        <Dialog title={config.title + ' Details'} close={() => setViewRow(null)}>
          <dl className="dm-detail-list">
            {Object.entries(viewRow)
              .filter(([k]) => !['geometry', 'proposal_id'].includes(k))
              .map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replaceAll('_', ' ')}</dt>
                  <dd>{Array.isArray(v) ? v.join(', ') : String(v ?? '—')}</dd>
                </div>
              ))}
          </dl>
          {viewRow.geometry && <details><summary>GeoJSON geometry</summary><pre className="dm-geometry">{JSON.stringify(viewRow.geometry, null, 2)}</pre></details>}
          <button type="button" className="primary" onClick={() => setViewRow(null)}>Done</button>
        </Dialog>
      )}

      {deleteRow && (
        <Dialog title="Confirm delete" close={() => !busy && setDeleteRow(null)}>
          <p className="muted">
            Remove <b>{deleteRow[config.columns[0][0]] || '#' + deleteRow.id}</b> from {config.title}? {dataset === 'inventory' ? 'This archives the stock item and keeps its movement history.' : 'This action cannot be undone.'}
          </p>
          {formError && <p className="auth-error" role="alert">{formError}</p>}
          <div className="dm-actions-row" style={{ justifyContent: 'flex-end', marginTop: 14 }}>
            <button type="button" className="dm-btn-secondary" disabled={busy} onClick={() => setDeleteRow(null)}>Cancel</button>
            <button type="button" className="dm-btn-danger" disabled={busy} onClick={confirmDelete}>
              {busy ? 'Deleting…' : 'Delete record'}
            </button>
          </div>
        </Dialog>
      )}
    </section>
  )
}
