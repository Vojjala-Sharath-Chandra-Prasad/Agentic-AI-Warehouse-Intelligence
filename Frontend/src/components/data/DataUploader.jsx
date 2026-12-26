import { useRef, useState } from 'react'
import { UploadCloud, FileSpreadsheet, CheckCircle2, AlertTriangle, Download, History, X } from 'lucide-react'
import { dataApi } from '../../services/data'

function formatBytes(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(2) + ' MB'
}

export default function DataUploader({ dataset, config, uploads, warehouses, onImported }) {
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const [progress, setProgress] = useState(0)
  const [status, setStatus] = useState('idle') // idle | validating | ready | invalid | importing | imported
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [page, setPage] = useState(0)
  const busy = status === 'validating' || status === 'importing'
  const supportsGeo = ['geographic', 'customers', 'land', 'population', 'roads'].includes(dataset)
  const types = supportsGeo ? 'CSV, Excel or GeoJSON' : 'CSV or Excel'
  const sampleCsv = dataset === 'inventory' && warehouses.length
    ? 'name,facility_id,quantity,reorder\nStretch Film Roll,' + warehouses[0].id + ',180,50\n'
    : config.sampleCsv

  function reset() {
    setSelectedFile(null)
    setProgress(0)
    setStatus('idle')
    setPreview(null)
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  async function handleFile(file) {
    if (!file || busy) return
    setPage(0)
    inputRef.current.value = ''
    setSelectedFile({ name: file.name, size: file.size })
    setPreview(null)
    setError('')
    setProgress(0)
    const allowed = /\.(csv|xlsx?)$/i.test(file.name) || (supportsGeo && /\.(geo)?json$/i.test(file.name))
    if (!allowed || !file.size || file.size > 5242880) {
      setStatus('invalid')
      setError(!allowed ? 'Unsupported file format. Choose ' + types + '.' : file.size ? 'File exceeds the 5 MB limit.' : 'The uploaded file is empty.')
      return
    }
    setStatus('validating')
    try {
      const { data } = await dataApi.previewUpload(dataset, file, setProgress)
      if (data?.dataset !== dataset || !Array.isArray(data.rows) || !data.rows.length || data.total !== data.rows.length ||
          data.valid_count !== data.rows.filter(row => row.valid).length || data.error_count !== data.total - data.valid_count) {
        throw new Error('Incomplete validation result')
      }
      setProgress(100)
      setPreview(data)
      setStatus(data.error_count > 0 ? 'invalid' : 'ready')
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not validate the uploaded file.')
      setStatus('invalid')
      setProgress(0)
    }
  }

  function onDrop(event) {
    event.preventDefault()
    setDragging(false)
    if (busy) return
    if (event.dataTransfer.files.length > 1) {
      reset()
      setError('Choose one file at a time.')
      return
    }
    const file = event.dataTransfer?.files?.[0]
    if (file) handleFile(file)
  }

  async function submitImport() {
    if (!preview || busy || status === 'imported') return
    const validRows = preview.rows.filter(r => r.valid).map(r => r.data)
    if (!validRows.length) return
    setError('')
    setStatus('importing')
    try {
      const { data, status: code } = await dataApi.importRows(dataset, {
        filename: preview.filename,
        size: preview.size,
        rows: validRows,
      })
      if (code !== 201 || data?.imported !== validRows.length || !data.upload?.id) throw new Error('Incomplete import response')
      setStatus('imported')
      await onImported(data.imported)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not confirm the import. Refresh and check upload history before retrying.')
      setStatus('invalid')
    }
  }

  const validRows = preview?.rows?.filter(r => r.valid) || []
  const previewColumns = config.fields.map(field => [field.key, field.label])
  if (dataset === 'inventory') {
    previewColumns[1] = ['facility_id', 'Warehouse ID']
    previewColumns.push(['warehouse_name', 'Warehouse name'])
  }
  const pageCount = Math.ceil((preview?.total || 0) / 20)

  return (
    <section className="surface padded" aria-label={config.title + ' upload'}>
      <div className="surface-head" style={{ padding: '0 0 14px' }}>
        <div>
          <h2>Import {config.title}</h2>
          <p className="muted" style={{ margin: '4px 0 0' }}>{types}. Review the validated rows before saving. Excel imports use the first worksheet.</p>
        </div>
        <div className="dm-actions-row">
          <a className="dm-btn-secondary" download={dataset + '-sample.csv'}
            href={'data:text/csv;charset=utf-8,' + encodeURIComponent(sampleCsv)}>
            <Download size={14} /> Sample CSV
          </a>
          {config.supportsGeoJson && (
            <a className="dm-btn-secondary" download={dataset + '-sample.geojson'}
              href={'data:application/geo+json;charset=utf-8,' + encodeURIComponent(JSON.stringify(config.sampleGeoJson, null, 2))}>
              <Download size={14} /> Sample GeoJSON
            </a>
          )}
        </div>
      </div>

      <div className="dm-upload-grid">
        <div className="dm-file-column">
          <div
            className={'dm-drop' + (dragging ? ' active' : '')}
            onDragEnter={e => { e.preventDefault(); setDragging(true) }}
            onDragOver={e => { e.preventDefault(); setDragging(true) }}
            onDragLeave={e => { e.preventDefault(); setDragging(false) }}
            onDrop={onDrop}
          >
            <div className="dm-drop-icon" aria-hidden="true"><UploadCloud size={22} /></div>
            <strong>Drop a {types} file here</strong>
            <p>Maximum 5 MB and 1,000 rows per upload</p>
            {dataset === 'inventory' && <p>Use <code>facility_id</code> for an ID or <code>warehouse</code> for a name. Check the matched warehouse before submitting.</p>}
            <input
              ref={inputRef}
              type="file"
              accept={supportsGeo ? '.csv,.xlsx,.xls,.geojson,.json' : '.csv,.xlsx,.xls'}
              disabled={busy}
              aria-label={'Browse file for ' + config.title}
              className="sr-only"
              onChange={e => handleFile(e.target.files?.[0])}
            />
            <button type="button" className="primary" onClick={() => inputRef.current?.click()}
              disabled={status === 'validating' || status === 'importing'}>
              Browse files
            </button>
          </div>

          {selectedFile && (
            <div className="dm-file-meta">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <FileSpreadsheet size={18} aria-hidden="true" />
                <div>
                  <b>{selectedFile.name}</b>
                  <div style={{ fontSize: 12, color: 'var(--muted)' }}>{formatBytes(selectedFile.size)}</div>
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className={'badge ' + (
                  status === 'ready' || status === 'imported' ? 'good'
                    : status === 'invalid' ? 'bad'
                    : 'info'
                )}>
                  {status === 'validating' ? 'Validating…'
                    : status === 'ready' ? 'Validated · Ready'
                    : status === 'invalid' ? 'Validation errors'
                    : status === 'importing' ? 'Submitting…'
                    : status === 'imported' ? 'Imported to MySQL'
                    : 'Pending'}
                </span>
                <button type="button" className="dm-btn-secondary" aria-label="Clear upload" disabled={busy} onClick={reset}>
                  <X size={14} /> Clear
                </button>
              </div>
              {(status === 'validating' || progress > 0) && (
                <div className="dm-progress" role="progressbar" aria-label="File upload progress" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
                  <div style={{ width: progress + '%' }} />
                </div>
              )}
            </div>
          )}

          {error && <p className="auth-error" role="alert">{error}</p>}

          {preview?.errors?.length > 0 && (
            <div className="dm-errors-box" role="alert">
              <strong><AlertTriangle size={14} style={{ display: 'inline', marginRight: 5 }} />{preview.error_count} row validation error(s)</strong>
              {preview.errors.map(item => (
                <div key={item.row}>Row {item.row}: {item.error}</div>
              ))}
            </div>
          )}

          {preview && (
            <div style={{ display: 'grid', gap: 10 }}>
              <div className="dm-file-meta" style={{ background: '#fbfdfe' }}>
                <span>
                  Preview: <b>{preview.total}</b> total · <b style={{ color: '#067354' }}>{preview.valid_count}</b> valid ·{' '}
                  <b style={{ color: preview.error_count ? '#ab3343' : 'inherit' }}>{preview.error_count}</b> errors
                </span>
                <button
                  type="button"
                  className="primary"
                  disabled={!validRows.length || status === 'importing' || status === 'imported'}
                  onClick={submitImport}
                >
                  <CheckCircle2 size={15} />
                  {status === 'importing'
                    ? 'Submitting…'
                    : status === 'imported'
                      ? 'Submitted'
                      : `Submit ${validRows.length} valid record${validRows.length === 1 ? '' : 's'}`}
                </button>
              </div>
              {pageCount > 1 && <div className="dm-pager-btns">
                <button disabled={!page} onClick={() => setPage(page - 1)}>Previous preview</button>
                <span>{page + 1} / {pageCount}</span>
                <button disabled={page + 1 === pageCount} onClick={() => setPage(page + 1)}>Next preview</button>
              </div>}
              <div className="scroll-table dm-preview">
                <table aria-label="Upload preview">
                  <thead>
                    <tr>
                      <th>Row</th>
                      <th>Validation</th>
                      {previewColumns.map(([key, label]) => <th key={key}>{label}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.slice(page * 20, page * 20 + 20).map(item => (
                      <tr key={item.row}>
                        <td>#{item.row}</td>
                        <td>
                          <span className={'badge ' + (item.valid ? 'good' : 'bad')}>
                            {item.valid ? 'Valid' : 'Error'}
                          </span>
                        </td>
                        {previewColumns.map(([key]) => (
                          <td key={key}>{String(item.data?.[key] ?? '—')}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        <aside className="dm-history" aria-label="Upload history">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 13, fontWeight: 800 }}>
            <History size={16} aria-hidden="true" /> Upload history · Last 20 imports
          </h3>
          {uploads?.length ? uploads.map(item => (
            <div key={item.id} className="dm-history-item">
              <div>
                <b>{item.filename}</b>
                <span>{formatBytes(item.size)} · {item.uploaded_at} IST</span>
              </div>
              <span className="badge good">{item.count} {item.count === 1 ? 'row' : 'rows'}</span>
            </div>
          )) : <p className="muted" style={{ margin: 0 }}>No files uploaded for this dataset yet.</p>}
        </aside>
      </div>
    </section>
  )
}
