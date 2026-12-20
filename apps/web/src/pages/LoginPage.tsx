import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TrendingUp, AlertCircle } from 'lucide-react'
import { authApi } from '../services/api'
import type { User } from '../types'

export default function LoginPage() {
  const queryClient = useQueryClient()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  const loginMutation = useMutation({
    mutationFn: () => authApi.login(username, password),
    onSuccess: (user: User) => {
      setError('')
      queryClient.setQueryData(['auth'], user)
    },
    onError: () => {
      setError('Usuário ou senha inválidos')
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('Preencha usuário e senha')
      return
    }
    loginMutation.mutate()
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: '#f9fafb',
        padding: '16px',
      }}
    >
      <div
        className="card"
        style={{ width: '100%', maxWidth: '380px', padding: '32px' }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            marginBottom: '8px',
          }}
        >
          <div className="p-2 bg-blue-50 rounded-lg" style={{ padding: '8px', background: '#eff6ff', borderRadius: '8px' }}>
            <TrendingUp className="text-blue-600" size={24} color="#2563eb" />
          </div>
          <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#111827', margin: 0 }}>
            AntLeads
          </h1>
        </div>
        <p style={{ color: '#6b7280', fontSize: '14px', marginBottom: '24px' }}>
          Faça login para acessar o painel
        </p>

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="username">
              Usuário
            </label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Seu usuário"
              autoComplete="username"
              autoFocus
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="password">
              Senha
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Sua senha"
              autoComplete="current-password"
            />
          </div>

          {error && (
            <div className="form-error" style={{ marginBottom: '16px' }}>
              <AlertCircle className="form-error-icon" size={16} />
              {error}
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: '100%' }}
            disabled={loginMutation.isPending}
          >
            {loginMutation.isPending ? 'Entrando...' : 'Entrar'}
          </button>
        </form>
      </div>
    </div>
  )
}
