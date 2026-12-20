import { useState } from 'react'
import { BrowserRouter as Router, Routes, Route, Link, useLocation } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  LayoutDashboard,
  Users,
  CheckSquare,
  TrendingUp,
  Code,
  LogOut,
  Shield,
  KeyRound,
} from 'lucide-react'
import Dashboard from './pages/Dashboard'
import LeadsPage from './pages/LeadsPage'
import TasksPage from './pages/TasksPage'
import FunnelPage from './pages/FunnelPage'
import WidgetsPage from './pages/WidgetsPage'
import UsersPage from './pages/UsersPage'
import LoginPage from './pages/LoginPage'
import ChangePasswordModal from './components/ChangePasswordModal'
import { authApi } from './services/api'
import type { User } from './types'

function App() {
  return (
    <Router>
      <AppContent />
    </Router>
  )
}

function AppContent() {
  const queryClient = useQueryClient()
  const [showChangePassword, setShowChangePassword] = useState(false)

  const { data: user, isLoading } = useQuery<User>({
    queryKey: ['auth'],
    queryFn: authApi.me,
    retry: false,
  })

  const logoutMutation = useMutation({
    mutationFn: authApi.logout,
    onSuccess: () => {
      queryClient.setQueryData(['auth'], null)
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== 'auth' })
    },
  })

  if (isLoading) {
    return (
      <div
        style={{
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#6b7280',
          background: '#f9fafb',
        }}
      >
        Loading...
      </div>
    )
  }

  if (!user) {
    return <LoginPage />
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-white shadow-md border-b border-gray-200">
        <div className="container mx-auto px-4">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-blue-50 rounded-lg">
                <TrendingUp className="text-blue-600" size={24} />
              </div>
              <h1 className="text-xl font-bold text-gray-900">AntLeads</h1>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <div className="flex gap-2">
                <NavLink to="/" icon={<LayoutDashboard size={18} />}>
                  Dashboard
                </NavLink>
                <NavLink to="/leads" icon={<Users size={18} />}>
                  Leads
                </NavLink>
                <NavLink to="/tasks" icon={<CheckSquare size={18} />}>
                  Tasks
                </NavLink>
                <NavLink to="/funnel" icon={<TrendingUp size={18} />}>
                  Funnel
                </NavLink>
                <NavLink to="/widgets" icon={<Code size={18} />}>
                  Widgets
                </NavLink>
                {user.is_admin && (
                  <NavLink to="/users" icon={<Shield size={18} />}>
                    Users
                  </NavLink>
                )}
              </div>
              <span
                style={{
                  fontSize: '13px',
                  color: '#6b7280',
                  borderLeft: '1px solid #e5e7eb',
                  paddingLeft: '12px',
                  marginLeft: '4px',
                }}
              >
                {user.username}
              </span>
              <button
                type="button"
                onClick={() => setShowChangePassword(true)}
                title="Change password"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 12px',
                  fontSize: '14px',
                  fontWeight: 500,
                  color: '#374151',
                  background: 'transparent',
                  border: '1px solid #e5e7eb',
                  borderRadius: '8px',
                  cursor: 'pointer',
                }}
              >
                <KeyRound size={16} />
                Password
              </button>
              <button
                type="button"
                onClick={() => logoutMutation.mutate()}
                disabled={logoutMutation.isPending}
                title="Sign out"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 12px',
                  fontSize: '14px',
                  fontWeight: 500,
                  color: '#374151',
                  background: 'transparent',
                  border: '1px solid #e5e7eb',
                  borderRadius: '8px',
                  cursor: 'pointer',
                }}
              >
                <LogOut size={16} />
                Sign out
              </button>
            </div>
          </div>
        </div>
      </nav>

      <main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/funnel" element={<FunnelPage />} />
          <Route path="/widgets" element={<WidgetsPage />} />
          {user.is_admin && <Route path="/users" element={<UsersPage />} />}
        </Routes>
      </main>

      {showChangePassword && <ChangePasswordModal onClose={() => setShowChangePassword(false)} />}
    </div>
  )
}

function NavLink({
  to,
  icon,
  children,
}: {
  to: string
  icon: React.ReactNode
  children: React.ReactNode
}) {
  const location = useLocation();
  const isActive = location.pathname === to;

  return (
    <Link
      to={to}
      className={`touch-target flex items-center gap-3 px-4 py-3 text-sm font-medium rounded-lg transition-all duration-200 ${
        isActive
          ? 'text-blue-600 bg-blue-50 shadow-sm'
          : 'text-gray-700 hover:text-blue-600 hover:bg-blue-50 hover:shadow-sm'
      }`}
    >
      {icon}
      {children}
    </Link>
  )
}

export default App
