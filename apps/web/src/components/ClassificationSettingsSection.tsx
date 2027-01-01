import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { HelpCircle, Save } from 'lucide-react'
import { classificationApi } from '../services/api'
import type { ClassificationSettings } from '../types'

function formatDate(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value.endsWith('Z') ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('pt-BR')
}

export default function ClassificationSettingsSection() {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<ClassificationSettings | null>(null)
  const [apiKey, setApiKey] = useState('')
  const [clearKey, setClearKey] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const settingsQuery = useQuery({
    queryKey: ['classification-settings'],
    queryFn: classificationApi.getSettings,
  })

  useEffect(() => {
    if (settingsQuery.data && !form) {
      setForm({ ...settingsQuery.data })
    }
  }, [settingsQuery.data, form])

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!form) throw new Error('Configuração não carregada.')
      return classificationApi.updateSettings({
        enabled: form.enabled,
        endpoint_url: form.endpoint_url,
        model: form.model,
        api_key: apiKey.trim() || undefined,
        clear_api_key: clearKey,
        system_prompt: form.system_prompt,
        user_prompt_template: form.user_prompt_template,
        confidence_threshold: Number(form.confidence_threshold),
      })
    },
    onSuccess: (settings) => {
      queryClient.setQueryData(['classification-settings'], settings)
      setForm({ ...settings })
      setApiKey('')
      setClearKey(false)
      setError('')
      setMessage('Configuração de classificação salva.')
    },
    onError: (err) => {
      setMessage('')
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data
        ?.detail
      setError(typeof detail === 'string' ? detail : 'Não foi possível salvar a classificação.')
    },
  })

  if (settingsQuery.isLoading || !form) {
    return <p className="ln-muted">Carregando configuração de classificação...</p>
  }

  return (
    <div className="scoring-section">
      <div className="ln-card">
        <div className="scoring-card-head">
          <div>
            <h2>Classificação de respostas com LLM</h2>
            <p className="ln-hint">
              Prompt, endpoint e chave usados pelo classificador de respostas do LinkedIn. As
              alterações passam a valer nas próximas classificações.
            </p>
          </div>
          <span className="scoring-card-head-meta">
            Versão do prompt: {form.prompt_version || '—'}
          </span>
        </div>
        <p className="ln-hint">
          Última alteração por {form.updated_by || '—'} em {formatDate(form.updated_at)}
        </p>
        {error && <div className="ln-alert ln-alert-error">{error}</div>}
        {message && <div className="ln-alert ln-alert-ok">{message}</div>}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Provedor da LLM</h3>
        </div>
        <label className="scoring-apply-toggle">
          <input
            type="checkbox"
            checked={form.enabled}
            onChange={(event) => setForm({ ...form, enabled: event.target.checked })}
          />
          <span>Ativar classificação automática de respostas</span>
        </label>
        <div className="scoring-weight-grid classification-provider-grid">
          <label>
            <span className="classification-label-with-help">
              URL da LLM
              <span
                className="classification-help"
                tabIndex={0}
                role="note"
                aria-label="Informe a URL completa do endpoint compatível com /chat/completions, por exemplo https://api.deepseek.com/chat/completions."
                data-tooltip="Informe a URL completa do endpoint compatível com /chat/completions, por exemplo https://api.deepseek.com/chat/completions."
              >
                <HelpCircle size={14} aria-hidden="true" />
              </span>
            </span>
            <input
              type="text"
              value={form.endpoint_url}
              placeholder="https://api.deepseek.com/chat/completions"
              onChange={(event) => setForm({ ...form, endpoint_url: event.target.value })}
            />
          </label>
          <label>
            <span>Modelo</span>
            <input
              type="text"
              value={form.model}
              placeholder="deepseek-flash"
              onChange={(event) => setForm({ ...form, model: event.target.value })}
            />
          </label>
          <label>
            <span>API Key</span>
            <input
              type="password"
              value={apiKey}
              autoComplete="new-password"
              placeholder={
                form.api_key_configured
                  ? `Chave configurada (${form.api_key_hint || '••••'}). Deixe em branco para manter.`
                  : 'Informe a API Key da LLM'
              }
              onChange={(event) => setApiKey(event.target.value)}
            />
          </label>
          <label>
            <span>Confiança mínima (0 a 1)</span>
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={form.confidence_threshold}
              onChange={(event) =>
                setForm({ ...form, confidence_threshold: Number(event.target.value) })
              }
            />
          </label>
        </div>
        {form.api_key_configured && (
          <label className="scoring-apply-toggle">
            <input
              type="checkbox"
              checked={clearKey}
              onChange={(event) => setClearKey(event.target.checked)}
            />
            <span>Remover a API Key salva</span>
          </label>
        )}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Prompt do sistema</h3>
          <span>instruções de classificação</span>
        </div>
        <textarea
          className="classification-prompt-textarea"
          rows={16}
          value={form.system_prompt}
          onChange={(event) => setForm({ ...form, system_prompt: event.target.value })}
        />
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Template da mensagem do usuário</h3>
          <span>placeholders disponíveis no texto</span>
        </div>
        <p className="ln-hint">
          Placeholders: <code>{'{{pitch_apresentado}}'}</code>,{' '}
          <code>{'{{ultima_mensagem_inbound}}'}</code> e{' '}
          <code>{'{{contexto_recente_json}}'}</code>.
        </p>
        <textarea
          className="classification-prompt-textarea"
          rows={8}
          value={form.user_prompt_template}
          onChange={(event) => setForm({ ...form, user_prompt_template: event.target.value })}
        />
      </div>

      <div className="scoring-card">
        <div className="scoring-actions">
          <button
            type="button"
            className="ln-btn ln-btn-primary"
            onClick={() => saveMutation.mutate()}
            disabled={saveMutation.isPending}
          >
            <Save size={14} /> {saveMutation.isPending ? 'Salvando...' : 'Salvar classificação'}
          </button>
        </div>
      </div>
    </div>
  )
}
