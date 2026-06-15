import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './contexts/AuthContext'
import LoginPage from './pages/LoginPage'
import PoolPage from './pages/PoolPage'
import MyLeadsPage from './pages/MyLeadsPage'
import DashboardPage from './pages/DashboardPage'
import RecycleBinPage from './pages/RecycleBinPage'
import AppLayout from './components/AppLayout'

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth()
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <PrivateRoute>
            <AppLayout />
          </PrivateRoute>
        }
      >
        <Route index element={<Navigate to="/pool" />} />
        <Route path="pool" element={<PoolPage />} />
        <Route path="my-leads" element={<MyLeadsPage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="recycle-bin" element={<RecycleBinPage />} />
      </Route>
    </Routes>
  )
}
