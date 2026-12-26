import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { ChevronDown, PanelLeft, Bell, Search, LogOut, X, Menu, CircleUser, Activity, Bot, ClipboardList, FileText, PackagePlus, ShoppingCart, Truck, Warehouse, ChartColumn, Sun, Moon } from 'lucide-react'
import { warehouseApi } from '../services/warehouse'
import {
  accessibilityPath, accountNavigation, companyAnalysisPath, costPath, demandPath, labels, populationPath,
  portals, supDashboardPath, supDeliveriesPath, supIncomingPath, supOrdersPath,
  supProductsPath, supReportsCenterPath, whInventoryPath, whSlottingPath, whSuppliersPath,
} from '../routes/portals'
import { useAuth } from '../context/auth'
import { useTheme } from '../context/theme'
import { useWorkspace } from '../context/workspace'
import Brand from '../components/common/Brand'
import '../components/layout/portal.css'

function Topbar({ openMenu }) {
  const { role, href, activity, alerts, commit, setMessage } = useWorkspace()
  const admin = role === 'warehouse'
  const unread = admin ? activity.some(item => !item.seen) : activity.length > 0
  async function markRead() {
    try {
      await commit(warehouseApi.markRead(activity[0].id), 'Notifications marked as read')
    } catch {
      setMessage('Could not mark notifications as read. Please retry.')
    }
  }
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const [query, setQuery] = useState('')
  const [menu, setMenu] = useState('')
  const [failed, setFailed] = useState(false)
  const rolePages = admin ? {} : role === 'company' ? {
    coordinator: ['Coordinator & Agent Analysis', Bot, companyAnalysisPath],
    myReq: ['Requests · My Warehouses', ClipboardList, '/dashboard/company/my-warehouses?tab=requests'],
    myProp: ['Proposals · My Warehouses', FileText, '/dashboard/company/my-warehouses?tab=proposals'],
    myAssgn: ['Assigned Warehouses · My Warehouses', Warehouse, '/dashboard/company/my-warehouses?tab=assigned'],
  } : {
    supHub: ['Live Supplier Fulfillment Hub', Truck, supDashboardPath],
    supProd: ['Supplier SKU Catalog', PackagePlus, supProductsPath],
    supReq: ['Live Incoming Requests', ShoppingCart, supIncomingPath],
    supOrd: ['Live Order Dispatch', Truck, supOrdersPath],
    supDel: ['Delivery Confirmation Log', Activity, supDeliveriesPath],
    supRepHub: ['Supplier Request Reports', ChartColumn, supReportsCenterPath],
  }
  const results = Object.entries({ ...portals[role], ...rolePages, ...accountNavigation(role) }).filter(([, [label]]) =>
    (label + (label === 'Settings' ? ' profile' : '')).toLowerCase().includes(query.trim().toLowerCase()))
  async function signOut() {
    try { await logout() } catch { setFailed(true) }
  }
  return (
    <header className="portal-top" onKeyDown={e => { if (e.key === 'Escape') setMenu('') }}
      onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setMenu('') }}>
      <button className="mobile-nav" aria-label="Open navigation" onClick={openMenu}><Menu /></button>
      <div className="nav-search">
        <Search size={18} />
        <input type="search" placeholder="Search pages…" aria-label="Search pages" value={query}
          onChange={e => {setQuery(e.target.value); setMenu('search')}} onFocus={() => setMenu('search')}
          onClick={() => setMenu('search')} />
        {menu === 'search' && <div className="popover">
          {results.map(([id, [label, Icon, path]]) => <Link key={id} to={path ?? href(id)} onClick={() => setMenu('')}><Icon size={16} />{label}</Link>)}
          {!results.length && <p>No matching pages.</p>}
        </div>}
      </div>
      <button
        type="button"
        className="theme-toggle"
        aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
        aria-pressed={theme === 'dark'}
        onClick={toggleTheme}
        title={theme === 'dark' ? 'Light theme' : 'Dark theme'}
      >
        {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
      </button>
      <button aria-label="Notifications" className="bell" aria-expanded={menu === 'alerts'}
        onClick={() => setMenu(menu === 'alerts' ? '' : 'alerts')}><Bell size={20} />{alerts && unread && <i />}</button>
      <button className="user-menu" aria-label="Account menu" aria-expanded={menu === 'profile'}
        onClick={() => setMenu(menu === 'profile' ? '' : 'profile')}>
        <span>{user.full_name.split(' ').slice(0, 2).map(s => s[0]).join('').toUpperCase()}</span>
        <div><b>{user.full_name}</b><small>{labels[role]}</small></div><ChevronDown size={15} />
      </button>
      {menu === 'alerts' && <div className="popover top-pop">
        <p>{admin ? 'Notifications' : role === 'company' ? 'Request activity' : 'Recent preview activity'}</p>
        {admin && unread && <button className="text-action" onClick={markRead}>Mark all as read</button>}
        {!activity.length && <p>No notifications yet.</p>}
        {activity.slice(0, admin ? 50 : 4).map((item, i) => {
          const targetPage = admin
            ? (item.page === 'facilities' ? 'nearby' : ['dashboard', 'land', 'requests', 'nearby', 'profile'].includes(item.page) ? item.page : 'dashboard')
            : role === 'company' && ['requests', 'proposals', 'facilities'].includes(item.page)
              ? (item.page === 'proposals' ? 'my-warehouses?tab=proposals' : item.page === 'facilities' ? 'my-warehouses?tab=assigned' : 'my-warehouses?tab=requests')
              : item.page
          return <Link key={item.id || i} to={href(targetPage)}
            className={admin && !item.seen ? 'wh-unread' : ''} onClick={() => setMenu('')}>
            {item.label} · {item.detail} {item.time}
          </Link>
        })}
      </div>}
      {menu === 'profile' && <div className="popover top-pop">
        <p>{user.email}</p>
        <Link to={href('profile')} onClick={() => setMenu('')}><CircleUser size={16} />Profile and Settings</Link>
        {role === 'supplier' && <Link to={href('system')} onClick={() => setMenu('')}><Activity size={16} />System Overview</Link>}
        <button onClick={signOut}><LogOut size={16} />Sign out</button>
        {failed && <p role="alert">Sign out failed. Try again.</p>}
      </div>}
    </header>
  )
}

export default function PortalLayout() {
  const { pathname } = useLocation()
  const { role, href, compact, setCompact, message, setMessage } = useWorkspace()
  const [mobile, setMobile] = useState(false)
  function nav(entries) {
    return Object.entries(entries).map(([page, [label, Icon]]) => (
      <NavLink key={page} end to={href(page)} title={label} aria-label={label} onClick={() => setMobile(false)}
        className={
          (page === 'planning' && (pathname === populationPath || pathname === accessibilityPath || pathname === costPath || pathname === companyAnalysisPath || pathname.startsWith(demandPath))) ||
          (page === 'inventory' && pathname.startsWith(whInventoryPath)) ||
          (page === 'suppliers' && pathname === whSuppliersPath) ||
          (page === 'facilities' && pathname.startsWith(whSlottingPath)) ||
          (role === 'supplier' && pathname.startsWith('/supplier/') && (
            (page === 'dashboard' && pathname === supDashboardPath) ||
            (page === 'products' && pathname === supProductsPath) ||
            (page === 'incoming' && pathname === supIncomingPath) ||
            (page === 'orders' && pathname === supOrdersPath) ||
            (page === 'deliveries' && pathname === supDeliveriesPath)
          )) ? 'active' : undefined
        }>
        <Icon size={18} /><span>{label}</span>
      </NavLink>
    ))
  }
  return (
    <div className={'portal ' + (role === 'warehouse' ? 'wh-admin ' : '') + (compact ? 'compact ' : '') + (mobile ? 'mobile-open' : '')}
      onKeyDown={e => { if (e.key === 'Escape') setMobile(false) }}>
      {mobile && <button className="nav-scrim" aria-label="Dismiss navigation" onClick={() => setMobile(false)} />}
      <aside className="sidebar">
        <div>
          <Link to={href()} onClick={() => setMobile(false)} aria-label={labels[role] + ' home'}><Brand /></Link>
          <button aria-label="Close navigation" className="mobile-nav" onClick={() => setMobile(false)}><X /></button>
        </div>
        <p>{role === 'warehouse' ? 'Warehouse Owner' : role === 'company' ? 'Company' : labels[role] + ' portal'}</p>
        <nav>{nav(portals[role])}</nav>
        <nav>{nav(accountNavigation(role))}</nav>
        <button className="sidebar-toggle" onClick={() => setCompact(!compact)} aria-label={compact ? 'Expand sidebar' : 'Collapse sidebar'}>
          <PanelLeft size={18} /><span>Collapse sidebar</span>
        </button>
      </aside>
      <div className="portal-body">
        <Topbar key={pathname} openMenu={() => setMobile(true)} />
        <main className="portal-content">
          {message && <div className="notice" role="status">{message}<button aria-label="Dismiss update" onClick={() => setMessage('')}><X size={17} /></button></div>}
          <Outlet />
        </main>
      </div>
    </div>
  )
}
