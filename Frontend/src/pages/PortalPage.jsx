import { lazy, Suspense } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { ArrowRight, ChevronRight, RefreshCw } from 'lucide-react'
import {
  accountNavigation, companyAnalysisPath, labels,
  portals, supDashboardPath, supDeliveriesPath, supIncomingPath, supOrdersPath,
  supProductsPath, supReportsCenterPath,
} from '../routes/portals'
import { useWorkspace } from '../context/workspace'
import Overview from '../components/dashboard/Overview'
import Operations from './Operations'
import CompanyOverview from './company/CompanyOverview'
import MyWarehouses from './company/MyWarehouses'
import NewRequest from './company/NewRequest'
import Profile from './Profile'
import Dashboard from './Dashboard'
import WarehouseDashboard from './warehouse/WarehouseDashboard'
import WarehouseRecords from './warehouse/WarehouseRecords'

const DataManagement = lazy(() => import('./warehouse/DataManagement'))
const Planning = lazy(() => import('./warehouse/Planning'))
const NearbyWarehouseServices = lazy(() => import('./NearbyWarehouseServices'))
const CompanyInventory = lazy(() => import('./company/CompanyInventory'))
const CompanyOrders = lazy(() => import('./company/CompanyOrders'))
const CompanyAnalytics = lazy(() => import('./company/CompanyAnalytics'))
const CompanySuppliers = lazy(() => import('./company/CompanySuppliers'))
const CompanyWarehouses = lazy(() => import('./company/CompanyWarehouses'))
const SupplierLiveView = lazy(() => import('./supplier/SupplierLiveView'))

const primary = {
  company: ['new', 'Request new warehouse'],
  supplier: ['incoming', 'Review requests'],
  warehouse: ['requests', 'Review requests'],
}

export default function PortalPage() {
  const { page = 'dashboard' } = useParams()
  const { role, href, organization, ready, refresh, loading, problem } = useWorkspace()
  const admin = role === 'warehouse'
  const company = role === 'company'

  if (admin && page === 'data-land') return <Navigate to="/dashboard/warehouse/land" replace />
  if (admin && ['facilities', 'data-warehouses', 'data-geographic'].includes(page)) {
    return <Navigate to="/dashboard/warehouse/nearby" replace />
  }
  if (company && page === 'requests') return <Navigate to="/dashboard/company/my-warehouses?tab=requests" replace />
  if (company && page === 'proposals') return <Navigate to="/dashboard/company/my-warehouses?tab=proposals" replace />
  if (company && ['facilities', 'assigned-warehouses'].includes(page)) {
    return <Navigate to="/dashboard/company/my-warehouses?tab=assigned" replace />
  }

  const routes = { ...portals[role], ...accountNavigation(role) }
  if (!Object.hasOwn(routes, page)) return <Navigate to={href()} replace />

  const title = page === 'dashboard' ? labels[role] + ' Dashboard' : routes[page][0]
  const [action, actionTitle] = primary[role]
  const account = ['profile', 'system'].includes(page)
  const isLandPage = admin && page === 'land'
  const isNearbyPage = (admin || company) && page === 'nearby'
  const isCompanyModule = company && ['inventory', 'orders', 'analytics', 'suppliers', 'warehouses'].includes(page)
  const isSupplierLive = role === 'supplier' && !account
  const Summary = admin ? WarehouseDashboard : company ? CompanyOverview : Overview
  const Listing = admin ? WarehouseRecords : Operations

  const screens = {
    dashboard: role === 'supplier'
      ? <Suspense fallback={<p role="status">Loading supplier dashboard…</p>}><SupplierLiveView key="dashboard" page="dashboard" /></Suspense>
      : <Summary />,
    profile: <Profile />,
    planning: <Suspense fallback={<p>Loading map…</p>}><Planning /></Suspense>,
    new: <NewRequest />,
    'my-warehouses': <MyWarehouses />,
    land: <Suspense fallback={<p role="status">Loading land and rental data…</p>}><DataManagement key="land" page="data-land" hideTabs /></Suspense>,
    nearby: <Suspense fallback={<p role="status">Loading nearby warehouse services…</p>}><NearbyWarehouseServices /></Suspense>,
    ...(company ? {
      inventory: <Suspense fallback={<p role="status">Loading inventory…</p>}><CompanyInventory /></Suspense>,
      orders: <Suspense fallback={<p role="status">Loading order history…</p>}><CompanyOrders /></Suspense>,
      analytics: <Suspense fallback={<p role="status">Loading analytics…</p>}><CompanyAnalytics /></Suspense>,
      suppliers: <Suspense fallback={<p role="status">Loading supplier management…</p>}><CompanySuppliers /></Suspense>,
      warehouses: <Suspense fallback={<p role="status">Loading warehouse management…</p>}><CompanyWarehouses /></Suspense>,
    } : {}),
    ...(role === 'supplier' ? {
      catalog: <Suspense fallback={<p role="status">Loading catalog…</p>}><SupplierLiveView key="catalog" page="catalog" /></Suspense>,
      products: <Suspense fallback={<p role="status">Loading products…</p>}><SupplierLiveView key="products" page="products" /></Suspense>,
      incoming: <Suspense fallback={<p role="status">Loading incoming requests…</p>}><SupplierLiveView key="incoming" page="incoming" /></Suspense>,
      orders: <Suspense fallback={<p role="status">Loading orders…</p>}><SupplierLiveView key="orders" page="orders" /></Suspense>,
      deliveries: <Suspense fallback={<p role="status">Loading deliveries…</p>}><SupplierLiveView key="deliveries" page="deliveries" /></Suspense>,
      transactions: <Suspense fallback={<p role="status">Loading transactions…</p>}><SupplierLiveView key="transactions" page="transactions" /></Suspense>,
    } : {}),
    system: role === 'supplier' ? <Dashboard /> : <Navigate to={href()} replace />,
  }

  return <>
    <div className="page-heading">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumbs">
          <Link to={href()}>{labels[role]} dashboard</Link>
          <ChevronRight size={14} aria-hidden="true" />
          <span aria-current="page">{page === 'dashboard' ? 'Overview' : title}</span>
        </nav>
        <h1>{title}</h1>
        {admin && !account && <p>{organization || 'Warehouse Owner'} · Operations</p>}
        {company && !account && <p>{organization} · Company workspace</p>}
        {role === 'supplier' && !account && <p>{organization || 'Supplier'} · Live MySQL workspace</p>}
      </div>
      <div className="inline-actions">
        {company && page === 'planning' &&
          <Link className="primary" to={companyAnalysisPath}>Agent Execution Dashboard<ArrowRight size={16} /></Link>}
        {company && page === 'planning' &&
          <Link className="primary" to={href('nearby')}>Nearby Warehouse Services<ArrowRight size={16} /></Link>}
        {role === 'supplier' && page === 'dashboard' &&
          <Link className="primary" to={supDashboardPath}>Live Supplier Portal<ArrowRight size={16} /></Link>}
        {role === 'supplier' && ['catalog', 'products'].includes(page) &&
          <Link className="primary" to={supProductsPath}>Manage Live Catalog<ArrowRight size={16} /></Link>}
        {role === 'supplier' && page === 'incoming' &&
          <Link className="primary" to={supIncomingPath}>Live Incoming Requests<ArrowRight size={16} /></Link>}
        {role === 'supplier' && page === 'orders' &&
          <Link className="primary" to={supOrdersPath}>Live Order Processing<ArrowRight size={16} /></Link>}
        {role === 'supplier' && page === 'deliveries' &&
          <Link className="primary" to={supDeliveriesPath}>Live Delivery Tracking<ArrowRight size={16} /></Link>}
        {role === 'supplier' && page === 'transactions' &&
          <Link className="primary" to={supReportsCenterPath}>Supplier Reports<ArrowRight size={16} /></Link>}
        {!account && !isLandPage && !isNearbyPage && !isCompanyModule && role !== 'supplier' && <button className="wh-refresh" aria-label="Refresh records"
          disabled={loading} onClick={refresh}><RefreshCw size={17} /></button>}
        {page === 'dashboard' && <Link className="primary" to={href(action)}>{actionTitle}<ArrowRight size={16} /></Link>}
      </div>
    </div>
    {!account && !isLandPage && !isNearbyPage && !isCompanyModule && !isSupplierLive && problem && <p className="auth-error" role="alert">{problem} {ready && 'Showing the last loaded records.'}</p>}
    {isLandPage || isNearbyPage || isCompanyModule || isSupplierLive ? screens[page] : !ready && !account ? !problem && <p role="status">Loading operations…</p> :
      screens[page] || <Listing key={page} page={page} title={title} />}
  </>
}
