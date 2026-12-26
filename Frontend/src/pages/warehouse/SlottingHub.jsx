import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, ArrowRightLeft, Bot, Boxes, CheckCircle2, ClipboardCheck,
  Database, Eye, History, Layers, LayoutGrid, Plus, RefreshCw, Search,
  Sparkles, XCircle,
} from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { apiErrorMessage, inventoryM8Api } from '../../services/inventoryM8'
import { slottingM9Api } from '../../services/slottingM9'
import {
  whSlottingAnalyticsPath, whSlottingHistoryPath, whSlottingLayoutPath,
  whSlottingMovementsPath, whSlottingOptPath, whSlottingPath, whSlottingRecsPath,
} from '../../routes/portals'
import { number } from '../../utils/format'
import FloorPlanSvg from './FloorPlanSvg'
import SlottingAnalyticsPanel from './SlottingAnalyticsPanel'
import './warehouse.css'
import './inventory.css'
import './slotting.css'

const SLOTTING_TABS = [
  ['overview', 'Floor Plan Overview', whSlottingPath, LayoutGrid],
  ['layout', 'Layout & Bins', whSlottingLayoutPath, Layers],
  ['optimization', 'Run Optimization', whSlottingOptPath, Bot],
  ['recommendations', 'Recommendations', whSlottingRecsPath, ClipboardCheck],
  ['movement-tasks', 'Movement Tasks', whSlottingMovementsPath, ArrowRightLeft],
  ['analytics', 'Optimization Analytics', whSlottingAnalyticsPath, Activity],
  ['history', 'History', whSlottingHistoryPath, History],
]

export default function SlottingHub({ tab = 'overview' }) {
  const { data: wsData, refresh: refreshWorkspace } = useWorkspace()
  const facilities = useMemo(() => wsData?.facilities || [], [wsData?.facilities])
  const [selectedWarehouseId, setSelectedWarehouseId] = useState('')
  const activeWarehouseId = selectedWarehouseId || (facilities[0] ? String(facilities[0].id) : '')

  const [layoutView, setLayoutView] = useState(null)
  const [bins, setBins] = useState([])
  const [assignments, setAssignments] = useState([])
  const [products, setProducts] = useState([])
  const [runs, setRuns] = useState([])
  const [activeRunId, setActiveRunId] = useState(null)
  const [recommendations, setRecommendations] = useState([])
  const [metricsView, setMetricsView] = useState(null)
  const [movementTasks, setMovementTasks] = useState([])

  const [selectedRackId, setSelectedRackId] = useState(null)
  const [selectedBinId, setSelectedBinId] = useState(null)
  const [compareRec, setCompareRec] = useState(null)

  // Filters
  const [recSearch, setRecSearch] = useState('')
  const [recZoneFilter, setRecZoneFilter] = useState('')
  const [recClassFilter, setRecClassFilter] = useState('')
  const [recStatusFilter, setRecStatusFilter] = useState('')

  // Optimization config state (example defaults 35/30/20/15 & 80/95)
  const [weights, setWeights] = useState({
    accessibility: '0.35',
    frequency: '0.30',
    utilization: '0.20',
    convenience: '0.15',
  })
  const [abcCut, setAbcCut] = useState({ a: '0.80', b: '0.95' })

  // Layout creation forms
  const [layoutForm, setLayoutForm] = useState({ name: 'Hyderabad Floor v1', length_m: '40', width_m: '28', height_m: '8', grid_rows: '12', grid_cols: '16' })
  const [zoneForm, setZoneForm] = useState({ code: 'Z', name: 'Zone Z', zone_type: 'Standard', x_start: '2', y_start: '1', x_end: '4', y_end: '4' })
  const [aisleForm, setAisleForm] = useState({ zone_id: '', code: 'A02', name: 'Aisle 02', x_start: '1', y_start: '1', x_end: '1', y_end: '10' })
  const [rackForm, setRackForm] = useState({ aisle_id: '', code: 'R03', x_coord: '2', y_coord: '5', allowed_storage_type: 'Standard' })
  const [shelfForm, setShelfForm] = useState({ rack_id: '', code: 'S03', level_number: '3', max_weight_kg: '500' })
  const [binForm, setBinForm] = useState({ shelf_id: '', bin_code: 'B02', length_cm: '120', width_cm: '100', height_cm: '100', max_weight_kg: '500', storage_type: 'Standard' })
  const [assignForm, setAssignForm] = useState({ product_id: '', bin_id: '', assigned_quantity: '10' })

  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [reloadTick, setReloadTick] = useState(0)

  const reload = useCallback(() => setReloadTick(t => t + 1), [])

  useEffect(() => {
    if (!activeWarehouseId) return
    let active = true
    const wid = Number(activeWarehouseId)
    Promise.all([
      slottingM9Api.getLayout(wid).catch(err => (err.response?.status === 404 ? null : Promise.reject(err))),
      slottingM9Api.listStorageLocations(wid).catch(() => ({ items: [] })),
      slottingM9Api.listAssignments({ warehouse_id: wid }).catch(() => ({ items: [] })),
      slottingM9Api.listRuns({ warehouse_id: wid }).catch(() => ({ items: [] })),
      slottingM9Api.listMovementTasks({ warehouse_id: wid }).catch(() => ({ items: [] })),
      inventoryM8Api.listProducts({ page: 1, size: 100 }).catch(() => ({ items: [] })),
    ])
      .then(([layRes, binRes, assRes, runRes, taskRes, prodRes]) => {
        if (!active) return
        setLayoutView(layRes)
        setBins(binRes.items || [])
        setAssignments(assRes.items || [])
        const rList = runRes.items || []
        setRuns(rList)
        setMovementTasks(taskRes.items || [])
        setProducts(prodRes.items || [])
        if (rList.length && (!activeRunId || !rList.some(r => r.id === activeRunId))) {
          setActiveRunId(rList[0].id)
        }
        setError('')
      })
      .catch(err => {
        if (active) setError(apiErrorMessage(err, 'Could not load slotting workspace.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [activeWarehouseId, reloadTick, activeRunId])

  useEffect(() => {
    if (!activeRunId) return
    let active = true
    Promise.all([
      slottingM9Api.getRunRecommendations(activeRunId),
      slottingM9Api.getRunMetrics(activeRunId),
    ])
      .then(([recsRes, metRes]) => {
        if (!active) return
        setRecommendations(recsRes.items || [])
        setMetricsView(metRes)
      })
      .catch(() => {})
    return () => { active = false }
  }, [activeRunId, reloadTick])

  async function handleSeedSample() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const res = await slottingM9Api.seedSample(activeWarehouseId ? Number(activeWarehouseId) : undefined)
      if (!selectedWarehouseId && res.warehouse_id) setSelectedWarehouseId(String(res.warehouse_id))
      setNotice(
        res.already_seeded
          ? 'Synthetic multi-zone warehouse layout already seeded for this facility.'
          : `Seeded synthetic layout (${res.bins_created} bins, ${res.products_seeded} scenario products). Synthetic development sample — not live operational data.`
      )
      await refreshWorkspace()
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not seed slotting sample data.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleRunOptimization(e) {
    if (e) e.preventDefault()
    if (!activeWarehouseId) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const wPayload = {
        accessibility: Number(weights.accessibility || 0),
        frequency: Number(weights.frequency || 0),
        utilization: Number(weights.utilization || 0),
        convenience: Number(weights.convenience || 0),
      }
      const res = await slottingM9Api.runSlotting({
        warehouse_id: Number(activeWarehouseId),
        weights: wPayload,
        abc_thresholds: { a: Number(abcCut.a || 0.8), b: Number(abcCut.b || 0.95) },
      })
      setActiveRunId(res.id)
      setNotice(`Optimization Run #${res.id} completed: ${res.feasible_recommendations} feasible, ${res.unassigned_count} unassigned.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Slotting optimization failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleAcceptRec(rec) {
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.acceptRecommendation(rec.id)
      setNotice(`Accepted recommendation for ${rec.product_name}. Movement Task #${res.movement_task_id} queued.`)
      setCompareRec(null)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not accept recommendation.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleRejectRec(rec) {
    setBusy(true)
    setError('')
    try {
      await slottingM9Api.rejectRecommendation(rec.id, 'Rejected during administrator review')
      setNotice(`Rejected recommendation for ${rec.product_name}.`)
      setCompareRec(null)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not reject recommendation.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCompleteTask(task) {
    setBusy(true)
    setError('')
    try {
      await slottingM9Api.completeMovementTask(task.id, {
        idempotency_key: `ui-mv-${task.id}`,
        notes: 'Physically relocated and verified in warehouse bay',
      })
      setNotice(`Movement Task #${task.id} confirmed. Storage bin capacities updated automatically (total inventory unchanged).`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not confirm movement task.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateLayout(e) {
    e.preventDefault()
    if (!activeWarehouseId) return
    setBusy(true)
    setError('')
    try {
      await slottingM9Api.createLayout(Number(activeWarehouseId), {
        name: layoutForm.name.trim(),
        length_m: Number(layoutForm.length_m).toFixed(2),
        width_m: Number(layoutForm.width_m).toFixed(2),
        height_m: Number(layoutForm.height_m).toFixed(2),
        grid_rows: Number(layoutForm.grid_rows),
        grid_cols: Number(layoutForm.grid_cols),
        dispatch_x: 0,
        dispatch_y: Math.max(0, Number(layoutForm.grid_rows) - 1),
      })
      setNotice('Warehouse floor layout created.')
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Layout validation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateZone(e) {
    e.preventDefault()
    if (!activeWarehouseId) return
    setBusy(true)
    setError('')
    try {
      await slottingM9Api.createZone(Number(activeWarehouseId), {
        code: zoneForm.code.trim(),
        name: zoneForm.name.trim(),
        zone_type: zoneForm.zone_type,
        x_start: Number(zoneForm.x_start),
        y_start: Number(zoneForm.y_start),
        x_end: Number(zoneForm.x_end),
        y_end: Number(zoneForm.y_end),
      })
      setNotice(`Created Zone ${zoneForm.code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Zone validation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateAisle(e) {
    e.preventDefault()
    const zid = aisleForm.zone_id || (layoutView?.zones?.[0] ? String(layoutView.zones[0].id) : '')
    if (!activeWarehouseId || !zid) return
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.createAisle(Number(activeWarehouseId), {
        zone_id: Number(zid),
        code: aisleForm.code.trim(),
        name: aisleForm.name.trim(),
        x_start: Number(aisleForm.x_start),
        y_start: Number(aisleForm.y_start),
        x_end: Number(aisleForm.x_end),
        y_end: Number(aisleForm.y_end),
      })
      setNotice(`Added Aisle ${res.code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Aisle validation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateRack(e) {
    e.preventDefault()
    const aid = rackForm.aisle_id || (layoutView?.aisles?.[0] ? String(layoutView.aisles[0].id) : '')
    if (!activeWarehouseId || !aid) return
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.createRack(Number(activeWarehouseId), {
        aisle_id: Number(aid),
        code: rackForm.code.trim(),
        x_coord: Number(rackForm.x_coord),
        y_coord: Number(rackForm.y_coord),
        allowed_storage_type: rackForm.allowed_storage_type,
      })
      setNotice(`Added Rack ${res.code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Rack validation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateShelf(e) {
    e.preventDefault()
    const rid = shelfForm.rack_id || (layoutView?.racks?.[0] ? String(layoutView.racks[0].id) : '')
    if (!activeWarehouseId || !rid) return
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.createShelf(Number(activeWarehouseId), {
        rack_id: Number(rid),
        code: shelfForm.code.trim(),
        level_number: Number(shelfForm.level_number),
        max_weight_kg: Number(shelfForm.max_weight_kg || 500).toFixed(2),
      })
      setNotice(`Added Shelf ${res.code} (Level ${res.level_number}).`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Shelf validation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleToggleBinStatus(bin) {
    setBusy(true)
    setError('')
    try {
      const nextStatus = bin.status === 'Blocked' ? (bin.occupied_quantity > 0 ? 'Occupied' : 'Available') : 'Blocked'
      await slottingM9Api.updateStorageLocation(bin.id, { status: nextStatus })
      setNotice(`Updated bin ${bin.location_code} to ${nextStatus}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not update bin status.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleDeleteBin(bin) {
    setBusy(true)
    setError('')
    try {
      await slottingM9Api.deleteStorageLocation(bin.id)
      setNotice(`Deleted bin ${bin.location_code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Cannot delete bin.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateBin(e) {
    e.preventDefault()
    const shelfId = binForm.shelf_id || (layoutView?.shelves?.[0] ? String(layoutView.shelves[0].id) : '')
    if (!shelfId) {
      setError('Create a Rack and Shelf before adding bins.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.createStorageLocation({
        shelf_id: Number(shelfId),
        bin_code: binForm.bin_code.trim(),
        length_cm: Number(binForm.length_cm).toFixed(2),
        width_cm: Number(binForm.width_cm).toFixed(2),
        height_cm: Number(binForm.height_cm).toFixed(2),
        max_weight_kg: Number(binForm.max_weight_kg).toFixed(2),
        storage_type: binForm.storage_type,
      })
      setNotice(`Added storage bin ${res.location_code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not add storage bin.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleManualAssign(e) {
    e.preventDefault()
    const pid = assignForm.product_id || (products[0] ? String(products[0].id) : '')
    const bid = assignForm.bin_id || (bins[0] ? String(bins[0].id) : '')
    if (!pid || !bid) return
    setBusy(true)
    setError('')
    try {
      const res = await slottingM9Api.createAssignment({
        product_id: Number(pid),
        bin_id: Number(bid),
        assigned_quantity: Number.parseInt(assignForm.assigned_quantity || '1', 10),
      })
      setNotice(`Assigned ${res.assigned_quantity} units to ${res.location_code}.`)
      reload()
    } catch (err) {
      setError(apiErrorMessage(err, 'Assignment rejected by bin capacity or safety constraints.'))
    } finally {
      setBusy(false)
    }
  }

  const activeRun = runs.find(r => r.id === activeRunId) || runs[0] || null
  const pendingRecs = recommendations.filter(r => r.status === 'Pending')
  const pendingTasks = movementTasks.filter(t => t.status === 'Pending')

  const totalBins = bins.length
  const availBins = bins.filter(b => b.status === 'Available' && b.occupied_quantity === 0).length
  const occBins = bins.filter(b => b.occupied_quantity > 0).length
  const avgUtil = totalBins
    ? Math.round((bins.reduce((s, b) => s + Number(b.volume_utilization_pct || 0), 0) / totalBins) * 10) / 10
    : 0

  const filteredRecs = useMemo(() => {
    const q = recSearch.trim().toLowerCase()
    return recommendations.filter(r => {
      if (recZoneFilter && !(r.recommended_location_code || '').startsWith(recZoneFilter + '-')) return false
      if (recClassFilter && r.abc_class !== recClassFilter) return false
      if (recStatusFilter && r.status !== recStatusFilter) return false
      if (q && !r.product_name.toLowerCase().includes(q) && !r.sku.toLowerCase().includes(q)) return false
      return true
    })
  }, [recommendations, recZoneFilter, recClassFilter, recStatusFilter, recSearch])

  return (
    <div className="m8-shell">
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to="/dashboard/warehouse">Warehouse dashboard</Link>
            <span> / Product Slotting &amp; Space Optimization</span>
          </nav>
          <h1>Product Slotting &amp; Space Optimization</h1>
          <p>Hierarchical Zone → Aisle → Rack → Shelf → Bin layout, SciPy + Dijkstra optimization, and approval-gated movements.</p>
        </div>
        <div className="inline-actions">
          <select
            className="m8-select"
            aria-label="Active Warehouse"
            value={activeWarehouseId}
            onChange={e => setSelectedWarehouseId(e.target.value)}
          >
            {facilities.map(f => <option key={f.id} value={String(f.id)}>{f.name} ({f.city})</option>)}
          </select>
          <button type="button" className="m8-btn" onClick={reload} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          <button type="button" className="m8-btn cyan" onClick={handleSeedSample} disabled={busy}>
            <Database size={15} /> Load Slotting Sample
          </button>
          <button type="button" className="m8-btn primary" onClick={handleRunOptimization} disabled={busy || !layoutView?.layout}>
            <Bot size={15} /> Run Optimization
          </button>
        </div>
      </div>

      <nav className="m8-tabs" aria-label="Slotting optimization sections">
        {SLOTTING_TABS.map(([id, label, path, Icon]) => (
          <Link key={id} to={path} className={tab === id ? 'active' : ''}>
            <Icon size={15} /> {label}
          </Link>
        ))}
      </nav>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      {/* 8 KPI Cards */}
      <section className="m8-kpis" aria-label="Slotting KPI cards">
        <div className="m8-kpi">
          <div className="m8-kpi-head">Total Locations</div>
          <strong>{number(totalBins)}</strong>
          <small>Configured storage bins</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Available Locations <span className="m8-pill green">Free</span></div>
          <strong>{number(availBins)}</strong>
          <small>Zero occupancy</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Occupied Locations</div>
          <strong>{number(occBins)}</strong>
          <small>Active SKU placements</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Storage Utilization</div>
          <strong>{avgUtil}%</strong>
          <small>Actual mean volume fill</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Products Analyzed</div>
          <strong>{number(activeRun?.total_products ?? 0)}</strong>
          <small>Latest optimization scope</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Pending Recs <span className="m8-pill amber">Review</span></div>
          <strong>{number(pendingRecs.length)}</strong>
          <small>Awaiting admin decision</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Movement Tasks <span className="m8-pill cyan">Queue</span></div>
          <strong>{number(pendingTasks.length)}</strong>
          <small>Approved relocations</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Est. Picking Gain <span className="m9-tag-sim">Sim</span></div>
          <strong>{activeRun?.metrics ? `${activeRun.metrics.distance_improvement_pct}%` : '—'}</strong>
          <small>Simulated route reduction</small>
        </div>
      </section>

      {/* TAB: FLOOR PLAN OVERVIEW */}
      {tab === 'overview' && (
        <FloorPlanSvg
          layoutView={layoutView}
          bins={bins}
          recommendations={recommendations}
          binRoutes={metricsView?.bin_routes || {}}
          selectedRackId={selectedRackId}
          selectedBinId={selectedBinId}
          onSelectRack={rack => setSelectedRackId(rack.id)}
          onSelectBin={bin => setSelectedBinId(bin.id)}
        />
      )}

      {/* TAB: LAYOUT & BINS */}
      {tab === 'layout' && (
        <div className="m8-shell">
          <div className="m8-grid-2">
            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Create Floor Layout Version</h2>
              <form onSubmit={handleCreateLayout} className="m8-form-grid">
                <label className="m8-field full">Layout Name
                  <input required value={layoutForm.name} onChange={e => setLayoutForm({ ...layoutForm, name: e.target.value })} />
                </label>
                <label className="m8-field">Length (m)
                  <input type="number" min="4" required value={layoutForm.length_m} onChange={e => setLayoutForm({ ...layoutForm, length_m: e.target.value })} />
                </label>
                <label className="m8-field">Width (m)
                  <input type="number" min="4" required value={layoutForm.width_m} onChange={e => setLayoutForm({ ...layoutForm, width_m: e.target.value })} />
                </label>
                <label className="m8-field">Grid Cols
                  <input type="number" min="4" max="80" required value={layoutForm.grid_cols} onChange={e => setLayoutForm({ ...layoutForm, grid_cols: e.target.value })} />
                </label>
                <label className="m8-field">Grid Rows
                  <input type="number" min="4" max="80" required value={layoutForm.grid_rows} onChange={e => setLayoutForm({ ...layoutForm, grid_rows: e.target.value })} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy}><Plus size={14} /> Save Layout</button>
                </div>
              </form>
            </section>

            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Add Non-Overlapping Zone</h2>
              <form onSubmit={handleCreateZone} className="m8-form-grid">
                <label className="m8-field">Code
                  <input required value={zoneForm.code} onChange={e => setZoneForm({ ...zoneForm, code: e.target.value })} />
                </label>
                <label className="m8-field">Zone Type
                  <select value={zoneForm.zone_type} onChange={e => setZoneForm({ ...zoneForm, zone_type: e.target.value })}>
                    <option value="Standard">Standard</option>
                    <option value="Fast-Moving">Fast-Moving</option>
                    <option value="Heavy">Heavy</option>
                    <option value="Fragile">Fragile</option>
                    <option value="Cold">Cold</option>
                    <option value="Hazardous">Hazardous</option>
                  </select>
                </label>
                <label className="m8-field full">Zone Name
                  <input required value={zoneForm.name} onChange={e => setZoneForm({ ...zoneForm, name: e.target.value })} />
                </label>
                <label className="m8-field">X Start / End (comma)
                  <input value={`${zoneForm.x_start},${zoneForm.x_end}`} onChange={e => {
                    const [a, b] = e.target.value.split(',')
                    setZoneForm({ ...zoneForm, x_start: a || '0', x_end: b || a || '1' })
                  }} />
                </label>
                <label className="m8-field">Y Start / End (comma)
                  <input value={`${zoneForm.y_start},${zoneForm.y_end}`} onChange={e => {
                    const [a, b] = e.target.value.split(',')
                    setZoneForm({ ...zoneForm, y_start: a || '0', y_end: b || a || '1' })
                  }} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy || !layoutView}><Plus size={14} /> Add Zone</button>
                </div>
              </form>
            </section>

            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Add Storage Bin</h2>
              <form onSubmit={handleCreateBin} className="m8-form-grid">
                <label className="m8-field">Shelf
                  <select value={binForm.shelf_id} onChange={e => setBinForm({ ...binForm, shelf_id: e.target.value })}>
                    <option value="">Default first shelf</option>
                    {(layoutView?.shelves || []).map(s => <option key={s.id} value={String(s.id)}>Rack #{s.rack_id} · {s.code} (L{s.level_number})</option>)}
                  </select>
                </label>
                <label className="m8-field">Bin Code
                  <input required value={binForm.bin_code} onChange={e => setBinForm({ ...binForm, bin_code: e.target.value })} />
                </label>
                <label className="m8-field">Dimensions L×W×H (cm)
                  <input value={`${binForm.length_cm}x${binForm.width_cm}x${binForm.height_cm}`} onChange={e => {
                    const [l, w, h] = e.target.value.split('x')
                    setBinForm({ ...binForm, length_cm: l || '100', width_cm: w || '100', height_cm: h || '100' })
                  }} />
                </label>
                <label className="m8-field">Storage Type
                  <select value={binForm.storage_type} onChange={e => setBinForm({ ...binForm, storage_type: e.target.value })}>
                    <option value="Standard">Standard</option>
                    <option value="Fast-Moving">Fast-Moving</option>
                    <option value="Heavy">Heavy</option>
                    <option value="Fragile">Fragile</option>
                    <option value="Cold">Cold</option>
                  </select>
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy || !(layoutView?.shelves?.length)}><Plus size={14} /> Create Bin</button>
                </div>
              </form>
            </section>

            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Manual Product Placement</h2>
              <form onSubmit={handleManualAssign} className="m8-form-grid">
                <label className="m8-field">Product
                  <select value={assignForm.product_id} onChange={e => setAssignForm({ ...assignForm, product_id: e.target.value })}>
                    {products.map(p => <option key={p.id} value={String(p.id)}>{p.name} ({p.handling_type})</option>)}
                  </select>
                </label>
                <label className="m8-field">Destination Bin
                  <select value={assignForm.bin_id} onChange={e => setAssignForm({ ...assignForm, bin_id: e.target.value })}>
                    {bins.map(b => <option key={b.id} value={String(b.id)}>{b.location_code} ({b.storage_type})</option>)}
                  </select>
                </label>
                <label className="m8-field">Assign Quantity
                  <input type="number" min="1" required value={assignForm.assigned_quantity} onChange={e => setAssignForm({ ...assignForm, assigned_quantity: e.target.value })} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy || !bins.length || !products.length}><Boxes size={14} /> Assign to Bin</button>
                </div>
              </form>
            </section>

            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Add Aisle</h2>
              <form onSubmit={handleCreateAisle} className="m8-form-grid">
                <label className="m8-field">Parent Zone
                  <select value={aisleForm.zone_id} onChange={e => setAisleForm({ ...aisleForm, zone_id: e.target.value })}>
                    {(layoutView?.zones || []).map(z => <option key={z.id} value={String(z.id)}>Zone {z.code}</option>)}
                  </select>
                </label>
                <label className="m8-field">Aisle Code
                  <input required value={aisleForm.code} onChange={e => setAisleForm({ ...aisleForm, code: e.target.value })} />
                </label>
                <label className="m8-field full">Aisle Name
                  <input required value={aisleForm.name} onChange={e => setAisleForm({ ...aisleForm, name: e.target.value })} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy || !(layoutView?.zones?.length)}><Plus size={14} /> Add Aisle</button>
                </div>
              </form>
            </section>

            <section className="surface" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, fontWeight: 800, marginBottom: 10 }}>Add Rack &amp; Shelf</h2>
              <form onSubmit={handleCreateRack} className="m8-form-grid" style={{ marginBottom: 12 }}>
                <label className="m8-field">Aisle
                  <select value={rackForm.aisle_id} onChange={e => setRackForm({ ...rackForm, aisle_id: e.target.value })}>
                    {(layoutView?.aisles || []).map(a => <option key={a.id} value={String(a.id)}>Zone {a.zone_id} · {a.code}</option>)}
                  </select>
                </label>
                <label className="m8-field">Rack Code
                  <input required value={rackForm.code} onChange={e => setRackForm({ ...rackForm, code: e.target.value })} />
                </label>
                <label className="m8-field">Rack X Coord
                  <input type="number" min="0" required value={rackForm.x_coord} onChange={e => setRackForm({ ...rackForm, x_coord: e.target.value })} />
                </label>
                <label className="m8-field">Rack Y Coord
                  <input type="number" min="0" required value={rackForm.y_coord} onChange={e => setRackForm({ ...rackForm, y_coord: e.target.value })} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn primary" disabled={busy || !(layoutView?.aisles?.length)}><Plus size={14} /> Add Rack</button>
                </div>
              </form>
              <form onSubmit={handleCreateShelf} className="m8-form-grid">
                <label className="m8-field">Rack
                  <select value={shelfForm.rack_id} onChange={e => setShelfForm({ ...shelfForm, rack_id: e.target.value })}>
                    {(layoutView?.racks || []).map(r => <option key={r.id} value={String(r.id)}>Rack {r.code}</option>)}
                  </select>
                </label>
                <label className="m8-field">Shelf Code
                  <input required value={shelfForm.code} onChange={e => setShelfForm({ ...shelfForm, code: e.target.value })} />
                </label>
                <label className="m8-field">Level #
                  <input type="number" min="1" required value={shelfForm.level_number} onChange={e => setShelfForm({ ...shelfForm, level_number: e.target.value })} />
                </label>
                <label className="m8-field">Max Weight (kg)
                  <input type="number" min="1" required value={shelfForm.max_weight_kg} onChange={e => setShelfForm({ ...shelfForm, max_weight_kg: e.target.value })} />
                </label>
                <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                  <button type="submit" className="m8-btn cyan" disabled={busy || !(layoutView?.racks?.length)}><Plus size={14} /> Add Shelf</button>
                </div>
              </form>
            </section>
          </div>

          <section className="surface">
            <div className="surface-head"><h2>Storage Locations &amp; Occupancy ({bins.length})</h2></div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead><tr><th>Location Code</th><th>Type</th><th>Capacity Vol / Wt</th><th>Occupied Qty</th><th>Status</th><th>Manage</th></tr></thead>
                <tbody>
                  {bins.map(b => (
                    <tr key={b.id}>
                      <td><strong>{b.location_code}</strong></td>
                      <td>{b.storage_type}</td>
                      <td>{b.volume_utilization_pct}% · {b.occupied_weight_kg}/{b.max_weight_kg} kg</td>
                      <td>{number(b.occupied_quantity)}</td>
                      <td><span className={`m8-pill ${b.status === 'Available' ? 'green' : b.status === 'Full' ? 'red' : b.status === 'Blocked' ? 'grey' : 'cyan'}`}>{b.status}</span></td>
                      <td>
                        <div className="m8-actions">
                          <button type="button" className="m8-btn" disabled={busy} onClick={() => handleToggleBinStatus(b)}>
                            {b.status === 'Blocked' ? 'Unblock' : 'Block'}
                          </button>
                          <button type="button" className="m8-btn danger" disabled={busy} onClick={() => handleDeleteBin(b)}>
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {!bins.length && <tr><td colSpan={6} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>No storage bins configured.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <section className="surface">
            <div className="surface-head"><h2>Active Bin Assignments ({assignments.length})</h2></div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead><tr><th>Location Code</th><th>Product / SKU</th><th>Handling</th><th>Assigned Qty</th><th>Weight (kg)</th></tr></thead>
                <tbody>
                  {assignments.map(a => (
                    <tr key={a.id}>
                      <td><strong>{a.location_code}</strong></td>
                      <td>{a.product_name} ({a.sku})</td>
                      <td>{a.handling_type}</td>
                      <td>{number(a.assigned_quantity)}</td>
                      <td>{a.assigned_weight_kg} kg</td>
                    </tr>
                  ))}
                  {!assignments.length && <tr><td colSpan={5} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>No active bin assignments.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* TAB: OPTIMIZATION RUNNER */}
      {tab === 'optimization' && (
        <div className="m8-shell">
          <section className="m8-ai-card" aria-label="Product Slotting Optimization Agent">
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <Sparkles size={20} color="#b7fa69" />
                <div>
                  <h2 style={{ fontSize: 16, fontWeight: 800 }}>LangGraph Product Slotting Optimization Agent</h2>
                  <p style={{ fontSize: 12, color: '#a8cad8', margin: 0 }}>
                    SciPy linear assignment + Dijkstra aisle routing + 3D dimensional/weight/handling hard constraints + Gemini insight
                  </p>
                </div>
              </div>
              <button type="button" className="m8-btn m8-primary" disabled={busy || !layoutView?.layout} onClick={handleRunOptimization}>
                <Bot size={15} /> Run Slotting Optimization
              </button>
            </div>

            <form onSubmit={handleRunOptimization} className="m8-form-grid" style={{ background: 'rgba(255,255,255,.06)', padding: 14, borderRadius: 12 }}>
              <label className="m8-field" style={{ color: '#dff2fa' }}>Accessibility Weight (example 0.35)
                <input type="number" step="0.05" min="0" max="1" value={weights.accessibility} onChange={e => setWeights({ ...weights, accessibility: e.target.value })} />
              </label>
              <label className="m8-field" style={{ color: '#dff2fa' }}>Order Frequency Alignment (example 0.30)
                <input type="number" step="0.05" min="0" max="1" value={weights.frequency} onChange={e => setWeights({ ...weights, frequency: e.target.value })} />
              </label>
              <label className="m8-field" style={{ color: '#dff2fa' }}>Storage Utilization (example 0.20)
                <input type="number" step="0.05" min="0" max="1" value={weights.utilization} onChange={e => setWeights({ ...weights, utilization: e.target.value })} />
              </label>
              <label className="m8-field" style={{ color: '#dff2fa' }}>Handling Convenience (example 0.15)
                <input type="number" step="0.05" min="0" max="1" value={weights.convenience} onChange={e => setWeights({ ...weights, convenience: e.target.value })} />
              </label>
              <label className="m8-field" style={{ color: '#dff2fa' }}>ABC Class A Cumulative Cutoff (0.80)
                <input type="number" step="0.05" min="0.1" max="0.95" value={abcCut.a} onChange={e => setAbcCut({ ...abcCut, a: e.target.value })} />
              </label>
              <label className="m8-field" style={{ color: '#dff2fa' }}>ABC Class B Cumulative Cutoff (0.95)
                <input type="number" step="0.05" min="0.2" max="1" value={abcCut.b} onChange={e => setAbcCut({ ...abcCut, b: e.target.value })} />
              </label>
            </form>

            {activeRun?.ai_explanation?.summary && (
              <div className="m8-ai-grid">
                <div className="m8-ai-box">
                  <h4>Optimization Summary ({activeRun.ai_explanation.ai_provider || 'deterministic'})</h4>
                  <p>{activeRun.ai_explanation.summary}</p>
                </div>
                <div className="m8-ai-box">
                  <h4>ABC Profile & Data Limitations</h4>
                  <p>{activeRun.ai_explanation.abc_breakdown}</p>
                  {(activeRun.ai_explanation.data_limitations || []).length > 0 && (
                    <ul>
                      {activeRun.ai_explanation.data_limitations.map((w, idx) => <li key={idx}>{w}</li>)}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB: RECOMMENDATIONS */}
      {tab === 'recommendations' && (
        <section className="surface">
          <div className="m8-toolbar">
            <div className="m8-search">
              <Search size={15} />
              <input aria-label="Search recommendations" placeholder="Search product or SKU…" value={recSearch} onChange={e => setRecSearch(e.target.value)} />
            </div>
            <select className="m8-select" aria-label="Filter by zone" value={recZoneFilter} onChange={e => setRecZoneFilter(e.target.value)}>
              <option value="">All Zones</option>
              {(layoutView?.zones || []).map(z => <option key={z.id} value={z.code}>Zone {z.code}</option>)}
            </select>
            <select className="m8-select" aria-label="Filter by ABC class" value={recClassFilter} onChange={e => setRecClassFilter(e.target.value)}>
              <option value="">All ABC Classes</option>
              <option value="A">Class A (Priority High)</option>
              <option value="B">Class B (Medium)</option>
              <option value="C">Class C (Low)</option>
            </select>
            <select className="m8-select" aria-label="Filter by recommendation status" value={recStatusFilter} onChange={e => setRecStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="Pending">Pending</option>
              <option value="Accepted">Accepted</option>
              <option value="Rejected">Rejected</option>
              <option value="Executed">Executed</option>
              <option value="Unassigned">Unassigned</option>
            </select>
          </div>

          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>Product / SKU</th>
                  <th>ABC</th>
                  <th>Current → Proposed</th>
                  <th>Qty</th>
                  <th>Dist (Curr → Opt)</th>
                  <th>Score</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredRecs.map(r => (
                  <tr key={r.id}>
                    <td><strong>{r.product_name}</strong><div style={{ fontSize: 11, color: 'var(--muted)' }}>{r.sku} · {r.handling_type}</div></td>
                    <td><span className={`m9-abc ${r.abc_class}`}>{r.abc_class}</span></td>
                    <td>
                      <div style={{ fontSize: 12 }}>
                        {r.current_location_code || 'Unassigned'} → <strong>{r.recommended_location_code || 'None feasible'}</strong>
                      </div>
                    </td>
                    <td>{number(r.recommended_quantity)}</td>
                    <td>{r.current_picking_distance}m → <strong>{r.optimized_picking_distance}m</strong></td>
                    <td>{r.score}</td>
                    <td>
                      <span className={`m8-pill ${r.status === 'Executed' ? 'green' : r.status === 'Accepted' ? 'cyan' : r.status === 'Pending' ? 'amber' : 'red'}`}>
                        {r.status}
                      </span>
                    </td>
                    <td>
                      <div className="m8-actions">
                        <button type="button" className="m8-btn" onClick={() => setCompareRec(r)}><Eye size={13} /> Details</button>
                        {r.status === 'Pending' && r.recommended_bin_id && (
                          <>
                            <button type="button" className="m8-btn primary" disabled={busy} onClick={() => handleAcceptRec(r)}><CheckCircle2 size={13} /> Accept</button>
                            <button type="button" className="m8-btn danger" disabled={busy} onClick={() => handleRejectRec(r)}><XCircle size={13} /> Reject</button>
                          </>
                        )}
                        {r.movement_task_id && (
                          <Link className="m8-btn cyan" to={whSlottingMovementsPath}>Task #{r.movement_task_id}</Link>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {!filteredRecs.length && (
                  <tr><td colSpan={8} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No slotting recommendations yet. Click Run Optimization above.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB: MOVEMENT TASKS */}
      {tab === 'movement-tasks' && (
        <section className="surface">
          <div className="surface-head"><h2>Product Movement Tasks ({movementTasks.length})</h2></div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead><tr><th>Task</th><th>Product / SKU</th><th>From Bin → To Bin</th><th>Qty</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {movementTasks.map(t => (
                  <tr key={t.id}>
                    <td><strong>#{t.id}</strong></td>
                    <td>{t.product_name} ({t.sku})</td>
                    <td>{t.from_location_code} → <strong>{t.to_location_code}</strong></td>
                    <td>{number(t.quantity)}</td>
                    <td><span className={`m8-pill ${t.status === 'Completed' ? 'green' : 'amber'}`}>{t.status}</span></td>
                    <td>
                      {t.status === 'Pending' ? (
                        <button type="button" className="m8-btn primary" disabled={busy} onClick={() => handleCompleteTask(t)}>
                          <CheckCircle2 size={14} /> Confirm Movement
                        </button>
                      ) : (
                        <span style={{ fontSize: 12, color: 'var(--muted)' }}>Completed {t.completed_at}</span>
                      )}
                    </td>
                  </tr>
                ))}
                {!movementTasks.length && (
                  <tr><td colSpan={6} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>Accept a slotting recommendation to create a movement task.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB: ANALYTICS & HISTORY */}
      {(tab === 'analytics' || tab === 'history') && (
        <SlottingAnalyticsPanel
          activeRun={activeRun}
          metricsView={metricsView}
          bins={bins}
          runs={runs}
          onSelectRun={r => setActiveRunId(r.id)}
        />
      )}

      {/* Side-by-Side Comparison Modal */}
      {compareRec && (
        <div className="m8-modal-backdrop" role="presentation">
          <div className="m8-modal" role="dialog" aria-modal="true" aria-label="Slotting Placement Comparison">
            <h2 style={{ fontSize: 17, fontWeight: 800, marginBottom: 8 }}>
              Placement Comparison · {compareRec.product_name}
            </h2>
            <p style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 12 }}>
              SKU: {compareRec.sku} · ABC Class: {compareRec.abc_class} · Score: {compareRec.score}/100
            </p>
            <div className="m9-compare">
              <div>
                <h4 style={{ fontSize: 12, fontWeight: 800, color: '#475569' }}>CURRENT PLACEMENT</h4>
                <p><strong>Location:</strong> {compareRec.current_location_code || 'Unassigned'}</p>
                <p><strong>Picking Dist:</strong> {compareRec.current_picking_distance} m</p>
              </div>
              <div>
                <h4 style={{ fontSize: 12, fontWeight: 800, color: '#007450' }}>PROPOSED PLACEMENT</h4>
                <p><strong>Location:</strong> {compareRec.recommended_location_code || 'None feasible'}</p>
                <p><strong>Picking Dist:</strong> {compareRec.optimized_picking_distance} m</p>
              </div>
            </div>
            <p style={{ fontSize: 13, marginTop: 12 }}><strong>Agent Rationale:</strong> {compareRec.reason}</p>
            <div className="m8-actions" style={{ justifyContent: 'flex-end', marginTop: 16 }}>
              <button type="button" className="m8-btn" onClick={() => setCompareRec(null)}>Close</button>
              {compareRec.status === 'Pending' && compareRec.recommended_bin_id && (
                <>
                  <button type="button" className="m8-btn danger" disabled={busy} onClick={() => handleRejectRec(compareRec)}>Reject</button>
                  <button type="button" className="m8-btn primary" disabled={busy} onClick={() => handleAcceptRec(compareRec)}>Accept & Create Task</button>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
