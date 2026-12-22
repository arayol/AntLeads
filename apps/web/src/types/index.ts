/**
 * Lead types matching backend API
 */

import type { Language, Theme } from '../i18n'

export interface AppSettings {
  logo_data_url: string | null
  theme: Theme
  language: Language
}

export enum LeadSource {
  GOOGLE_ADS = 'google_ads',
  META_ADS = 'meta_ads',
  TIKTOK_ADS = 'tiktok_ads',
  LANDING_PAGE = 'landing_page',
  WEB_FORM = 'web_form',
  EVENT = 'event',
  IMPORT = 'import',
  REFERRAL = 'referral',
  DIRECT = 'direct',
  LINKEDIN = 'linkedin',
  OTHER = 'other',
}

export enum LeadStage {
  NEW = 'new',
  CONTACTED = 'contacted',
  QUALIFIED = 'qualified',
  PROPOSAL = 'proposal',
  WON = 'won',
  LOST = 'lost',
}

export enum LeadPriority {
  LOW = 'low',
  MEDIUM = 'medium',
  HIGH = 'high',
  URGENT = 'urgent',
}

export interface User {
  id: string
  username: string
  is_admin: boolean
  must_change_password?: boolean
  is_active?: boolean
  created_at?: string
}

export interface ContactInfo {
  email?: string
  phone?: string
  company?: string
  title?: string
  website?: string
  site?: string
  linkedin?: string
  aniversario?: string
  conexao_sem_mensagem?: string
  address?: string
  city?: string
  sector?: string
  country?: string
}

export type InteractionType =
  | 'call'
  | 'email'
  | 'whatsapp'
  | 'linkedin'
  | 'linkedin_inmail'
  | 'phone'
  | 'meeting'
  | 'note'

export interface LeadInteraction {
  id?: string
  type: InteractionType
  channel?: InteractionType | string
  text: string
  date: string
  summary?: string | null
  author?: string | null
  company_id?: string | null
  contact_id?: string | null
  contact_name?: string
  created_at?: string
}

export type DecisionRole = 'decision_maker' | 'influencer' | 'user' | 'other'

export interface CompanySummary {
  id: string
  name: string
  normalized_name: string
  sector?: string | null
  city?: string | null
  site?: string | null
  stage: LeadStage
  owner?: string | null
  estimated_value?: number | null
  next_action_date?: string | null
  next_message?: string | null
  next_touch_date?: string | null
  archived_at?: string | null
  created_at?: string | null
  updated_at?: string | null
  contact_count?: number
  touch_count?: number
}

export interface CompanyDetail {
  company: CompanySummary
  contacts: Lead[]
  timeline: LeadInteraction[]
}

export interface CompanyListResponse {
  companies: CompanySummary[]
}

export interface Lead {
  id: string
  company_id?: string | null
  decision_role?: DecisionRole
  name: string
  source: LeadSource
  stage: LeadStage
  priority: LeadPriority
  score: number
  contact_info: ContactInfo
  tags: string[]
  product_interest?: string
  estimated_value?: number
  notes?: string
  owner?: string | null
  next_action_date?: string | null
  next_message?: string | null
  interactions?: LeadInteraction[]
  utm_source?: string
  utm_medium?: string
  utm_campaign?: string
  referrer_url?: string
  assigned_to?: string
  created_at: string
  updated_at: string
  contacted_at?: string
  closed_at?: string
}

export interface LeadStats {
  total_leads: number
  by_stage: Record<string, number>
  by_source: Record<string, number>
  by_priority: Record<string, number>
  average_score: number
  total_estimated_value: number
}

export interface FunnelStageData {
  stage: LeadStage
  count: number
  total_value: number
  conversion_rate?: number
  average_days?: number
}

export interface FunnelData {
  stages: FunnelStageData[]
  total_leads: number
  total_value: number
  overall_conversion_rate: number
  period_start?: string
  period_end?: string
}

export enum TaskType {
  CALL = 'call',
  EMAIL = 'email',
  MEETING = 'meeting',
  FOLLOW_UP = 'follow_up',
  DEMO = 'demo',
  PROPOSAL = 'proposal',
  REMINDER = 'reminder',
  OTHER = 'other',
}

export enum TaskStatus {
  PENDING = 'pending',
  IN_PROGRESS = 'in_progress',
  COMPLETED = 'completed',
  CANCELLED = 'cancelled',
}

export enum TaskPriority {
  LOW = 'low',
  MEDIUM = 'medium',
  HIGH = 'high',
  URGENT = 'urgent',
}

export interface Task {
  id: string
  lead_id: string
  title: string
  description?: string
  task_type: TaskType
  status: TaskStatus
  priority: TaskPriority
  assigned_to?: string
  due_date?: string
  reminder_at?: string
  completed_at?: string
  completed_by?: string
  created_at: string
  updated_at: string
}
