import { useEffect, useState } from 'react'
import { Navigation } from 'lucide-react'
import ProposalEditor from './ProposalEditor'
import { Link } from 'react-router-dom'
import Dialog from '../../components/common/Dialog'
import WarehouseMap from '../../components/map/WarehouseMap'
import { useWorkspace } from '../../context/workspace'
import { coordinatorApi } from '../../services/coordinator'
import { companyAnalysisPath } from '../../routes/portals'
import { mapsApi } from '../../services/maps'
import { warehouseApi } from '../../services/warehouse'
import { money, number, units } from '../../utils/format'
import { Badge } from '../../components/tables/Records'

const reviews = { Submitted: ['Under review'], 'Under review': ['Approved', 'Rejected'] }
const buttons = { 'Under review': 'Start review', Approved: 'Approve', Rejected: 'Reject' }

export default function RecordDialog({ row: initial, close }) {
  const { role, commit, data, href } = useWorkspace()
  const row = data.plans.find(item => item.id === initial.id) || initial
  const offer = data.proposals?.find(item => item.request === row.id)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [coordRun, setCoordRun] = useState(null)
  const [coordBusy, setCoordBusy] = useState(false)
  const [routeState, setRouteState] = useState(null)
  const [routeBusy, setRouteBusy] = useState(false)
  const actions = role === 'warehouse' && reviews[row.status]

  const reqCoords = row.latitude != null && row.longitude != null
    ? { lat: Number(row.latitude), lon: Number(row.longitude) }
    : (data.centres?.[row.city] ? { lat: data.centres[row.city][0], lon: data.centres[row.city][1] } : null)
  const whFacility = (data.facilities || []).find(f => f.latitude != null && f.longitude != null)

  async function computeRequestRoute() {
    if (!reqCoords || !whFacility || routeBusy) return
    setRouteBusy(true)
    setError('')
    try {
      const res = await mapsApi.computeRoute({
        origin_lat: Number(reqCoords.lat),
        origin_lon: Number(reqCoords.lon),
        dest_lat: Number(whFacility.latitude),
        dest_lon: Number(whFacility.longitude),
        alternatives: false,
      })
      setRouteState(res)
    } catch (err) {
      setError(err.response?.data?.detail || 'Google Routes API could not calculate distance.')
    } finally {
      setRouteBusy(false)
    }
  }

  useEffect(() => {
    if (role !== 'warehouse' || !row.registered) return
    const controller = new AbortController()
    coordinatorApi.getWarehouseRequestRun(row.id, controller.signal)
      .then(res => { if (!controller.signal.aborted) setCoordRun(res.run) })
      .catch(() => {})
    return () => controller.abort()
  }, [role, row.id, row.registered])

  async function runWarehouseCoord() {
    if (coordBusy) return
    setCoordBusy(true)
    try {
      const next = await coordinatorApi.runWarehouseRequest(row.id)
      setCoordRun(next)
    } catch {
      setError('Could not run Coordinator Agent for this request.')
    } finally {
      setCoordBusy(false)
    }
  }

  async function change(status) {
    if (busy) return
    setBusy(true)
    try {
      await commit(warehouseApi.changeStatus(row.id, status), 'Request updated · ' + status)
      close()
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not confirm the status change. Refresh to check.')
      setBusy(false)
    }
  }

  return <Dialog title={'Company request #' + row.id} close={close}>
    <Badge value={row.status} />
    <h3 className="mt-4 text-lg font-bold wrap-anywhere">{row.company}</h3>
    <p>{row.service} · {row.city}</p>
    <p>{row.storage} · {units(row.capacity)}</p>
    {row.product_category && <p>{row.product_category} · {number(row.expected_units)} units</p>}
    <dl className="co-details">
      <dt>Business requirements</dt><dd>{row.notes}</dd>
      {row.preferred_budget_inr != null && <><dt>Preferred budget</dt><dd>{money(row.preferred_budget_inr)}</dd></>}
      {row.transport && <><dt>Transportation</dt><dd>{row.transport}</dd></>}
      {row.instructions && <><dt>Instructions</dt><dd>{row.instructions}</dd></>}
    </dl>
    {row.provider && <p>Provider · {row.provider}</p>}
    <div className="muted">
      <p>Submitted {row.submitted} IST</p>
      {row.reviewed && <p>Review started {row.reviewed} IST</p>}
      {row.decided && <p>{row.status} {row.decided} IST</p>}
      {role === 'company' && offer && <Link className="text-action" onClick={close} to={href('planning') + '?proposal=' + offer.id}>View proposal · {offer.status}</Link>}
      {role === 'company' && <Link className="text-action" onClick={close} to={companyAnalysisPath + '?request=' + row.id}>View AI agent analysis</Link>}
      {role === 'company' && row.status === 'Approved' && !offer && <p>Waiting for a published proposal.</p>}
    </div>
    {role === 'warehouse' && row.registered && (
      <section className="surface padded" style={{ marginTop: 12 }} aria-label="Warehouse coordinator review">
        <div className="surface-head" style={{ padding: 0 }}>
          <b>Coordinator AI Evaluation</b>
          <button type="button" className="text-action" disabled={coordBusy} onClick={runWarehouseCoord}>
            {coordBusy ? 'Running…' : coordRun ? 'Re-run AI Agents' : 'Run Coordinator Agent'}
          </button>
        </div>
        {coordRun?.summary?.top_location ? (
          <p className="muted" style={{ margin: '6px 0 0' }}>
            #1 {coordRun.summary.top_location.location_name} ({coordRun.summary.top_location.city}) · Overall {coordRun.summary.top_location.overall_score}/100
          </p>
        ) : (
          <p className="muted" style={{ margin: '6px 0 0' }}>Run Coordinator Agent to evaluate all 4 analysis agents for this request.</p>
        )}
      </section>
    )}
    {role === 'warehouse' && row.registered && row.status === 'Approved' && <ProposalEditor row={row} />}
    {reqCoords && (
      <section className="surface padded" style={{ marginTop: 12 }} aria-label="Request geographic route preview">
        <div className="surface-head" style={{ padding: '0 0 8px' }}>
          <b>Request Target vs Facility Route</b>
          {whFacility && (
            <button type="button" className="text-action" disabled={routeBusy} onClick={computeRequestRoute}>
              <Navigation size={13} /> {routeBusy ? 'Computing…' : 'Compute Route'}
            </button>
          )}
        </div>
        <WarehouseMap
          ariaLabel="Company request location map"
          height={220}
          showLegend={false}
          markers={[
            {
              id: `req-${row.id}`,
              lat: reqCoords.lat,
              lon: reqCoords.lon,
              category: 'customer',
              title: `${row.company} (${row.city})`,
              info: { name: row.company, address: row.city, summary_note: `Requested capacity: ${units(row.capacity)}` },
              allowRoute: false,
            },
            ...(whFacility ? [{
              id: `wh-${whFacility.id}`,
              lat: whFacility.latitude,
              lon: whFacility.longitude,
              category: 'warehouse',
              title: whFacility.name,
              info: {
                warehouse_id: whFacility.id,
                warehouse_name: whFacility.name,
                city: whFacility.city,
                available_area: whFacility.available_area,
              },
              allowRoute: false,
            }] : []),
          ]}
          polylines={routeState?.path?.length >= 2 ? [{ id: 'dlg-route', positions: routeState.path, color: '#16a34a', weight: 4 }] : []}
          userRole={role}
        />
        {routeState && (
          <p className="muted" style={{ margin: '6px 0 0' }}>
            Driving distance: <strong>{routeState.distance_km} km</strong> · ETA {routeState.travel_time_min} min
          </p>
        )}
      </section>
    )}
    {error && <p role="alert" className="auth-error">{error}</p>}
    {actions && <div className="inline-actions">{actions.map(status =>
      <button disabled={busy} key={status} onClick={() => change(status)}>{buttons[status]}</button>)}</div>}
  </Dialog>
}
