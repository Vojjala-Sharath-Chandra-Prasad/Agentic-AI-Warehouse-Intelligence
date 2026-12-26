import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import DataTable from '../../components/data/DataTable'
import DataUploader from '../../components/data/DataUploader'
import GeoDataMap from '../../components/data/GeoDataMap'
import '../../components/data/data.css'
import { useWorkspace } from '../../context/workspace'
import { dataApi } from '../../services/data'
import { warehouseData } from '../../routes/portals'
import { DATASET_CONFIG, PAGE_TO_DATASET } from './dataConfig'

export default function DataManagement({ page, hideTabs = false }) {
  const dataset = PAGE_TO_DATASET[page] || 'geographic'
  const config = DATASET_CONFIG[dataset]
  const { href, setMessage, refresh: refreshOperations } = useWorkspace()

  const [state, setState] = useState({ records: [], uploads: [], warehouses: [] })
  const [overview, setOverview] = useState(null)
  const [focusedGeo, setFocusedGeo] = useState(null)
  const [ready, setReady] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const latest = useRef(null)
  const tabs = useRef(null)

  const load = useCallback(async () => {
    latest.current?.abort()
    const controller = new AbortController()
    latest.current = controller
    const { signal } = controller
    setLoading(true)
    setError('')
    try {
      const requests = [dataApi.list(dataset, signal)]
      if (dataset === 'geographic') requests.push(dataApi.overview(signal))
      const [res, geoRes] = await Promise.all(requests)
      if (signal.aborted) return
      if (dataset === 'geographic' && !['geographic', 'customers', 'population', 'roads', 'warehouses']
        .every(key => Array.isArray(geoRes?.data?.layers?.[key]))) throw new Error('Incomplete map')
      if (res.data?.dataset !== dataset || !['records', 'uploads', 'warehouses'].every(k => Array.isArray(res.data[k]))) {
        throw new Error('Incomplete dataset')
      }
      setState(res.data)
      setReady(true)
      setFocusedGeo(null)
      if (geoRes) setOverview(geoRes.data)
    } catch (err) {
      if (signal.aborted) return
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not load dataset from FastAPI.')
    } finally {
      if (!signal.aborted) setLoading(false)
    }
  }, [dataset])

  useEffect(() => {
    const bar = tabs.current
    const current = bar?.querySelector('[aria-current="page"]')
    if (bar && current) {
      bar.scrollLeft = current.offsetLeft - (bar.clientWidth - current.offsetWidth) / 2
    }
    const timer = window.setTimeout(load, 0)
    return () => {
      window.clearTimeout(timer)
      latest.current?.abort()
    }
  }, [load])

  function inspectRegion(row) {
    setFocusedGeo('geographic-' + row.id)
    document.querySelector('.dm-map')?.scrollIntoView({ block: 'start' })
  }

  async function syncAll(notice) {
    setMessage(notice)
    await load()
    void refreshOperations()
  }

  async function handleCreate(payload) {
    await dataApi.create(dataset, payload)
    await syncAll(config.title + ' record added')
  }

  async function handleUpdate(id, version, payload) {
    await dataApi.update(dataset, id, version, payload)
    await syncAll(config.title + ' record updated')
  }

  async function handleDelete(id) {
    await dataApi.remove(dataset, id)
    await syncAll(config.title + ' record removed')
  }

  async function handleImported(count) {
    await syncAll(`Imported ${count} ${config.title.toLowerCase()} record${count === 1 ? '' : 's'}`)
  }

  return (
    <div className="dm-shell">
      {!hideTabs && (
        <nav ref={tabs} className="dm-tabs" aria-label="Data Management datasets">
          {Object.entries(warehouseData).map(([slug, [label, Icon]]) => (
            <Link
              key={slug}
              to={href(slug)}
              className="dm-tab"
              aria-current={slug === page ? 'page' : undefined}
            >
              <Icon size={15} aria-hidden="true" />
              {label}
            </Link>
          ))}
        </nav>
      )}

      <div className="dm-context">
        <p>{config.subtitle}</p>
        <button type="button" className="dm-btn-secondary" disabled={loading} onClick={() => load()}>
          {loading ? 'Refreshing…' : error ? 'Retry' : 'Refresh records'}
        </button>
      </div>
      {error && <p className="auth-error" role="alert">{error}</p>}

      {!ready && loading && <p role="status">Loading records…</p>}
      {ready && <>
        {dataset === 'geographic' && (
          <GeoDataMap
            overview={overview}
            selection={focusedGeo}
            onSelect={setFocusedGeo}
          />
        )}

        <DataUploader
          key={'up-' + dataset}
          dataset={dataset}
          config={config}
          uploads={state.uploads}
          warehouses={state.warehouses}
          onImported={handleImported}
        />

        <DataTable
          key={'tbl-' + dataset}
          dataset={dataset}
          config={config}
          records={state.records}
          warehouses={state.warehouses}
          onCreate={handleCreate}
          onUpdate={handleUpdate}
          onDelete={handleDelete}
          onFocusMap={dataset === 'geographic' ? inspectRegion : undefined}
        />
      </>}
    </div>
  )
}
