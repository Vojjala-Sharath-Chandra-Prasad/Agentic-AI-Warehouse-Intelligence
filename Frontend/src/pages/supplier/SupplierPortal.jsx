import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BookOpen, CheckCircle2, ClipboardList, ExternalLink, LayoutDashboard, Navigation, PackagePlus,
  Plus, RefreshCw, Truck, XCircle,
} from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import { useAuth } from '../../context/auth'
import { apiErrorMessage, inventoryM8Api } from '../../services/inventoryM8'
import { mapsApi, openInGoogleMapsUrl } from '../../services/maps'
import {
  supDashboardPath, supDeliveriesPath, supIncomingPath,
  supOrdersPath, supProductsPath,
} from '../../routes/portals'
import { money, number } from '../../utils/format'
import '../warehouse/warehouse.css'
import '../warehouse/inventory.css'

const SUPPLIER_TABS = [
  ['dashboard', 'Supplier Overview', supDashboardPath, LayoutDashboard],
  ['products', 'Product Catalog', supProductsPath, PackagePlus],
  ['incoming', 'Incoming Requests', supIncomingPath, ClipboardList],
  ['orders', 'Order Processing', supOrdersPath, BookOpen],
  ['deliveries', 'Deliveries & History', supDeliveriesPath, Truck],
]

function statusPill(status) {
  const cls =
    ['Received', 'Delivered'].includes(status) ? 'green'
      : ['Dispatched', 'Processing', 'Partially Received'].includes(status) ? 'cyan'
        : ['Pending', 'Accepted'].includes(status) ? 'amber'
          : 'red'
  return <span className={`m8-pill ${cls}`}>{status}</span>
}

export default function SupplierPortal({ tab = 'dashboard' }) {
  const { user } = useAuth()
  const [catalog, setCatalog] = useState([])
  const [requests, setRequests] = useState([])
  const [selectedRoutePrId, setSelectedRoutePrId] = useState(null)
  const [routeInfo, setRouteInfo] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Add/Edit Catalog modal/form
  const [catForm, setCatForm] = useState({
    id: null,
    sku: '',
    product_name: '',
    category: 'Packaging',
    unit_price_inr: '250.00',
    available_quantity: '100',
    unit: 'Units',
    lead_time_days: '3',
    is_available: true,
  })
  const [rejectTarget, setRejectTarget] = useState(null)
  const [rejectRemarks, setRejectRemarks] = useState('')
  const [dispatchTarget, setDispatchTarget] = useState(null)
  const [dispatchRef, setDispatchRef] = useState('')
  const [dispatchQty, setDispatchQty] = useState('')
  const [modalError, setModalError] = useState('')
  const [reloadTick, setReloadTick] = useState(0)

  const loadData = useCallback(() => {
    setLoading(true)
    setReloadTick(t => t + 1)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      inventoryM8Api.getMyCatalog(),
      inventoryM8Api.listPurchaseRequests(),
    ])
      .then(([catRes, prRes]) => {
        if (!active) return
        setCatalog(catRes.items || [])
        setRequests(prRes.items || [])
        setError('')
      })
      .catch(err => {
        if (!active) return
        setError(apiErrorMessage(err, 'Failed to load supplier portal records.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [reloadTick])

  async function saveCatalogItem(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      if (!catForm.product_name.trim() || !catForm.category.trim() || (!catForm.id && !catForm.sku.trim())) {
        setError('SKU, Product Name, and Category are required.')
        setBusy(false)
        return
      }
      if (catForm.id) {
        await inventoryM8Api.updateCatalogItem(catForm.id, {
          product_name: catForm.product_name.trim(),
          category: catForm.category.trim(),
          unit_price_inr: Number(catForm.unit_price_inr || 0).toFixed(2),
          available_quantity: Math.max(0, Number.parseInt(catForm.available_quantity || '0', 10)),
          unit: catForm.unit.trim() || 'Units',
          lead_time_days: Math.max(1, Number.parseInt(catForm.lead_time_days || '3', 10)),
          is_available: catForm.is_available,
        })
        setNotice(`Updated supplier catalog item "${catForm.product_name}".`)
      } else {
        await inventoryM8Api.addCatalogItem({
          sku: catForm.sku.trim(),
          product_name: catForm.product_name.trim(),
          category: catForm.category.trim(),
          unit_price_inr: Number(catForm.unit_price_inr || 0).toFixed(2),
          available_quantity: Math.max(0, Number.parseInt(catForm.available_quantity || '0', 10)),
          unit: catForm.unit.trim() || 'Units',
          lead_time_days: Math.max(1, Number.parseInt(catForm.lead_time_days || '3', 10)),
          is_available: catForm.is_available,
        })
        setNotice(`Added "${catForm.product_name}" to supplier catalog.`)
      }
      setCatForm({
        id: null, sku: '', product_name: '', category: 'Packaging',
        unit_price_inr: '250.00', available_quantity: '100', unit: 'Units',
        lead_time_days: '3', is_available: true,
      })
      await loadData()
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not save catalog item.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleAccept(pr) {
    setBusy(true)
    setError('')
    try {
      const res = await inventoryM8Api.acceptRequest(pr.id)
      setNotice(`Accepted purchase request ${res.request_number}. Ready to prepare & dispatch.`)
      await loadData()
    } catch (err) {
      setError(apiErrorMessage(err, 'Failed to accept request.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleRejectSubmit(e) {
    e.preventDefault()
    if (!rejectTarget) return
    if (rejectRemarks.trim().length < 3) {
      setModalError('Provide a rejection reason of at least 3 characters.')
      return
    }
    setBusy(true)
    setError('')
    setModalError('')
    try {
      const res = await inventoryM8Api.rejectRequest(rejectTarget.id, rejectRemarks.trim())
      setNotice(`Rejected purchase request ${res.request_number}.`)
      setRejectTarget(null)
      setRejectRemarks('')
      await loadData()
    } catch (err) {
      setModalError(apiErrorMessage(err, 'Failed to reject request.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleDispatchSubmit(e) {
    e.preventDefault()
    if (!dispatchTarget) return
    setBusy(true)
    setError('')
    setModalError('')
    try {
      const payload = {
        dispatch_reference: dispatchRef.trim() || `LR-${Date.now().toString().slice(-6)}`,
        notes: 'Dispatched to warehouse dock',
      }
      const firstItem = dispatchTarget.items?.[0]
      const qtyVal = Number.parseInt(dispatchQty, 10)
      if (firstItem && dispatchTarget.items.length === 1) {
        const remaining = Math.max(0, firstItem.requested_quantity - firstItem.received_quantity)
        if (!Number.isInteger(qtyVal) || qtyVal <= 0 || qtyVal > remaining) {
          setModalError(`Dispatch quantity must be between 1 and ${remaining}.`)
          setBusy(false)
          return
        }
        payload.items = [{ purchase_request_item_id: firstItem.id, quantity: qtyVal }]
      }
      const res = await inventoryM8Api.dispatchRequest(dispatchTarget.id, payload)
      setNotice(`Dispatched ${res.request_number}. Warehouse confirmation is required to update warehouse stock.`)
      setDispatchTarget(null)
      setDispatchRef('')
      setDispatchQty('')
      await loadData()
    } catch (err) {
      setModalError(apiErrorMessage(err, 'Dispatch failed.'))
    } finally {
      setBusy(false)
    }
  }

  const pendingReqs = requests.filter(r => r.status === 'Pending')
  const activeOrders = requests.filter(r => ['Accepted', 'Processing', 'Partially Received'].includes(r.status))
  const allDeliveries = requests.flatMap(pr =>
    (pr.deliveries || []).map(d => ({ ...d, request_number: pr.request_number, warehouse_name: pr.warehouse_name }))
  )
  const routePr = requests.find(r => r.id === selectedRoutePrId) || requests.find(r => r.warehouse_latitude != null) || null

  async function computeDeliveryRoute(pr) {
    if (!pr || pr.warehouse_latitude == null || pr.warehouse_longitude == null) return
    const supLat = pr.supplier_latitude ?? user?.latitude
    const supLon = pr.supplier_longitude ?? user?.longitude
    if (supLat == null || supLon == null) {
      setError('Add supplier location coordinates in Profile and Settings or use Open in Google Maps.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const res = await mapsApi.computeRoute({
        origin_lat: Number(supLat),
        origin_lon: Number(supLon),
        dest_lat: Number(pr.warehouse_latitude),
        dest_lon: Number(pr.warehouse_longitude),
        alternatives: false,
      })
      setSelectedRoutePrId(pr.id)
      setRouteInfo({ prNumber: pr.request_number, warehouseName: pr.warehouse_name, ...res })
    } catch (err) {
      setError(err.response?.data?.detail || 'Google Routes API could not calculate delivery route.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="m8-shell">
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to="/dashboard/supplier">Supplier dashboard</Link>
            <span> / Fulfillment &amp; Catalog</span>
          </nav>
          <h1>Supplier Operations Portal</h1>
          <p>Live MySQL catalog pricing (INR), assigned warehouse replenishment requests, and dispatch tracking.</p>
        </div>
        <div className="inline-actions">
          <button type="button" className="m8-btn" onClick={loadData} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </div>

      <nav className="m8-tabs" aria-label="Supplier sections">
        {SUPPLIER_TABS.map(([id, label, path, Icon]) => (
          <Link key={id} to={path} className={tab === id ? 'active' : ''}>
            <Icon size={15} /> {label}
          </Link>
        ))}
      </nav>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <section className="m8-kpis">
        <div className="m8-kpi">
          <div className="m8-kpi-head">Catalog SKUs</div>
          <strong>{number(catalog.length)}</strong>
          <small>Active listed products</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Incoming Requests <span className="m8-pill amber">Pending</span></div>
          <strong>{number(pendingReqs.length)}</strong>
          <small>Awaiting accept / reject</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Orders to Dispatch <span className="m8-pill cyan">Active</span></div>
          <strong>{number(activeOrders.length)}</strong>
          <small>Accepted or partial balance</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Deliveries Sent <span className="m8-pill green">Tracked</span></div>
          <strong>{number(allDeliveries.length)}</strong>
          <small>Confirmed or in transit</small>
        </div>
      </section>

      {(tab === 'products' || tab === 'dashboard') && (
        <div className="m8-shell">
          <section className="surface" style={{ padding: 20 }}>
            <h2 style={{ fontSize: 16, fontWeight: 800, marginBottom: 12 }}>
              {catForm.id ? `Edit Catalog Item (${catForm.sku})` : 'Add Product to Supplier Catalog'}
            </h2>
            <form onSubmit={saveCatalogItem} className="m8-form-grid">
              {!catForm.id && (
                <label className="m8-field">SKU
                  <input required value={catForm.sku} onChange={e => setCatForm({ ...catForm, sku: e.target.value })} placeholder="SKU-SUP-501" />
                </label>
              )}
              <label className="m8-field">Product Name
                <input required value={catForm.product_name} onChange={e => setCatForm({ ...catForm, product_name: e.target.value })} placeholder="Corrugated Boxes 5-Ply" />
              </label>
              <label className="m8-field">Category
                <input required value={catForm.category} onChange={e => setCatForm({ ...catForm, category: e.target.value })} />
              </label>
              <label className="m8-field">Unit Price (INR)
                <input type="number" step="0.01" min="0" required value={catForm.unit_price_inr} onChange={e => setCatForm({ ...catForm, unit_price_inr: e.target.value })} />
              </label>
              <label className="m8-field">Available Stock
                <input type="number" min="0" required value={catForm.available_quantity} onChange={e => setCatForm({ ...catForm, available_quantity: e.target.value })} />
              </label>
              <label className="m8-field">Lead Time (Days)
                <input type="number" min="1" required value={catForm.lead_time_days} onChange={e => setCatForm({ ...catForm, lead_time_days: e.target.value })} />
              </label>
              <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
                <button type="submit" className="m8-btn primary" disabled={busy}>
                  <Plus size={15} /> {catForm.id ? 'Update Product' : 'Add to Catalog'}
                </button>
                {catForm.id && (
                  <button
                    type="button"
                    className="m8-btn"
                    onClick={() => setCatForm({
                      id: null, sku: '', product_name: '', category: 'Packaging',
                      unit_price_inr: '250.00', available_quantity: '100', unit: 'Units',
                      lead_time_days: '3', is_available: true,
                    })}
                  >
                    Cancel Edit
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="surface">
            <div className="surface-head"><h2>My Product Catalog ({catalog.length})</h2></div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead>
                  <tr><th>SKU</th><th>Product</th><th>Category</th><th>Price (INR)</th><th>Avail Qty</th><th>Lead Time</th><th>Status</th><th>Edit</th></tr>
                </thead>
                <tbody>
                  {catalog.map(item => (
                    <tr key={item.id}>
                      <td><strong>{item.sku}</strong></td>
                      <td>{item.product_name}</td>
                      <td>{item.category}</td>
                      <td>{money(Math.round(item.unit_price_inr || 0))} / {item.unit}</td>
                      <td>{number(item.available_quantity)}</td>
                      <td>{item.lead_time_days} days</td>
                      <td><span className={`m8-pill ${item.is_available ? 'green' : 'grey'}`}>{item.is_available ? 'Available' : 'Paused'}</span></td>
                      <td>
                        <button
                          type="button"
                          className="m8-btn"
                          onClick={() => setCatForm({
                            id: item.id,
                            sku: item.sku,
                            product_name: item.product_name,
                            category: item.category,
                            unit_price_inr: String(item.unit_price_inr),
                            available_quantity: String(item.available_quantity),
                            unit: item.unit,
                            lead_time_days: String(item.lead_time_days),
                            is_available: item.is_available,
                          })}
                        >
                          Edit
                        </button>
                      </td>
                    </tr>
                  ))}
                  {!catalog.length && (
                    <tr><td colSpan={8} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>No supplier catalog products yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {(tab === 'incoming' || tab === 'orders' || tab === 'dashboard') && (
        <section className="surface">
          <div className="surface-head">
            <h2>Assigned Purchase Requests ({requests.length})</h2>
          </div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>Request</th>
                  <th>Warehouse</th>
                  <th>Requested Products & Qty</th>
                  <th>Expected Delivery</th>
                  <th>Est. Value (INR)</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {requests.map(pr => {
                  const first = pr.items?.[0]
                  const remaining = first ? Math.max(0, first.requested_quantity - first.received_quantity) : 0
                  return (
                    <tr key={pr.id}>
                      <td><strong>{pr.request_number}</strong></td>
                      <td>{pr.warehouse_name}</td>
                      <td>
                        {(pr.items || []).map(it => (
                          <div key={it.id} style={{ fontSize: 12 }}>
                            {it.product_name} ({it.sku}): <strong>{it.received_quantity}/{it.requested_quantity}</strong> received
                          </div>
                        ))}
                      </td>
                      <td>{pr.expected_delivery_date || '—'}</td>
                      <td>{money(Math.round(pr.total_estimated_cost || 0))}</td>
                      <td>{statusPill(pr.status)}</td>
                      <td>
                        <div className="m8-actions">
                          {pr.status === 'Pending' && (
                            <>
                              <button type="button" className="m8-btn primary" disabled={busy} onClick={() => handleAccept(pr)}>
                                <CheckCircle2 size={14} /> Accept
                              </button>
                              <button type="button" className="m8-btn danger" disabled={busy} onClick={() => { setModalError(''); setRejectTarget(pr) }}>
                                <XCircle size={14} /> Reject
                              </button>
                            </>
                          )}
                          {['Accepted', 'Processing', 'Partially Received'].includes(pr.status) && (
                            <button
                              type="button"
                              className="m8-btn cyan"
                              disabled={busy}
                              onClick={() => {
                                setModalError('')
                                setDispatchTarget(pr)
                                setDispatchQty(String(remaining || ''))
                              }}
                            >
                              <Truck size={14} /> Dispatch
                            </button>
                          )}
                          {pr.warehouse_latitude != null && pr.warehouse_longitude != null && (
                            <>
                              <button
                                type="button"
                                className="m8-btn"
                                disabled={busy}
                                onClick={() => void computeDeliveryRoute(pr)}
                              >
                                <Navigation size={14} /> Route
                              </button>
                              <a
                                className="m8-btn"
                                target="_blank"
                                rel="noreferrer"
                                href={openInGoogleMapsUrl({
                                  latitude: pr.warehouse_latitude,
                                  longitude: pr.warehouse_longitude,
                                  label: pr.warehouse_address || pr.warehouse_name,
                                })}
                              >
                                <ExternalLink size={14} /> Maps
                              </a>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
                {!requests.length && (
                  <tr><td colSpan={7} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No incoming warehouse requests assigned to your supplier profile yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {(tab === 'incoming' || tab === 'orders' || tab === 'dashboard') && routePr && (
        <section className="surface" style={{ padding: 18 }}>
          <div className="surface-head" style={{ padding: '0 0 10px' }}>
            <div>
              <h2>Authorized Warehouse Delivery Map ({routePr.request_number})</h2>
              <small>Yellow pin marks supplier dispatch origin · Blue pin marks authorized requesting warehouse</small>
            </div>
            {routeInfo && (
              <span className="m8-pill green">
                {routeInfo.prNumber} → {routeInfo.warehouseName}: {routeInfo.distance_km} km ({routeInfo.travel_time_min} min drive)
              </span>
            )}
          </div>
          <WarehouseMap
            ariaLabel="Supplier delivery route Google Map"
            height={280}
            userRole="supplier"
            legendCategories={['supplier', 'warehouse', 'selected']}
            markers={[
              ...(routePr.warehouse_latitude != null && routePr.warehouse_longitude != null ? [{
                id: `wh-${routePr.warehouse_id}`,
                lat: routePr.warehouse_latitude,
                lon: routePr.warehouse_longitude,
                category: 'warehouse',
                title: routePr.warehouse_name,
                info: {
                  warehouse_id: routePr.warehouse_id,
                  warehouse_name: routePr.warehouse_name,
                  address: routePr.warehouse_address || routePr.warehouse_city,
                  city: routePr.warehouse_city,
                },
                onClick: () => void computeDeliveryRoute(routePr),
              }] : []),
              ...((routePr.supplier_latitude ?? user?.latitude) != null && (routePr.supplier_longitude ?? user?.longitude) != null ? [{
                id: 'sup-origin',
                lat: routePr.supplier_latitude ?? user?.latitude,
                lon: routePr.supplier_longitude ?? user?.longitude,
                category: 'supplier',
                title: user?.organization_name || 'Supplier Origin',
                info: {
                  name: user?.organization_name || 'Supplier Origin',
                  city: routePr.supplier_city || user?.city,
                },
                allowRoute: false,
              }] : []),
            ]}
            polylines={routeInfo?.path?.length >= 2 ? [{ id: 'sup-delivery-route', positions: routeInfo.path, color: '#eab308', weight: 4 }] : []}
            onAction={(action) => {
              if (action === 'route') void computeDeliveryRoute(routePr)
            }}
          />
        </section>
      )}

      {tab === 'deliveries' && (
        <section className="surface">
          <div className="surface-head"><h2>Dispatched Deliveries & Receipt Confirmation History</h2></div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr><th>Delivery ID</th><th>Request</th><th>Warehouse</th><th>Ref / LR</th><th>Status</th><th>Dispatched At</th><th>Confirmed At</th></tr>
              </thead>
              <tbody>
                {allDeliveries.map(d => (
                  <tr key={d.id}>
                    <td>#{d.id}</td>
                    <td><strong>{d.request_number}</strong></td>
                    <td>{d.warehouse_name}</td>
                    <td>{d.dispatch_reference || '—'}</td>
                    <td>{statusPill(d.status)}</td>
                    <td>{d.dispatched_at || '—'}</td>
                    <td>{d.confirmed_at || 'Pending Warehouse Receipt'}</td>
                  </tr>
                ))}
                {!allDeliveries.length && (
                  <tr><td colSpan={7} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No deliveries dispatched yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {rejectTarget && (
        <div className="m8-modal-backdrop" role="presentation">
          <form className="m8-modal" role="dialog" aria-modal="true" aria-label="Reject Request" onSubmit={handleRejectSubmit}>
            <h2 style={{ fontSize: 16, fontWeight: 800, marginBottom: 8 }}>Reject {rejectTarget.request_number}</h2>
            {modalError && <p className="auth-error" role="alert">{modalError}</p>}
            <label className="m8-field">Reason for Rejection (minimum 3 characters)
              <textarea required minLength={3} rows={3} value={rejectRemarks} onChange={e => setRejectRemarks(e.target.value)} placeholder="e.g. Stock shortage until next week" />
            </label>
            <div className="m8-actions" style={{ justifyContent: 'flex-end', marginTop: 12 }}>
              <button type="button" className="m8-btn" onClick={() => { setModalError(''); setRejectTarget(null) }}>Cancel</button>
              <button type="submit" className="m8-btn danger" disabled={busy}>Confirm Reject</button>
            </div>
          </form>
        </div>
      )}

      {dispatchTarget && (
        <div className="m8-modal-backdrop" role="presentation">
          <form className="m8-modal" role="dialog" aria-modal="true" aria-label="Dispatch Delivery" onSubmit={handleDispatchSubmit}>
            <h2 style={{ fontSize: 16, fontWeight: 800, marginBottom: 8 }}>Dispatch {dispatchTarget.request_number}</h2>
            {modalError && <p className="auth-error" role="alert">{modalError}</p>}
            <div className="m8-form-grid">
              <label className="m8-field">Transport / LR Reference
                <input value={dispatchRef} onChange={e => setDispatchRef(e.target.value)} placeholder="LR-HYD-9021" />
              </label>
              {dispatchTarget.items?.length === 1 && (
                <label className="m8-field">Dispatch Quantity (Supports Partial Delivery)
                  <input type="number" min="1" value={dispatchQty} onChange={e => setDispatchQty(e.target.value)} />
                </label>
              )}
            </div>
            <div className="m8-actions" style={{ justifyContent: 'flex-end', marginTop: 14 }}>
              <button type="button" className="m8-btn" onClick={() => { setModalError(''); setDispatchTarget(null) }}>Cancel</button>
              <button type="submit" className="m8-btn primary" disabled={busy}>Confirm Dispatch</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
