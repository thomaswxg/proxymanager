import { Navigate, Route, Routes } from 'react-router-dom'
import { Spin } from 'antd'
import { useAuth } from '../stores/auth'
import { AppLayout } from '../layouts/AppLayout'
import { LoginPage } from '../pages/LoginPage'
import { RegisterPage } from '../pages/RegisterPage'
import { ForgotPasswordPage } from '../pages/ForgotPasswordPage'
import { DashboardPage } from '../pages/DashboardPage'
import { SourcesPage } from '../pages/SourcesPage'
import { NodesPage } from '../pages/NodesPage'
import { ConvertPage } from '../pages/ConvertPage'
import { PanelsPage } from '../pages/PanelsPage'
import { UsersPage } from '../pages/UsersPage'
import { PlansPage } from '../pages/PlansPage'
import { OrdersPage } from '../pages/OrdersPage'
import { SettingsPage } from '../pages/SettingsPage'
import { PortalHome, PortalOrders, PortalSubscription } from '../pages/PortalPages'

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div style={{ display: 'grid', placeItems: 'center', height: '100vh' }}><Spin size="large" /></div>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

function AdminOnly({ children }: { children: React.ReactNode }) {
  const { isAdmin } = useAuth()
  return isAdmin ? <>{children}</> : <Navigate to="/portal" replace />
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route element={<Protected><AppLayout /></Protected>}>
        <Route index element={<AdminOnly><DashboardPage /></AdminOnly>} />
        <Route path="sources" element={<AdminOnly><SourcesPage /></AdminOnly>} />
        <Route path="nodes" element={<AdminOnly><NodesPage /></AdminOnly>} />
        <Route path="convert" element={<AdminOnly><ConvertPage /></AdminOnly>} />
        <Route path="panels" element={<AdminOnly><PanelsPage /></AdminOnly>} />
        <Route path="users" element={<AdminOnly><UsersPage /></AdminOnly>} />
        <Route path="plans" element={<AdminOnly><PlansPage /></AdminOnly>} />
        <Route path="orders" element={<AdminOnly><OrdersPage /></AdminOnly>} />
        <Route path="settings" element={<AdminOnly><SettingsPage /></AdminOnly>} />
        <Route path="portal" element={<PortalHome />} />
        <Route path="portal/subscription" element={<PortalSubscription />} />
        <Route path="portal/orders" element={<PortalOrders />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

