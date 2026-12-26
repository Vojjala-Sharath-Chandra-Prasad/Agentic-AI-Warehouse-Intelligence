import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertTriangle, ArrowDownCircle, ArrowUpCircle, ArrowUpDown, Bot, Boxes,
  Building2, CheckCircle2, ClipboardCheck, Database, Edit3, Eye, PackagePlus,
  Plus, RefreshCw, Search, Trash2,
} from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { apiErrorMessage, inventoryM8Api } from '../../services/inventoryM8'
import {
  whAlertsPath, whAnalyticsPath, whInventoryPath, whProductsPath,
  whStockInPath, whStockOutPath, whSuppliersPath,
  whTransactionsPath,
} from '../../routes/portals'
import { money, number } from '../../utils/format'
import InventoryAnalyticsPanel from './InventoryAnalyticsPanel'
import {
  ConfirmActionModal, InventoryDetailDrawer, ProductModal, StockAdjustmentModal,
} from './InventoryForms'
import './warehouse.css'
import './inventory.css'

const TABS = [
  ['inventory', 'Inventory Dashboard', whInventoryPath, Boxes],
  ['products', 'Products', whProductsPath, PackagePlus],
  ['stock-in', 'Stock In', whStockInPath, ArrowDownCircle],
  ['stock-out', 'Stock Out', whStockOutPath, ArrowUpCircle],
  ['transactions', 'Transactions', whTransactionsPath, ClipboardCheck],
  ['alerts', 'Stock Alerts', whAlertsPath, AlertTriangle],
  ['analytics', 'Analytics & AI Agent', whAnalyticsPath, Bot],
  ['suppliers', 'Suppliers', whSuppliersPath, Building2],
]

function stockStatusPill(status) {
  const cls =
    status === 'Healthy' ? 'green'
      : status === 'Low stock' ? 'amber'
        : status === 'Out of stock' ? 'red'
          : status === 'Inactive' ? 'grey'
            : 'cyan'
  return <span className={`m8-pill ${cls}`}>{status}</span>
}

export default function InventoryHub({ tab = 'inventory' }) {
  const navigate = useNavigate()
  const { data: wsData, refresh: refreshWorkspace } = useWorkspace()
  const facilities = useMemo(() => wsData?.facilities || [], [wsData?.facilities])

  const [summary, setSummary] = useState(null)
  const [inventory, setInventory] = useState({ items: [], total: 0, page: 1, size: 15 })
  const [products, setProducts] = useState({ items: [], total: 0, page: 1, size: 15, categories: [] })
  const [transactions, setTransactions] = useState({ items: [], total: 0 })
  const [alerts, setAlerts] = useState([])
  const [analytics, setAnalytics] = useState(null)
  const [agentReport, setAgentReport] = useState(null)
  const [suppliers, setSuppliers] = useState([])
  const [selectedSupplierProducts, setSelectedSupplierProducts] = useState([])
  const [activeSupplier, setActiveSupplier] = useState(null)

  // Query state
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [warehouseFilter, setWarehouseFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sortBy, setSortBy] = useState('id')
  const [asc, setAsc] = useState(false)
  const [page, setPage] = useState(1)
  const [txTypeFilter, setTxTypeFilter] = useState('')

  // Feedback & busy state
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [seededSynthetic, setSeededSynthetic] = useState(false)

  // Modals / Drawer
  const [productModal, setProductModal] = useState(null) // null | { mode: 'add' } | { mode: 'edit', item }
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [adjustTarget, setAdjustTarget] = useState(null)
  const [drawerItem, setDrawerItem] = useState(null)
  const [modalError, setModalError] = useState('')

  // Inline Transaction Forms (Stock In / Stock Out)
  const [inForm, setInForm] = useState({
    inventory_id: '',
    warehouse_id: '',
    product_id: '',
    quantity: '',
    reserved_quantity: '0',
    reorder_level: '20',
    reorder_quantity: '50',
    reason: '',
  })
  const [outForm, setOutForm] = useState({
    inventory_id: '',
    quantity: '',
    reason: '',
  })

  const [reloadTick, setReloadTick] = useState(0)

  const loadAll = useCallback(() => {
    setLoading(true)
    setReloadTick(t => t + 1)
  }, [])

  useEffect(() => {
    let active = true
    const invParams = tab === 'inventory'
      ? {
          q,
          category,
          status: statusFilter,
          sort: sortBy,
          asc,
          page,
          size: 12,
          ...(warehouseFilter ? { warehouse_id: warehouseFilter } : {}),
        }
      : { page: 1, size: 100 }
    const prodParams = tab === 'products'
      ? { q, category, page, size: 20 }
      : { page: 1, size: 100 }

    Promise.all([
      inventoryM8Api.inventorySummary(tab === 'stock-in' ? { include_deliveries: true } : {}),
      inventoryM8Api.listInventory(invParams),
      inventoryM8Api.listProducts(prodParams),
      inventoryM8Api.listAlerts({ status: 'Open' }),
      inventoryM8Api.listSuppliers(),
      (tab === 'transactions' || tab === 'stock-in' || tab === 'stock-out')
        ? inventoryM8Api.listTransactions({ tx_type: txTypeFilter, page: 1, size: 40 })
        : Promise.resolve(null),
      tab === 'analytics'
        ? inventoryM8Api.inventoryAnalytics()
        : Promise.resolve(null),
    ])
      .then(([sumRes, invRes, prodRes, alertRes, supRes, txRes, anRes]) => {
        if (!active) return
        setSummary(sumRes)
        setInventory(invRes)
        setProducts(prodRes)
        setAlerts(alertRes.items || [])
        setSuppliers(supRes.items || [])
        if (txRes) setTransactions(txRes)
        if (anRes) setAnalytics(anRes)
        setError('')
      })
      .catch(err => {
        if (!active) return
        setError(apiErrorMessage(err, 'Failed to load inventory operations from server.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [q, category, statusFilter, warehouseFilter, sortBy, asc, page, tab, txTypeFilter, reloadTick])

  const defaultWarehouseId = facilities[0] ? String(facilities[0].id) : ''
  const effectiveInWarehouseId = inForm.warehouse_id || defaultWarehouseId

  const drawerProduct = useMemo(
    () => (drawerItem?.product_id ? products.items.find(p => p.id === drawerItem.product_id) : null),
    [drawerItem, products.items]
  )

  async function handleSeedSample() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const res = await inventoryM8Api.seedSample()
      setSeededSynthetic(Boolean(res.synthetic))
      setNotice(
        `Sample synthetic data loaded (${res.created_products} products, ${res.created_inventory_lines} inventory lines). Synthetic development dataset — not live business data.`
      )
      await Promise.all([loadAll(), refreshWorkspace()])
    } catch (err) {
      setError(apiErrorMessage(err, 'Sample seed failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleSaveProduct(payload) {
    setBusy(true)
    setError('')
    setModalError('')
    try {
      if (productModal?.mode === 'edit') {
        await inventoryM8Api.updateProduct(productModal.item.id, payload)
        setNotice(`Product "${payload.name}" updated.`)
      } else {
        await inventoryM8Api.createProduct(payload)
        setNotice(`Product "${payload.name}" added to catalog.`)
      }
      setProductModal(null)
      await loadAll()
    } catch (err) {
      setModalError(apiErrorMessage(err, 'Could not save product.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return
    setBusy(true)
    setError('')
    setModalError('')
    try {
      const res = await inventoryM8Api.deleteProduct(deleteTarget.id)
      setNotice(
        res.mode === 'soft_deleted'
          ? `Product "${deleteTarget.name}" marked Inactive (transaction history preserved).`
          : `Product "${deleteTarget.name}" removed.`
      )
      setDeleteTarget(null)
      await loadAll()
    } catch (err) {
      setModalError(apiErrorMessage(err, 'Delete failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleStockInSubmit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const qty = Number.parseInt(inForm.quantity, 10)
      if (!Number.isInteger(qty) || qty <= 0) {
        setError('Stock-in quantity must be a positive integer.')
        setBusy(false)
        return
      }
      const payload = {
        quantity: qty,
        idempotency_key: `ui-in-${Date.now()}`,
        reason: inForm.reason.trim() || 'Inbound warehouse receipt',
      }
      if (inForm.inventory_id) {
        payload.inventory_id = Number(inForm.inventory_id)
      } else {
        if (!effectiveInWarehouseId || !inForm.product_id) {
          setError('Select an existing inventory line or both warehouse and product.')
          setBusy(false)
          return
        }
        payload.warehouse_id = Number(effectiveInWarehouseId)
        payload.product_id = Number(inForm.product_id)
        payload.reserved_quantity = Math.max(0, Number.parseInt(inForm.reserved_quantity || '0', 10))
        payload.reorder_level = Math.max(0, Number.parseInt(inForm.reorder_level || '20', 10))
        payload.reorder_quantity = Math.max(1, Number.parseInt(inForm.reorder_quantity || '50', 10))
      }
      const res = await inventoryM8Api.stockIn(payload)
      setNotice(`Stock-in complete: ${res.inventory.name} is now ${res.inventory.quantity_on_hand} units.`)
      setInForm(f => ({ ...f, quantity: '', reason: '' }))
      await Promise.all([loadAll(), refreshWorkspace()])
    } catch (err) {
      setError(apiErrorMessage(err, 'Stock-in failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleStockOutSubmit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const qty = Number.parseInt(outForm.quantity, 10)
      if (!outForm.inventory_id) {
        setError('Select an inventory item for stock-out.')
        setBusy(false)
        return
      }
      if (!Number.isInteger(qty) || qty <= 0) {
        setError('Stock-out quantity must be a positive integer.')
        setBusy(false)
        return
      }
      const res = await inventoryM8Api.stockOut({
        inventory_id: Number(outForm.inventory_id),
        quantity: qty,
        idempotency_key: `ui-out-${Date.now()}`,
        reason: outForm.reason.trim() || 'Outbound order dispatch',
      })
      setNotice(
        `Stock-out complete: ${res.inventory.name} updated to ${res.inventory.quantity_on_hand} on hand (${res.inventory.available_quantity} available).`
      )
      setOutForm(f => ({ ...f, quantity: '', reason: '' }))
      await Promise.all([loadAll(), refreshWorkspace()])
    } catch (err) {
      setError(apiErrorMessage(err, 'Stock-out rejected.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleAdjustSave(payload) {
    setBusy(true)
    setError('')
    setModalError('')
    try {
      const res = await inventoryM8Api.adjustStock({
        ...payload,
        idempotency_key: `ui-adj-${Date.now()}`,
      })
      setNotice(`Stock adjusted: ${res.inventory.name} is now ${res.inventory.quantity_on_hand} units.`)
      setAdjustTarget(null)
      setDrawerItem(null)
      await Promise.all([loadAll(), refreshWorkspace()])
    } catch (err) {
      setModalError(apiErrorMessage(err, 'Stock adjustment failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleAnalyzeAgent() {
    setAnalyzing(true)
    setError('')
    try {
      const report = await inventoryM8Api.analyzeInventory()
      setAgentReport(report)
      const anRes = await inventoryM8Api.inventoryAnalytics()
      setAnalytics(anRes)
      setNotice('Inventory Management Agent completed stock & demand audit.')
    } catch (err) {
      setError(apiErrorMessage(err, 'Inventory Agent analysis failed.'))
    } finally {
      setAnalyzing(false)
    }
  }

  async function handleConfirmReceipt(delivery) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const res = await inventoryM8Api.receiveDelivery(delivery.request_id, {
        delivery_id: delivery.id,
        idempotency_key: 'ui-rec-' + delivery.request_id + '-' + delivery.id,
        notes: 'Confirmed intact upon warehouse inspection',
      })
      setNotice(`Receipt confirmed for ${delivery.reference} (${res.status}). Inventory updated automatically.`)
      await Promise.all([loadAll(), refreshWorkspace()])
    } catch (err) {
      setError(apiErrorMessage(err, 'Delivery receipt confirmation failed.'))
    } finally {
      setBusy(false)
    }
  }

  async function inspectSupplier(sup) {
    setActiveSupplier(sup)
    try {
      const res = await inventoryM8Api.listSupplierProducts(sup.id)
      setSelectedSupplierProducts(res.items || [])
    } catch {
      setSelectedSupplierProducts([])
    }
  }

  function toggleSort(col) {
    if (sortBy === col) setAsc(!asc)
    else { setSortBy(col); setAsc(true) }
  }

  const totalPages = Math.max(1, Math.ceil((inventory.total || 0) / (inventory.size || 12)))

  return (
    <div className="m8-shell">
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to="/dashboard/warehouse">Warehouse dashboard</Link>
            <span> / Inventory Intelligence</span>
          </nav>
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10 }}>
            <h1>Warehouse Inventory Management</h1>
            {seededSynthetic && <span className="m8-synth">Synthetic Development Sample Loaded</span>}
          </div>
          <p>Real-time MySQL inventory control, stock movement audit trail, LangGraph agent diagnostics, and supplier catalogs.</p>
        </div>
        <div className="inline-actions">
          <button type="button" className="m8-btn" onClick={loadAll} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          <button type="button" className="m8-btn cyan" onClick={handleSeedSample} disabled={busy}>
            <Database size={15} /> Load Sample Data
          </button>
          <button type="button" className="m8-btn primary" onClick={() => { setModalError(''); setProductModal({ mode: 'add' }) }}>
            <Plus size={15} /> Add Product
          </button>
        </div>
      </div>

      <nav className="m8-tabs" aria-label="Inventory sections">
        {TABS.map(([id, label, path, Icon]) => (
          <Link key={id} to={path} className={tab === id ? 'active' : ''}>
            <Icon size={15} /> {label}
          </Link>
        ))}
      </nav>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      {/* 7 KPI Cards */}
      <section className="m8-kpis" aria-label="Inventory KPI summary">
        <div className="m8-kpi">
          <div className="m8-kpi-head">Total Products</div>
          <strong>{number(summary?.total_products ?? 0)}</strong>
          <small>Tracked inventory SKUs</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Total Stock Qty</div>
          <strong>{number(summary?.total_stock_quantity ?? 0)}</strong>
          <small>Physical units on hand</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Available Stock <span className="m8-pill green">Ready</span></div>
          <strong>{number(summary?.available_stock ?? 0)}</strong>
          <small>On-hand minus reserved</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Reserved Stock <span className="m8-pill cyan">Allocated</span></div>
          <strong>{number(summary?.reserved_stock ?? 0)}</strong>
          <small>Protected from stock-out</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Low-Stock <span className="m8-pill amber">Reorder</span></div>
          <strong>{number(summary?.low_stock_products ?? 0)}</strong>
          <small>Available ≤ reorder level</small>
        </div>
        <div className="m8-kpi">
          <div className="m8-kpi-head">Out-of-Stock <span className="m8-pill red">Critical</span></div>
          <strong>{number(summary?.out_of_stock_products ?? 0)}</strong>
          <small>Zero available units</small>
        </div>
      </section>

      {/* TAB: INVENTORY DASHBOARD */}
      {tab === 'inventory' && (
        <section className="surface">
          <div className="m8-toolbar">
            <div className="m8-search">
              <Search size={15} />
              <input
                aria-label="Search inventory"
                placeholder="Search SKU or product name…"
                value={q}
                onChange={e => { setQ(e.target.value); setPage(1) }}
              />
            </div>
            <select className="m8-select" aria-label="Filter category" value={category} onChange={e => { setCategory(e.target.value); setPage(1) }}>
              <option value="">All Categories</option>
              {(products.categories || []).map(c => <option key={c} value={c}>{c}</option>)}
            </select>
            <select className="m8-select" aria-label="Filter warehouse" value={warehouseFilter} onChange={e => { setWarehouseFilter(e.target.value); setPage(1) }}>
              <option value="">All Warehouses</option>
              {facilities.map(f => <option key={f.id} value={String(f.id)}>{f.name}</option>)}
            </select>
            <select className="m8-select" aria-label="Filter stock status" value={statusFilter} onChange={e => { setStatusFilter(e.target.value); setPage(1) }}>
              <option value="">All Statuses</option>
              <option value="Healthy">Healthy</option>
              <option value="Low stock">Low stock</option>
              <option value="Out of stock">Out of stock</option>
            </select>
          </div>

          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th><button type="button" className="m8-sort-btn" onClick={() => toggleSort('name')}>Product / SKU <ArrowUpDown size={13} /></button></th>
                  <th>Warehouse</th>
                  <th>Category</th>
                  <th><button type="button" className="m8-sort-btn" onClick={() => toggleSort('quantity')}>On Hand <ArrowUpDown size={13} /></button></th>
                  <th>Reserved</th>
                  <th>Available</th>
                  <th>Reorder Lvl</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {inventory.items.map(row => (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.name}</strong>
                      <div style={{ fontSize: 11, color: 'var(--muted)' }}>{row.sku}</div>
                    </td>
                    <td>{row.warehouse_name}</td>
                    <td>{row.category}</td>
                    <td>{number(row.quantity_on_hand)}</td>
                    <td>{number(row.reserved_quantity)}</td>
                    <td><strong>{number(row.available_quantity)}</strong></td>
                    <td>{number(row.reorder_level)}</td>
                    <td>{stockStatusPill(row.status)}</td>
                    <td>
                      <div className="m8-actions">
                        <button type="button" className="m8-btn" aria-label={`Inspect ${row.name}`} onClick={() => setDrawerItem(row)}>
                          <Eye size={14} /> Details
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!inventory.items.length && !loading && (
                  <tr>
                    <td colSpan={9} style={{ textAlign: 'center', padding: 28, color: 'var(--muted)' }}>
                      No inventory lines match your filters. Click <strong>Load Sample Data</strong> or record Stock-In to begin.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="m8-pagination">
            <span>Showing {inventory.items.length} of {inventory.total} items · Page {page} / {totalPages}</span>
            <div className="m8-actions">
              <button type="button" className="m8-btn" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Previous</button>
              <button type="button" className="m8-btn" disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}>Next</button>
            </div>
          </div>
        </section>
      )}

      {/* TAB: PRODUCTS */}
      {tab === 'products' && (
        <section className="surface">
          <div className="m8-toolbar">
            <div className="m8-search">
              <Search size={15} />
              <input placeholder="Search product catalog by SKU or name…" value={q} onChange={e => setQ(e.target.value)} />
            </div>
            <button type="button" className="m8-btn primary" onClick={() => { setModalError(''); setProductModal({ mode: 'add' }) }}>
              <Plus size={15} /> New Product
            </button>
          </div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Product</th>
                  <th>Category</th>
                  <th>Dimensions (cm)</th>
                  <th>Unit Price</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {products.items.map(p => (
                  <tr key={p.id}>
                    <td><strong>{p.sku}</strong></td>
                    <td>{p.name}</td>
                    <td>{p.category}</td>
                    <td>{p.length_cm} × {p.width_cm} × {p.height_cm} ({p.weight_kg} kg)</td>
                    <td>{money(Math.round(p.unit_price_inr || 0))} / {p.unit}</td>
                    <td>{stockStatusPill(p.status === 'Active' ? 'Healthy' : 'Inactive')}</td>
                    <td>
                      <div className="m8-actions">
                        <button type="button" className="m8-btn" onClick={() => { setModalError(''); setProductModal({ mode: 'edit', item: p }) }}>
                          <Edit3 size={14} /> Edit
                        </button>
                        <button type="button" className="m8-btn danger" onClick={() => { setModalError(''); setDeleteTarget(p) }}>
                          <Trash2 size={14} /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!products.items.length && (
                  <tr><td colSpan={7} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No products in catalog yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === 'stock-in' && summary?.inbound_deliveries?.length > 0 && (
        <section className="surface">
          <div className="surface-head"><h2>Inbound deliveries</h2></div>
          {summary.inbound_deliveries.map(delivery => (
            <div className="m8-toolbar" key={delivery.id}>
              <div>
                <strong>{delivery.reference} · {delivery.supplier_name}</strong>
                <p>{delivery.warehouse_name} · {delivery.items.join(', ')}</p>
              </div>
              <button type="button" className="m8-btn primary" disabled={busy} onClick={() => handleConfirmReceipt(delivery)}>
                <CheckCircle2 size={14} /> Confirm Receipt
              </button>
            </div>
          ))}
        </section>
      )}

      {/* TAB: STOCK IN */}
      {tab === 'stock-in' && (
        <section className="surface" style={{ padding: 20 }}>
          <h2 style={{ fontSize: 16, fontWeight: 800, marginBottom: 12 }}>Record Stock-In (Inbound Goods)</h2>
          <form onSubmit={handleStockInSubmit} className="m8-form-grid">
            <label className="m8-field full">Existing Inventory Line (or leave blank to create for a Product & Facility)
              <select
                value={inForm.inventory_id}
                onChange={e => setInForm({ ...inForm, inventory_id: e.target.value })}
              >
                <option value="">-- Create / Match by Warehouse + Product --</option>
                {inventory.items.map(i => (
                  <option key={i.id} value={String(i.id)}>{i.name} ({i.sku}) · On hand: {i.quantity_on_hand} · {i.warehouse_name}</option>
                ))}
              </select>
            </label>
            {!inForm.inventory_id && (
              <>
                <label className="m8-field">Warehouse Facility
                  <select value={effectiveInWarehouseId} onChange={e => setInForm({ ...inForm, warehouse_id: e.target.value })} required>
                    <option value="">Select facility…</option>
                    {facilities.map(f => <option key={f.id} value={String(f.id)}>{f.name} ({f.city})</option>)}
                  </select>
                </label>
                <label className="m8-field">Catalog Product
                  <select value={inForm.product_id} onChange={e => setInForm({ ...inForm, product_id: e.target.value })} required>
                    <option value="">Select product…</option>
                    {products.items.filter(p => p.status === 'Active').map(p => (
                      <option key={p.id} value={String(p.id)}>{p.name} ({p.sku})</option>
                    ))}
                  </select>
                </label>
                <label className="m8-field">Reorder Threshold
                  <input type="number" min="0" value={inForm.reorder_level} onChange={e => setInForm({ ...inForm, reorder_level: e.target.value })} />
                </label>
                <label className="m8-field">Initial Reserved Qty
                  <input type="number" min="0" value={inForm.reserved_quantity} onChange={e => setInForm({ ...inForm, reserved_quantity: e.target.value })} />
                </label>
              </>
            )}
            <label className="m8-field">Received Quantity
              <input type="number" min="1" required value={inForm.quantity} onChange={e => setInForm({ ...inForm, quantity: e.target.value })} placeholder="50" />
            </label>
            <label className="m8-field">Reason / Reference Note
              <input value={inForm.reason} onChange={e => setInForm({ ...inForm, reason: e.target.value })} placeholder="Opening stock or inbound dock receipt" />
            </label>
            <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
              <button type="submit" className="m8-btn primary" disabled={busy}>
                <ArrowDownCircle size={15} /> {busy ? 'Recording…' : 'Confirm Stock-In'}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* TAB: STOCK OUT */}
      {tab === 'stock-out' && (
        <section className="surface" style={{ padding: 20 }}>
          <h2 style={{ fontSize: 16, fontWeight: 800, marginBottom: 12 }}>Record Stock-Out (Reserved Stock Protected)</h2>
          <form onSubmit={handleStockOutSubmit} className="m8-form-grid">
            <label className="m8-field full">Inventory Item
              <select required value={outForm.inventory_id} onChange={e => setOutForm({ ...outForm, inventory_id: e.target.value })}>
                <option value="">Select inventory item…</option>
                {inventory.items.map(i => (
                  <option key={i.id} value={String(i.id)}>
                    {i.name} ({i.sku}) · Available: {i.available_quantity} (On hand: {i.quantity_on_hand}, Reserved: {i.reserved_quantity})
                  </option>
                ))}
              </select>
            </label>
            <label className="m8-field">Outgoing Quantity
              <input type="number" min="1" required value={outForm.quantity} onChange={e => setOutForm({ ...outForm, quantity: e.target.value })} placeholder="30" />
            </label>
            <label className="m8-field">Dispatch Reason
              <input value={outForm.reason} onChange={e => setOutForm({ ...outForm, reason: e.target.value })} placeholder="Customer dispatch / order fulfillment" />
            </label>
            <div className="m8-actions" style={{ gridColumn: '1 / -1' }}>
              <button type="submit" className="m8-btn primary" disabled={busy}>
                <ArrowUpCircle size={15} /> {busy ? 'Validating…' : 'Confirm Stock-Out'}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* TAB: TRANSACTIONS */}
      {tab === 'transactions' && (
        <section className="surface">
          <div className="m8-toolbar">
            <h2 style={{ fontSize: 15, fontWeight: 800, marginRight: 'auto' }}>Immutable Stock Movement Audit Trail</h2>
            <select className="m8-select" aria-label="Filter transaction type" value={txTypeFilter} onChange={e => setTxTypeFilter(e.target.value)}>
              <option value="">All Types</option>
              <option value="STOCK_IN">STOCK_IN</option>
              <option value="STOCK_OUT">STOCK_OUT</option>
              <option value="ADJUSTMENT">ADJUSTMENT</option>
              <option value="RECEIPT">RECEIPT</option>
            </select>
          </div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Type</th>
                  <th>Product</th>
                  <th>Warehouse</th>
                  <th>Delta Qty</th>
                  <th>Prev → Updated</th>
                  <th>Reason</th>
                  <th>Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {transactions.items.map(tx => (
                  <tr key={tx.id}>
                    <td>#{tx.id}</td>
                    <td><span className={`m8-pill ${tx.transaction_type === 'STOCK_OUT' ? 'amber' : 'cyan'}`}>{tx.transaction_type}</span></td>
                    <td><strong>{tx.product_name}</strong></td>
                    <td>{tx.warehouse_name}</td>
                    <td>{number(tx.quantity)}</td>
                    <td>{tx.previous_stock} → <strong>{tx.updated_stock}</strong></td>
                    <td>{tx.reason || '—'}</td>
                    <td>{tx.timestamp}</td>
                  </tr>
                ))}
                {!transactions.items.length && (
                  <tr><td colSpan={8} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No stock movements logged yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB: ALERTS */}
      {tab === 'alerts' && (
        <section className="surface">
          <div className="surface-head">
            <h2>Active Stock Alerts ({alerts.length})</h2>
          </div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Alert Type</th>
                  <th>Product / Facility</th>
                  <th>Available / Reorder</th>
                  <th>Suggested Qty</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map(a => (
                  <tr key={a.id}>
                    <td><span className={`m8-pill ${a.severity === 'critical' ? 'red' : 'amber'}`}>{a.severity}</span></td>
                    <td>{a.alert_type}</td>
                    <td><strong>{a.item_name}</strong><div style={{ fontSize: 11, color: 'var(--muted)' }}>{a.warehouse_name}</div></td>
                    <td>{a.available_quantity} / {a.reorder_level}</td>
                    <td><strong>{number(a.recommended_quantity)}</strong> units</td>
                  </tr>
                ))}
                {!alerts.length && (
                  <tr><td colSpan={5} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>No open stock alerts — all items are above reorder thresholds.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB: ANALYTICS & AI AGENT */}
      {tab === 'analytics' && (
        <InventoryAnalyticsPanel
          analytics={analytics}
          agentReport={agentReport}
          analyzing={analyzing}
          onAnalyze={handleAnalyzeAgent}
        />
      )}

      {/* TAB: SUPPLIERS */}
      {tab === 'suppliers' && (
        <div className="m8-grid-2">
          <section className="surface">
            <div className="surface-head">
              <h2>Registered Suppliers ({suppliers.length})</h2>
            </div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead>
                  <tr><th>Supplier</th><th>City</th><th>Categories</th><th>Catalog</th></tr>
                </thead>
                <tbody>
                  {suppliers.map(s => (
                    <tr key={s.id}>
                      <td><strong>{s.name}</strong><div style={{ fontSize: 11, color: 'var(--muted)' }}>{s.contact_email}</div></td>
                      <td>{s.city}</td>
                      <td>{s.category}</td>
                      <td>
                        <button type="button" className="m8-btn" onClick={() => inspectSupplier(s)}>View Catalog</button>
                      </td>
                    </tr>
                  ))}
                  {!suppliers.length && (
                    <tr><td colSpan={4} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>No suppliers registered yet.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="surface">
            <div className="surface-head">
              <h2>{activeSupplier ? `Catalog · ${activeSupplier.name}` : 'Select a Supplier to Inspect Pricing'}</h2>
            </div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead>
                  <tr><th>Product</th><th>SKU</th><th>Price (INR)</th><th>Avail / Lead</th></tr>
                </thead>
                <tbody>
                  {selectedSupplierProducts.map(item => (
                    <tr key={item.id}>
                      <td><strong>{item.product_name}</strong></td>
                      <td>{item.sku}</td>
                      <td>{money(Math.round(item.unit_price_inr || 0))}</td>
                      <td>{item.available_quantity} · {item.lead_time_days}d</td>
                    </tr>
                  ))}
                  {!selectedSupplierProducts.length && (
                    <tr><td colSpan={4} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>Click &ldquo;View Catalog&rdquo; on any supplier to inspect INR pricing and lead times.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {productModal && (
        <ProductModal
          initial={productModal.item}
          onClose={() => { setModalError(''); setProductModal(null) }}
          onSave={handleSaveProduct}
          busy={busy}
          serverError={modalError}
        />
      )}

      {adjustTarget && (
        <StockAdjustmentModal
          item={adjustTarget}
          onClose={() => { setModalError(''); setAdjustTarget(null) }}
          onSave={handleAdjustSave}
          busy={busy}
          serverError={modalError}
        />
      )}

      {deleteTarget && (
        <ConfirmActionModal
          title="Remove Product"
          description={`Remove "${deleteTarget.name}" (${deleteTarget.sku})? Products with existing stock transactions will be soft-deleted (marked Inactive) to preserve your audit trail.`}
          confirmLabel="Confirm Delete"
          danger
          busy={busy}
          serverError={modalError}
          onClose={() => { setModalError(''); setDeleteTarget(null) }}
          onConfirm={handleConfirmDelete}
        />
      )}

      <InventoryDetailDrawer
        item={drawerItem}
        product={drawerProduct}
        onClose={() => setDrawerItem(null)}
        onStockIn={item => {
          setDrawerItem(null)
          setInForm(f => ({ ...f, inventory_id: String(item.id) }))
          navigate(whStockInPath)
        }}
        onStockOut={item => {
          setDrawerItem(null)
          setOutForm(f => ({ ...f, inventory_id: String(item.id) }))
          navigate(whStockOutPath)
        }}
        onAdjust={item => { setDrawerItem(null); setModalError(''); setAdjustTarget(item) }}
      />
    </div>
  )
}
