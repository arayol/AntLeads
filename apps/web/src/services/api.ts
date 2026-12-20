import axios from 'axios'
import type { AppSettings, Lead, LeadInteraction, LeadStats, FunnelData, Task, User } from '../types'

const api = axios.create({
  baseURL: '/api/v1',
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url: string = error.config?.url ?? ''
    if (error.response?.status === 401 && !url.startsWith('/auth/')) {
      window.location.reload()
    }
    return Promise.reject(error)
  }
)

export const authApi = {
  me: async () => {
    const { data } = await api.get<{ user: User }>('/auth/me')
    return data.user
  },

  login: async (username: string, password: string) => {
    const { data } = await api.post<{ user: User }>('/auth/login', { username, password })
    return data.user
  },

  logout: async () => {
    await api.post('/auth/logout')
  },

  changePassword: async (currentPassword: string, newPassword: string) => {
    await api.post('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
  },
}

export const settingsApi = {
  get: async () => {
    const { data } = await api.get<AppSettings>('/settings')
    return data
  },

  update: async (updates: Partial<AppSettings>) => {
    const { data } = await api.patch<AppSettings>('/settings', updates)
    return data
  },
}

export const adminApi = {
  listUsers: async () => {
    const { data } = await api.get<{ users: User[] }>('/admin/users')
    return data.users
  },

  createUser: async (payload: { username: string; password: string; is_admin?: boolean }) => {
    const { data } = await api.post<{ user: User }>('/admin/users', payload)
    return data.user
  },

  updateUser: async (
    id: string,
    payload: { password?: string; is_active?: boolean; is_admin?: boolean }
  ) => {
    const { data } = await api.patch<{ user: User }>(`/admin/users/${id}`, payload)
    return data.user
  },

  deleteUser: async (id: string) => {
    await api.delete(`/admin/users/${id}`)
  },
}

export const leadsApi = {
  getAll: async (params?: { page?: number; page_size?: number; stage?: string; search?: string }) => {
    const { data } = await api.get('/leads/', { params })
    return data
  },

  getById: async (id: string) => {
    const { data } = await api.get<Lead>(`/leads/${id}`)
    return data
  },

  create: async (lead: Partial<Lead>) => {
    const { data } = await api.post<Lead>('/leads/', lead)
    return data
  },

  update: async (id: string, updates: Partial<Lead>) => {
    const { data } = await api.patch<Lead>(`/leads/${id}`, updates)
    return data
  },

  delete: async (id: string) => {
    await api.delete(`/leads/${id}`)
  },

  addInteraction: async (
    leadId: string,
    payload: { type: string; text: string; date?: string }
  ) => {
    const { data } = await api.post<LeadInteraction>(`/leads/${leadId}/interactions`, payload)
    return data
  },

  getStats: async () => {
    const { data } = await api.get<LeadStats>('/leads/stats/overview')
    return data
  },

  importLeads: async (leads: Partial<Lead>[]) => {
    const { data } = await api.post('/leads/import', { leads, source: 'import' })
    return data
  },
}

export const funnelApi = {
  get: async (params?: { start_date?: string; end_date?: string }) => {
    const { data } = await api.get<FunnelData>('/funnel/', { params })
    return data
  },
}

export const tasksApi = {
  getAll: async (params?: {
    page?: number
    page_size?: number
    lead_id?: string
    status?: string
    assigned_to?: string
  }) => {
    const { data } = await api.get('/tasks/', { params })
    return data
  },

  getById: async (id: string) => {
    const { data } = await api.get<Task>(`/tasks/${id}`)
    return data
  },

  create: async (task: Partial<Task>) => {
    const { data } = await api.post<Task>('/tasks/', task)
    return data
  },

  update: async (id: string, updates: Partial<Task>) => {
    const { data } = await api.patch<Task>(`/tasks/${id}`, updates)
    return data
  },

  delete: async (id: string) => {
    await api.delete(`/tasks/${id}`)
  },
}

export const automationApi = {
  getOverdueTasks: async () => {
    const { data } = await api.get<Task[]>('/automation/overdue')
    return data
  },

  getTasksNeedingReminders: async () => {
    const { data } = await api.get<Task[]>('/automation/reminders')
    return data
  },

  createStaleLeadTasks: async (daysInactive: number = 7) => {
    const { data } = await api.post<Task[]>('/automation/stale-leads', null, {
      params: { days_inactive: daysInactive },
    })
    return data
  },
}
