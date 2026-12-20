import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Shield, User as UserIcon, AlertCircle, KeyRound } from 'lucide-react'
import { adminApi, authApi } from '../services/api'
import type { User } from '../types'
import Modal from '../components/Modal'
import ChangePasswordModal from '../components/ChangePasswordModal'

export default function UsersPage() {
  const queryClient = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [resetTarget, setResetTarget] = useState<User | null>(null)
  const [showChangePassword, setShowChangePassword] = useState(false)
  const [error, setError] = useState('')

  const { data: currentUser } = useQuery<User>({
    queryKey: ['auth'],
    queryFn: authApi.me,
    retry: false,
  })

  const { data: users = [], isLoading } = useQuery<User[]>({
    queryKey: ['admin-users'],
    queryFn: adminApi.listUsers,
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['admin-users'] })

  const handleError = (err: unknown) => {
    const detail =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      'Operation not allowed'
    setError(detail)
  }

  const toggleAdmin = useMutation({
    mutationFn: (user: User) => adminApi.updateUser(user.id, { is_admin: !user.is_admin }),
    onSuccess: () => {
      setError('')
      invalidate()
    },
    onError: handleError,
  })

  const toggleActive = useMutation({
    mutationFn: (user: User) => adminApi.updateUser(user.id, { is_active: !user.is_active }),
    onSuccess: () => {
      setError('')
      invalidate()
    },
    onError: handleError,
  })

  const deleteUser = useMutation({
    mutationFn: (user: User) => adminApi.deleteUser(user.id),
    onSuccess: () => {
      setError('')
      invalidate()
    },
    onError: handleError,
  })

  const handleDelete = (user: User) => {
    if (window.confirm(`Delete user "${user.username}"?`)) {
      deleteUser.mutate(user)
    }
  }

  return (
    <div className="container mx-auto px-4 py-8">
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: '24px',
          gap: '12px',
          flexWrap: 'wrap',
        }}
      >
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Users</h1>
          <p style={{ color: '#6b7280', fontSize: '14px', marginTop: '4px' }}>
            Manage who can access AntLeads
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          style={{ display: 'flex', alignItems: 'center', gap: '8px' }}
          onClick={() => setShowCreate(true)}
        >
          <Plus size={18} />
          New user
        </button>
      </div>

      {error && (
        <div
          className="form-error"
          style={{
            marginBottom: '16px',
            padding: '10px 12px',
            background: '#fef2f2',
            borderRadius: '8px',
            border: '1px solid #fecaca',
          }}
        >
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {isLoading ? (
          <div className="text-center py-12 text-gray-500" style={{ padding: '48px', textAlign: 'center' }}>
            Loading...
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid #e5e7eb', textAlign: 'left', color: '#6b7280' }}>
                  <th style={{ padding: '12px 16px', fontWeight: 600 }}>Username</th>
                  <th style={{ padding: '12px 16px', fontWeight: 600 }}>Role</th>
                  <th style={{ padding: '12px 16px', fontWeight: 600 }}>Status</th>
                  <th style={{ padding: '12px 16px', fontWeight: 600 }}>Created at</th>
                  <th style={{ padding: '12px 16px', fontWeight: 600, textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => {
                  const isSelf = user.id === currentUser?.id
                  return (
                    <tr key={user.id} style={{ borderBottom: '1px solid #f3f4f6' }}>
                      <td style={{ padding: '12px 16px', fontWeight: 500, color: '#111827' }}>
                        {user.username}
                        {isSelf && (
                          <span style={{ color: '#6b7280', fontWeight: 400 }}> (you)</span>
                        )}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            padding: '4px 8px',
                            borderRadius: '999px',
                            fontSize: '12px',
                            fontWeight: 600,
                            background: user.is_admin ? '#eff6ff' : '#f3f4f6',
                            color: user.is_admin ? '#1d4ed8' : '#374151',
                          }}
                        >
                          {user.is_admin ? <Shield size={12} /> : <UserIcon size={12} />}
                          {user.is_admin ? 'Admin' : 'User'}
                        </span>
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <span
                          style={{
                            display: 'inline-block',
                            padding: '4px 8px',
                            borderRadius: '999px',
                            fontSize: '12px',
                            fontWeight: 600,
                            background: user.is_active === false ? '#fef2f2' : '#ecfdf5',
                            color: user.is_active === false ? '#b91c1c' : '#047857',
                          }}
                        >
                          {user.is_active === false ? 'Inactive' : 'Active'}
                        </span>
                      </td>
                      <td style={{ padding: '12px 16px', color: '#6b7280' }}>
                        {user.created_at ? new Date(user.created_at + 'Z').toLocaleDateString('en-US') : '-'}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <div style={{ display: 'flex', gap: '6px', justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: '6px 10px', fontSize: '13px' }}
                            onClick={() =>
                              isSelf ? setShowChangePassword(true) : setResetTarget(user)
                            }
                          >
                            <KeyRound size={14} style={{ marginRight: '4px' }} />
                            {isSelf ? 'Password' : 'Reset password'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: '6px 10px', fontSize: '13px' }}
                            disabled={toggleAdmin.isPending}
                            onClick={() => toggleAdmin.mutate(user)}
                          >
                            {user.is_admin ? 'Remove admin' : 'Make admin'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: '6px 10px', fontSize: '13px' }}
                            disabled={toggleActive.isPending}
                            onClick={() => toggleActive.mutate(user)}
                          >
                            {user.is_active === false ? 'Activate' : 'Deactivate'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            style={{ padding: '6px 10px', fontSize: '13px', color: '#b91c1c' }}
                            disabled={deleteUser.isPending}
                            onClick={() => handleDelete(user)}
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showCreate && (
        <CreateUserModal
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false)
            setError('')
            invalidate()
          }}
        />
      )}

      {resetTarget && (
        <ResetPasswordModal
          user={resetTarget}
          onClose={() => setResetTarget(null)}
          onDone={() => {
            setResetTarget(null)
            setError('')
            invalidate()
          }}
        />
      )}

      {showChangePassword && (
        <ChangePasswordModal onClose={() => setShowChangePassword(false)} />
      )}
    </div>
  )
}

function CreateUserModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [error, setError] = useState('')

  const createMutation = useMutation({
    mutationFn: () => adminApi.createUser({ username, password, is_admin: isAdmin }),
    onSuccess: onCreated,
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Could not create user'
      setError(typeof detail === 'string' ? detail : 'Invalid data')
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (username.trim().length < 3) {
      setError('Username must be at least 3 characters')
      return
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters')
      return
    }
    createMutation.mutate()
  }

  return (
    <Modal title="New user" onClose={onClose}>
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label className="form-label" htmlFor="new-username">
            Username
          </label>
          <input
            id="new-username"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="off"
            autoFocus
          />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="new-user-password">
            Password
          </label>
          <input
            id="new-user-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
          />
          <p className="form-hint">At least 8 characters</p>
        </div>
        <label
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            fontSize: '14px',
            color: '#374151',
            marginBottom: '16px',
            cursor: 'pointer',
          }}
        >
          <input type="checkbox" checked={isAdmin} onChange={(e) => setIsAdmin(e.target.checked)} />
          Administrator
        </label>

        {error && (
          <div className="form-error" style={{ marginBottom: '12px' }}>
            <AlertCircle className="form-error-icon" size={16} />
            {error}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '20px' }}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={createMutation.isPending}>
            {createMutation.isPending ? 'Creating...' : 'Create'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

function ResetPasswordModal({
  user,
  onClose,
  onDone,
}: {
  user: User
  onClose: () => void
  onDone: () => void
}) {
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')

  const resetMutation = useMutation({
    mutationFn: () => adminApi.updateUser(user.id, { password }),
    onSuccess: onDone,
    onError: (err: unknown) => {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Could not reset password'
      setError(typeof detail === 'string' ? detail : 'Invalid data')
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (password.length < 8) {
      setError('Password must be at least 8 characters')
      return
    }
    if (password !== confirmPassword) {
      setError('Password confirmation does not match')
      return
    }
    resetMutation.mutate()
  }

  return (
    <Modal title={`Reset password for ${user.username}`} onClose={onClose}>
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label className="form-label" htmlFor="reset-password">
            New password
          </label>
          <input
            id="reset-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            autoFocus
          />
          <p className="form-hint">At least 8 characters</p>
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="confirm-reset-password">
            Confirm new password
          </label>
          <input
            id="confirm-reset-password"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            autoComplete="new-password"
          />
        </div>

        {error && (
          <div className="form-error" style={{ marginBottom: '12px' }}>
            <AlertCircle className="form-error-icon" size={16} />
            {error}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '20px' }}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={resetMutation.isPending}>
            {resetMutation.isPending ? 'Saving...' : 'Reset'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
