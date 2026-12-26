import {
  LayoutDashboard, Warehouse, MapPinned, Boxes, Building2, ClipboardList,
  CircleUser, PackagePlus, Truck, Receipt,
  ListChecks, Send, BookOpen, Activity, Settings,
  Landmark, ChartColumn, Users,
} from 'lucide-react'

const shared = {
  dashboard: ['Dashboard', LayoutDashboard],
  profile: ['Profile and Settings', CircleUser],
  system: ['System Overview', Activity],
}

export const portals = {
  warehouse: {
    dashboard: shared.dashboard,
    land: ['Land and Rental Cost', Landmark],
    requests: ['Company Requests', ClipboardList],
    nearby: ['Nearby Warehouse Services', Warehouse],
  },
  company: {
    dashboard: shared.dashboard,
    new: ['Request New Warehouse', Send],
    planning: ['AI Location Planning', MapPinned],
    'my-warehouses': ['My Warehouses', Building2],
    nearby: ['Nearby Warehouse Services', Warehouse],
    inventory: ['Inventory', Boxes],
    orders: ['Order History', Receipt],
    analytics: ['Analytics', ChartColumn],
    suppliers: ['Supplier Management', Users],
    warehouses: ['Warehouse Management', Warehouse],
  },
  supplier: {
    dashboard: shared.dashboard,
    catalog: ['Product Catalog', BookOpen],
    products: ['Product Management', PackagePlus],
    incoming: ['Incoming Requests', ClipboardList],
    orders: ['Order Management', ListChecks],
    deliveries: ['Delivery Tracking', Truck],
    transactions: ['Transaction History', Receipt],
  },
}

export const warehouseData = {
  'data-geographic': ['Geographic Data', MapPinned],
  'data-orders': ['Order History', ClipboardList],
  'data-land': ['Land and Rental Cost Data', Landmark],
  'data-warehouses': ['Warehouse Data', Warehouse],
  'data-inventory': ['Inventory Data', Boxes],
}

export const accountPages = { profile: shared.profile, system: shared.system }
export const accountNavigation = role => {
  if (role === 'warehouse') return { profile: ['Profile and Settings', Settings] }
  if (role === 'company') return { profile: shared.profile }
  return accountPages
}
export const labels = { warehouse: 'Warehouse Owner', company: 'Company', supplier: 'Supplier' }
export const populationPath = '/warehouse/location-planning/population'
export const demandPath = '/warehouse/location-planning/demand'
export const accessibilityPath = '/warehouse/location-planning/accessibility'
export const costPath = '/warehouse/location-planning/cost'
export const companyAnalysisPath = '/company/location-planning/analysis'

// Module 8 Inventory Management Routes
export const whInventoryPath = '/warehouse/inventory'
export const whProductsPath = '/warehouse/inventory/products'
export const whStockInPath = '/warehouse/inventory/stock-in'
export const whStockOutPath = '/warehouse/inventory/stock-out'
export const whTransactionsPath = '/warehouse/inventory/transactions'
export const whAlertsPath = '/warehouse/inventory/alerts'
export const whAnalyticsPath = '/warehouse/inventory/analytics'
export const whSuppliersPath = '/warehouse/suppliers'

export const supDashboardPath = '/supplier/dashboard'
export const supProductsPath = '/supplier/products'
export const supIncomingPath = '/supplier/incoming-requests'
export const supOrdersPath = '/supplier/orders'
export const supDeliveriesPath = '/supplier/deliveries'

export const coInventoryPath = '/company/inventory'
export const coWarehousesPath = '/company/assigned-warehouses'
export const coReportsPath = '/company/reports'

// Module 9 Product Slotting & Space Optimization Routes
export const whSlottingPath = '/warehouse/slotting'
export const whSlottingLayoutPath = '/warehouse/slotting/layout'
export const whSlottingRecsPath = '/warehouse/slotting/recommendations'
export const whSlottingOptPath = '/warehouse/slotting/optimization'
export const whSlottingMovementsPath = '/warehouse/slotting/movement-tasks'
export const whSlottingHistoryPath = '/warehouse/slotting/history'
export const whSlottingAnalyticsPath = '/warehouse/slotting/analytics'

// Module 10 Reports & Agent Monitor Routes
export const whReportsCenterPath = '/warehouse/reports'
export const whAgentsMonitorPath = '/warehouse/agents'
export const coReportsCenterPath = '/company/reports-hub'
export const supReportsCenterPath = '/supplier/reports'
export const portalPath = (role, page = 'dashboard') =>
  '/dashboard/' + role + (page === 'dashboard' ? '' : '/' + page)
