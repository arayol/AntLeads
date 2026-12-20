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
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react'
import Dashboard from './pages/Dashboard'
import LeadsPage from './pages/LeadsPage'
import TasksPage from './pages/TasksPage'
import FunnelPage from './pages/FunnelPage'
import WidgetsPage from './pages/WidgetsPage'
import UsersPage from './pages/UsersPage'
import LoginPage from './pages/LoginPage'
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
  const [collapsed, setCollapsed] = useState(() => window.innerWidth < 768)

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
    <div style={{ minHeight: '100vh', display: 'flex', background: '#f9fafb' }}>
      <aside
        id="app-sidebar"
        style={{
          width: collapsed ? 72 : 240,
          flexShrink: 0,
          background: 'white',
          borderRight: '1px solid #e5e7eb',
          display: 'flex',
          flexDirection: 'column',
          position: 'sticky',
          top: 0,
          height: '100vh',
          overflowY: 'auto',
        }}
      >
        <div
          style={{
            padding: collapsed ? '12px 0' : '12px 16px',
            borderBottom: '1px solid #e5e7eb',
            display: 'flex',
            alignItems: 'center',
            justifyContent: collapsed ? 'center' : 'space-between',
            gap: '8px',
          }}
        >
          {!collapsed && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  width: '36px',
                  height: '36px',
                  background: '#eff6ff',
                  borderRadius: '0.5rem',
                  flexShrink: 0,
                }}
              >
                <TrendingUp size={22} color="#2563eb" />
              </div>
              <h1 style={{ fontSize: '20px', fontWeight: 700, color: '#111827', margin: 0 }}>
                AntLeads
              </h1>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            aria-controls="app-sidebar"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            style={{
              width: '44px',
              height: '44px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background: 'transparent',
              border: '1px solid #e5e7eb',
              borderRadius: '0.5rem',
              cursor: 'pointer',
              color: '#374151',
              flexShrink: 0,
            }}
          >
            {collapsed ? <PanelLeftOpen size={20} /> : <PanelLeftClose size={20} />}
          </button>
        </div>

        <nav
          aria-label="Main navigation"
          style={{
            flex: 1,
            padding: collapsed ? '12px 8px' : '12px',
            display: 'flex',
            flexDirection: 'column',
            gap: '4px',
          }}
        >
          <NavLink to="/" icon={<LayoutDashboard size={18} />} collapsed={collapsed}>
            Dashboard
          </NavLink>
          <NavLink to="/leads" icon={<Users size={18} />} collapsed={collapsed}>
            Leads
          </NavLink>
          <NavLink to="/tasks" icon={<CheckSquare size={18} />} collapsed={collapsed}>
            Tasks
          </NavLink>
          <NavLink to="/funnel" icon={<TrendingUp size={18} />} collapsed={collapsed}>
            Funnel
          </NavLink>
          <NavLink to="/widgets" icon={<Code size={18} />} collapsed={collapsed}>
            Widgets
          </NavLink>
          {user.is_admin && (
            <NavLink to="/users" icon={<Shield size={18} />} collapsed={collapsed}>
              Users
            </NavLink>
          )}
        </nav>

        <div
          style={{
            borderTop: '1px solid #e5e7eb',
            padding: collapsed ? '12px 8px' : '12px',
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
          }}
        >
          {!collapsed && (
            <span
              title={user.username}
              style={{
                fontSize: '13px',
                color: '#6b7280',
                padding: '0 4px',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {user.username}
            </span>
          )}
          <button
            type="button"
            onClick={() => logoutMutation.mutate()}
            disabled={logoutMutation.isPending}
            title={collapsed ? 'Sign out' : undefined}
            aria-label="Sign out"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: collapsed ? 'center' : 'flex-start',
              gap: collapsed ? 0 : '8px',
              minHeight: '44px',
              width: '100%',
              padding: collapsed ? 0 : '10px 12px',
              fontSize: '14px',
              fontWeight: 500,
              color: '#374151',
              background: 'transparent',
              border: '1px solid #e5e7eb',
              borderRadius: '0.5rem',
              cursor: 'pointer',
            }}
          >
            <LogOut size={18} />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      <main style={{ flex: 1, minWidth: 0 }}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/funnel" element={<FunnelPage />} />
          <Route path="/widgets" element={<WidgetsPage />} />
          {user.is_admin && <Route path="/users" element={<UsersPage />} />}
        </Routes>
      </main>
    </div>
  )
}

function NavLink({
  to,
  icon,
  children,
  collapsed,
}: {
  to: string
  icon: React.ReactNode
  children: React.ReactNode
  collapsed: boolean
}) {
  const location = useLocation();
  const isActive = location.pathname === to;
  const label = typeof children === 'string' ? children : undefined;

  return (
    <Link
      to={to}
      title={collapsed ? label : undefined}
      aria-label={collapsed ? label : undefined}
      aria-current={isActive ? 'page' : undefined}
      className="touch-target"
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: collapsed ? 'center' : 'flex-start',
        gap: collapsed ? 0 : '12px',
        minHeight: '44px',
        padding: collapsed ? 0 : '10px 12px',
        borderRadius: '0.5rem',
        fontSize: '14px',
        fontWeight: 500,
        textDecoration: 'none',
        whiteSpace: 'nowrap',
        color: isActive ? '#1d4ed8' : '#374151',
        background: isActive ? '#eff6ff' : 'transparent',
        boxShadow: isActive ? '0 1px 2px rgba(0, 0, 0, 0.05)' : 'none',
      }}
    >
      <span style={{ display: 'inline-flex', flexShrink: 0 }}>{icon}</span>
      {!collapsed && <span>{children}</span>}
    </Link>
  )
}

export default App
