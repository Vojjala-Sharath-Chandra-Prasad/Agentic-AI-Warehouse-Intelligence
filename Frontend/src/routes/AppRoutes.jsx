import { lazy, Suspense, useState } from 'react'
import { Navigate, Outlet, Route, Routes, useParams } from 'react-router-dom'
import { useAuth } from '../context/auth'
import Login from '../pages/auth/Login'
import Register from '../pages/auth/Register'
import ForgotPassword from '../pages/auth/ForgotPassword'
import VerifyOTP from '../pages/auth/VerifyOTP'
import ResetPassword from '../pages/auth/ResetPassword'
import {
  accessibilityPath, companyAnalysisPath, coInventoryPath, coReportsCenterPath, coReportsPath, costPath,
  coWarehousesPath, demandPath, populationPath, portalPath, supDashboardPath,
  supDeliveriesPath, supIncomingPath, supOrdersPath, supProductsPath, supReportsCenterPath,
  whAgentsMonitorPath, whAlertsPath, whAnalyticsPath, whInventoryPath, whProductsPath,
  whReportsCenterPath, whSlottingAnalyticsPath, whSlottingHistoryPath, whSlottingLayoutPath,
  whSlottingMovementsPath, whSlottingOptPath, whSlottingPath, whSlottingRecsPath,
  whStockInPath, whStockOutPath, whSuppliersPath, whTransactionsPath,
} from './portals'

const PortalLayout = lazy(() => import('../layouts/PortalLayout'))
const WorkspaceProvider = lazy(() => import('../context/WorkspaceProvider'))
const PortalPage = lazy(() => import('../pages/PortalPage'))

const PopulationAnalysis = lazy(() => import('../pages/warehouse/PopulationAnalysis'))
const DemandForecast = lazy(() => import('../pages/warehouse/DemandForecast'))
const AccessibilityAnalysis = lazy(() => import('../pages/warehouse/AccessibilityAnalysis'))
const CostEvaluation = lazy(() => import('../pages/warehouse/CostEvaluation'))
const CoordinatorAnalysis = lazy(() => import('../pages/company/CoordinatorAnalysis'))
const InventoryHub = lazy(() => import('../pages/warehouse/InventoryHub'))
const SlottingHub = lazy(() => import('../pages/warehouse/SlottingHub'))
const ReportsCenter = lazy(() => import('../pages/ReportsCenter'))
const SupplierPortal = lazy(() => import('../pages/supplier/SupplierPortal'))

function PasswordResetFlow() {
  // Leaving these two routes or reloading discards the verified reset token.
  const [verification, setVerification] = useState(null)
  return <Outlet context={{ verification, setVerification }} />
}

function ProtectedDashboard({ requiredRole }) {
  const { user } = useAuth()
  const { role = requiredRole } = useParams()
  if (!user) return <Navigate to="/login" replace />
  if (role !== user.role) return <Navigate to={portalPath(user.role)} replace />
  return <WorkspaceProvider key={user.id + ':' + user.role} />
}

export default function AppRoutes() {
  const { user } = useAuth()
  const home = <Navigate to={user ? portalPath(user.role) : '/login'} replace />
  return (
    <Suspense fallback={<p className="p-6">Loading workspace…</p>}>
      <Routes>
        <Route path="/login" element={user ? home : <Login />} />
        <Route path="/register" element={user ? <Navigate to={`/${user.role}/dashboard`} replace /> : <Register />} />
        <Route path="/forgot-password" element={user ? home : <ForgotPassword />} />
        <Route element={user ? home : <PasswordResetFlow />}>
          <Route path="/verify-otp" element={<VerifyOTP />} />
          <Route path="/reset-password" element={<ResetPassword />} />
        </Route>
        <Route path="/dashboard/:role" element={<ProtectedDashboard />}>
          <Route element={<PortalLayout />}>
            <Route index element={<PortalPage />} />
            <Route path=":page" element={<PortalPage />} />
          </Route>
        </Route>
        <Route path={populationPath} element={<ProtectedDashboard requiredRole="warehouse" />}>
          <Route element={<PortalLayout />}>
            <Route index element={<PopulationAnalysis />} />
          </Route>
        </Route>
        <Route path={demandPath} element={<ProtectedDashboard requiredRole="warehouse" />}>
          <Route element={<PortalLayout />}>
            <Route index element={<DemandForecast />} />
            <Route path="details" element={<DemandForecast details />} />
          </Route>
        </Route>
        <Route path={accessibilityPath} element={<ProtectedDashboard requiredRole="warehouse" />}>
          <Route element={<PortalLayout />}>
            <Route index element={<AccessibilityAnalysis />} />
          </Route>
        </Route>
        <Route path={costPath} element={<ProtectedDashboard requiredRole="warehouse" />}>
          <Route element={<PortalLayout />}>
            <Route index element={<CostEvaluation />} />
          </Route>
        </Route>
        <Route path={companyAnalysisPath} element={<ProtectedDashboard requiredRole="company" />}>
          <Route element={<PortalLayout />}>
            <Route index element={<CoordinatorAnalysis />} />
          </Route>
        </Route>
        <Route element={<ProtectedDashboard requiredRole="warehouse" />}>
          <Route element={<PortalLayout />}>
            <Route path="/warehouse/dashboard" element={<PortalPage />} />
            <Route path={whInventoryPath} element={<InventoryHub tab="inventory" />} />
            <Route path={whProductsPath} element={<InventoryHub tab="products" />} />
            <Route path={whStockInPath} element={<InventoryHub tab="stock-in" />} />
            <Route path={whStockOutPath} element={<InventoryHub tab="stock-out" />} />
            <Route path={whTransactionsPath} element={<InventoryHub tab="transactions" />} />
            <Route path={whAlertsPath} element={<InventoryHub tab="alerts" />} />
            <Route path={whAnalyticsPath} element={<InventoryHub tab="analytics" />} />
            <Route path={whSuppliersPath} element={<InventoryHub tab="suppliers" />} />
            <Route path={whSlottingPath} element={<SlottingHub tab="overview" />} />
            <Route path={whSlottingLayoutPath} element={<SlottingHub tab="layout" />} />
            <Route path={whSlottingRecsPath} element={<SlottingHub tab="recommendations" />} />
            <Route path={whSlottingOptPath} element={<SlottingHub tab="optimization" />} />
            <Route path={whSlottingMovementsPath} element={<SlottingHub tab="movement-tasks" />} />
            <Route path={whSlottingHistoryPath} element={<SlottingHub tab="history" />} />
            <Route path={whSlottingAnalyticsPath} element={<SlottingHub tab="analytics" />} />
            <Route path={whReportsCenterPath} element={<ReportsCenter mode="reports" />} />
            <Route path={whAgentsMonitorPath} element={<ReportsCenter mode="agents" />} />
          </Route>
        </Route>
        <Route element={<ProtectedDashboard requiredRole="supplier" />}>
          <Route element={<PortalLayout />}>
            <Route path={supDashboardPath} element={<SupplierPortal tab="dashboard" />} />
            <Route path={supProductsPath} element={<SupplierPortal tab="products" />} />
            <Route path={supIncomingPath} element={<SupplierPortal tab="incoming" />} />
            <Route path={supOrdersPath} element={<SupplierPortal tab="orders" />} />
            <Route path={supDeliveriesPath} element={<SupplierPortal tab="deliveries" />} />
            <Route path={supReportsCenterPath} element={<ReportsCenter mode="reports" />} />
          </Route>
        </Route>
        <Route element={<ProtectedDashboard requiredRole="company" />}>
          <Route element={<PortalLayout />}>
            <Route path="/company/dashboard" element={<PortalPage />} />
            <Route path={coWarehousesPath} element={<Navigate to="/dashboard/company/my-warehouses?tab=assigned" replace />} />
            <Route path={coInventoryPath} element={<Navigate to="/dashboard/company/inventory" replace />} />
            <Route path={coReportsPath} element={<Navigate to="/dashboard/company" replace />} />
            <Route path={coReportsCenterPath} element={<Navigate to="/dashboard/company" replace />} />
          </Route>
        </Route>
        <Route path="*" element={home} />
      </Routes>
    </Suspense>
  )
}
