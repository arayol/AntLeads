import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, ChevronRight, RotateCcw, Save, Sparkles } from 'lucide-react'
import { scoringApi } from '../services/api'
import type { IcpSegment, ScoringConfig, ScoringPreview } from '../types'

const ROLE_LABELS: Record<string, string> = {
  decision_maker: 'Decisor, C-level, dono ou fundador',
  director: 'Diretor, head ou VP',
  manager: 'Gerente, coordenador ou supervisor',
  specialist: 'Especialista, analista ou consultor',
  unknown: 'Cargo desconhecido ou outros',
}

const MARKET_LABELS: Record<string, string> = {
  high: 'Alta aderência',
  medium: 'Média aderência',
  low: 'Baixa aderência',
  unknown: 'Setor desconhecido',
}

const RESPONSE_LABELS: Record<string, string> = {
  meeting_scheduled: 'Agendamento de Reunião',
  positive_strong: 'Positiva forte (proposal, price, interest)',
  positive_deferred: 'Positiva futura ou indicação (later, referral)',
  neutral: 'Neutra',
  unclear: 'Incerta',
  social_auto: 'Aceite social ou auto-resposta',
  negative: 'Negativa',
}

const VALUE_LABELS: Record<string, string> = {
  above_100k: 'Acima de 100 mil',
  '50k_100k': '50 a 100 mil',
  '20k_50k': '20 a 50 mil',
  '5k_20k': '5 a 20 mil',
  below_5k: 'Abaixo de 5 mil',
  unknown: 'Sem valor informado',
}

const STAGE_LABELS: Record<string, string> = {
  new: 'New (sem nota)',
  contacted: 'Contacted',
  qualified: 'Qualified',
  proposal: 'Proposal',
  won: 'Won',
  lost: 'Lost',
}

const LEVEL_LABELS: Record<string, string> = {
  high: 'Alto',
  medium: 'Médio',
  low: 'Baixo',
}

function cloneConfig(config: ScoringConfig): ScoringConfig {
  return JSON.parse(JSON.stringify(config)) as ScoringConfig
}

function maxTotal(config: ScoringConfig): number {
  return (['role', 'market', 'response', 'value', 'stage'] as const).reduce(
    (total, section) => total + Math.max(...Object.values(config.components[section].weights)),
    0
  )
}

function formatDate(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value.endsWith('Z') ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('pt-BR')
}

function DistributionTable({ title, distribution }: { title: string; distribution: ScoringPreview['current'] }) {
  const bands = ['frio', 'morno', 'quente', 'prioridade', 'sem_nota']
  return (
    <div className="scoring-dist-card">
      <h4>{title}</h4>
      <div className="scoring-dist-grid">
        {bands.map((band) => (
          <div key={band}>
            <strong>{distribution.overall?.[band] ?? 0}</strong>
            <span>{band === 'sem_nota' ? 'sem nota' : band}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function ScoringSettingsSection() {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<ScoringConfig | null>(null)
  const [changeSummary, setChangeSummary] = useState('')
  const [applyOnSave, setApplyOnSave] = useState(false)
  const [preview, setPreview] = useState<ScoringPreview | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [unknownChoice, setUnknownChoice] = useState<Record<string, string>>({})
  const [segmentsOpen, setSegmentsOpen] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [weightsOpen, setWeightsOpen] = useState(false)

  const configQuery = useQuery({
    queryKey: ['scoring-config'],
    queryFn: scoringApi.getConfig,
  })
  const historyQuery = useQuery({
    queryKey: ['scoring-history'],
    queryFn: scoringApi.history,
  })
  const unknownQuery = useQuery({
    queryKey: ['scoring-unknown-sectors'],
    queryFn: scoringApi.unknownSectors,
  })

  useEffect(() => {
    if (configQuery.data && !form) {
      setForm(cloneConfig(configQuery.data.config))
    }
  }, [configQuery.data, form])

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['scoring-config'] })
    queryClient.invalidateQueries({ queryKey: ['scoring-history'] })
    queryClient.invalidateQueries({ queryKey: ['scoring-unknown-sectors'] })
    queryClient.invalidateQueries({ queryKey: ['leads'] })
  }

  const isDirty = useMemo(() => {
    if (!form || !configQuery.data) return false
    return JSON.stringify(form) !== JSON.stringify(configQuery.data.config)
  }, [form, configQuery.data])

  const previewMutation = useMutation({
    mutationFn: async () => {
      if (!form) throw new Error('Configuração não carregada.')
      const total = maxTotal(form)
      if (total !== 100) {
        throw new Error(`A soma das notas máximas dos componentes deve ser 100. Atual: ${total}.`)
      }
      return scoringApi.preview(form)
    },
    onSuccess: (data) => {
      setPreview(data)
      setError('')
      setMessage('Pré-visualização gerada. Confira o impacto e clique em Salvar configuração para persistir.')
    },
    onError: (err) => {
      setPreview(null)
      setError(String((err as Error).message || 'Falha na pré-visualização.'))
    },
  })

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!form) throw new Error('Configuração não carregada.')
      return scoringApi.updateConfig({
        config: form,
        change_summary: changeSummary.trim() || 'Alteração de configuração de pontuação',
        apply: applyOnSave,
      })
    },
    onSuccess: (result) => {
      queryClient.setQueryData(['scoring-config'], result.config)
      setForm(cloneConfig(result.config.config))
      setPreview(null)
      setChangeSummary('')
      setError('')
      setMessage(
        result.applied
          ? `Configuração salva na versão ${result.config.version}. ` +
              `${result.applied.leads_updated ?? 0} lead(s) recalculado(s).`
          : `Configuração salva na versão ${result.config.version}. Nenhum lead foi recalculado; ` +
              'use o dry-run para revisar o impacto antes de aplicar.'
      )
      invalidate()
    },
    onError: (err) => {
      setError(String((err as Error).message || 'Falha ao salvar configuração.'))
    },
  })

  const restoreMutation = useMutation({
    mutationFn: (version: number) => scoringApi.restore(version),
    onSuccess: (result) => {
      queryClient.setQueryData(['scoring-config'], result.config)
      setForm(cloneConfig(result.config.config))
      setPreview(null)
      setError('')
      setMessage(
        `Configuração restaurada como versão ${result.config.version}. Nenhum lead foi recalculado até a aplicação.`
      )
      invalidate()
    },
    onError: (err) => setError(String((err as Error).message || 'Falha ao restaurar versão.')),
  })

  const classifyMutation = useMutation({
    mutationFn: async (payload: { sector: string; segment_name?: string }) => {
      if (!form) throw new Error('Configuração não carregada.')
      if (isDirty) {
        await scoringApi.updateConfig({
          config: form,
          change_summary: 'Alterações salvas antes de classificar setor',
          apply: false,
        })
      }
      return scoringApi.classifyUnknown(payload)
    },
    onSuccess: async () => {
      setError('')
      setMessage('Setor classificado e nova versão criada. Nenhum lead foi recalculado.')
      const updated = await scoringApi.getConfig()
      queryClient.setQueryData(['scoring-config'], updated)
      setForm(cloneConfig(updated.config))
      setPreview(null)
      invalidate()
      unknownQuery.refetch()
    },
    onError: (err) => setError(String((err as Error).message || 'Falha ao classificar setor.')),
  })

  const total = useMemo(() => (form ? maxTotal(form) : 100), [form])
  const segments = form?.icp.segments ?? []

  if (configQuery.isLoading || !form) {
    return <p className="ln-muted">Carregando configuração de pontuação...</p>
  }

  const updateWeight = (
    section: 'role' | 'market' | 'response' | 'value' | 'stage',
    key: string,
    value: number
  ) => {
    setForm((current) => {
      if (!current) return current
      const next = cloneConfig(current)
      next.components[section].weights[key] = Math.max(0, Number(value) || 0)
      return next
    })
    setPreview(null)
  }

  const updateSegment = (index: number, patch: Partial<IcpSegment>) => {
    setForm((current) => {
      if (!current) return current
      const next = cloneConfig(current)
      next.icp.segments[index] = { ...next.icp.segments[index], ...patch }
      return next
    })
    setPreview(null)
  }

  const addSegment = () => {
    setForm((current) => {
      if (!current) return current
      const next = cloneConfig(current)
      next.icp.segments.push({
        name: '',
        synonyms: [],
        level: 'medium',
        custom_score: null,
        active: true,
      })
      return next
    })
    setPreview(null)
  }

  const removeSegment = (index: number) => {
    setForm((current) => {
      if (!current) return current
      const next = cloneConfig(current)
      next.icp.segments.splice(index, 1)
      return next
    })
    setPreview(null)
  }

  const weightSection = (
    title: string,
    section: 'role' | 'market' | 'response' | 'value' | 'stage',
    labels: Record<string, string>
  ) => (
    <div className="scoring-subsection">
      <div className="scoring-subsection-head">
        <h3>{title}</h3>
        <span>
          máximo {Math.max(...Object.values(form.components[section].weights))} pontos
        </span>
      </div>
      <div className="scoring-weight-grid">
        {Object.entries(form.components[section].weights).map(([key, value]) => (
          <label key={key}>
            <span>{labels[key] || key}</span>
            <input
              type="number"
              min={0}
              value={value}
              onChange={(event) => updateWeight(section, key, Number(event.target.value))}
            />
          </label>
        ))}
      </div>
    </div>
  )

  return (
    <div className="scoring-section">
      <div className="ln-card">
        <div className="scoring-card-head">
          <div>
            <h2>Pontuação e segmentos ICP</h2>
            <p className="ln-hint">
              Versão atual {configQuery.data?.version} · alterada por{' '}
              {configQuery.data?.created_by || '—'} em{' '}
              {formatDate(configQuery.data?.created_at)}
            </p>
          </div>
          <div className="scoring-head-actions">
            {isDirty && <span className="scoring-unsaved">Alterações não salvas</span>}
            <span className={`scoring-total${total === 100 ? ' ok' : ' bad'}`}>
              Soma máxima: {total}/100
            </span>
            {isDirty && (
              <button
                type="button"
                className="ln-btn ln-btn-primary"
                onClick={() => saveMutation.mutate()}
                disabled={saveMutation.isPending || total !== 100}
              >
                <Save size={14} /> Salvar alterações
              </button>
            )}
          </div>
        </div>
        {isDirty && (
          <div className="ln-alert scoring-unsaved-alert">
            As alterações de aderência, nota própria e sinônimos só são salvas ao clicar em
            Salvar configuração. Recarregar a página antes disso descarta o que não foi salvo.
          </div>
        )}
        {error && <div className="ln-alert ln-alert-error">{error}</div>}
        {message && <div className="ln-alert ln-alert-ok">{message}</div>}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Segmentos de mercado</h3>
          <div className="scoring-head-actions">
            {segmentsOpen && (
              <button type="button" className="ln-btn ln-btn-primary" onClick={addSegment}>
                Adicionar segmento
              </button>
            )}
            <button
              type="button"
              className="ln-btn scoring-collapse-btn"
              aria-expanded={segmentsOpen}
              onClick={() => setSegmentsOpen((value) => !value)}
            >
              {segmentsOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              {segmentsOpen ? 'Recolher' : 'Expandir'}
            </button>
          </div>
        </div>
        {!segmentsOpen && (
          <p className="ln-hint scoring-collapsed-hint">
            {segments.length} segmento(s) configurado(s). Expanda para editar.
          </p>
        )}
        {segmentsOpen && (
          <>
            <p className="ln-hint">
              Cadastre os segmentos principais, sinônimos e a aderência. A nota do nível é usada
              por padrão; uma nota própria por segmento é opcional.
            </p>
            <div className="ln-table-wrap">
          <table className="ln-table scoring-segment-table">
            <thead>
              <tr>
                <th>Segmento</th>
                <th>Sinônimos (separados por vírgula)</th>
                <th>Aderência</th>
                <th>Nota própria</th>
                <th>Ativo</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {segments.map((segment, index) => (
                <tr key={index}>
                  <td>
                    <input
                      type="text"
                      value={segment.name}
                      placeholder="Ex.: Bebidas"
                      onChange={(event) => updateSegment(index, { name: event.target.value })}
                    />
                  </td>
                  <td>
                    <input
                      type="text"
                      value={(segment.synonyms || []).join(', ')}
                      placeholder="Água mineral, Bebidas e alimentos"
                      onChange={(event) =>
                        updateSegment(index, {
                          synonyms: event.target.value
                            .split(',')
                            .map((item) => item.trim())
                            .filter(Boolean),
                        })
                      }
                    />
                  </td>
                  <td>
                    <select
                      value={segment.level}
                      onChange={(event) =>
                        updateSegment(index, {
                          level: event.target.value as IcpSegment['level'],
                        })
                      }
                    >
                      {Object.entries(LEVEL_LABELS).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <input
                      type="number"
                      min={0}
                      max={23}
                      value={segment.custom_score ?? ''}
                      placeholder={`Nível ${form.components.market.weights[segment.level]}`}
                      onChange={(event) =>
                        updateSegment(index, {
                          custom_score:
                            event.target.value === '' ? null : Number(event.target.value),
                        })
                      }
                    />
                  </td>
                  <td>
                    <input
                      type="checkbox"
                      checked={segment.active}
                      onChange={(event) =>
                        updateSegment(index, { active: event.target.checked })
                      }
                    />
                  </td>
                  <td>
                    <button
                      type="button"
                      className="ln-btn"
                      onClick={() => removeSegment(index)}
                    >
                      Remover
                    </button>
                  </td>
                </tr>
              ))}
              {!segments.length && (
                <tr>
                  <td colSpan={6} className="ln-muted">
                    Nenhum segmento cadastrado. Todos os setores ficam como desconhecidos até
                    serem classificados.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
            </div>
          </>
        )}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Pesos e regras de pontuação</h3>
          <button
            type="button"
            className="ln-btn scoring-collapse-btn"
            aria-expanded={weightsOpen}
            onClick={() => setWeightsOpen((value) => !value)}
          >
            {weightsOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            {weightsOpen ? 'Recolher' : 'Expandir'}
          </button>
        </div>
        {!weightsOpen && (
          <p className="ln-hint scoring-collapsed-hint">
            Pesos de cargo, mercado, resposta, valor, etapa e decaimento. Expanda para editar.
          </p>
        )}
        {weightsOpen && (
          <>
            {weightSection('Cargo e poder de decisão', 'role', ROLE_LABELS)}
            {weightSection('Mercado e aderência ao ICP', 'market', MARKET_LABELS)}
            <div className="scoring-subsection">
              <div className="scoring-subsection-head">
                <h3>Decaimento da resposta</h3>
                <span>aplicação por tempo sem interação</span>
              </div>
              <div className="scoring-weight-grid">
                <label>
                  <span>Metade após (dias)</span>
                  <input
                    type="number"
                    min={0}
                    value={form.components.response.decay.half_after_days}
                    onChange={(event) => {
                      setForm((current) => {
                        if (!current) return current
                        const next = cloneConfig(current)
                        next.components.response.decay.half_after_days = Number(event.target.value)
                        return next
                      })
                      setPreview(null)
                    }}
                  />
                </label>
                <label>
                  <span>Zero após (dias)</span>
                  <input
                    type="number"
                    min={1}
                    value={form.components.response.decay.zero_after_days}
                    onChange={(event) => {
                      setForm((current) => {
                        if (!current) return current
                        const next = cloneConfig(current)
                        next.components.response.decay.zero_after_days = Number(event.target.value)
                        return next
                      })
                      setPreview(null)
                    }}
                  />
                </label>
                <label>
                  <span>Fator na metade</span>
                  <input
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={form.components.response.decay.half_factor}
                    onChange={(event) => {
                      setForm((current) => {
                        if (!current) return current
                        const next = cloneConfig(current)
                        next.components.response.decay.half_factor = Number(event.target.value)
                        return next
                      })
                      setPreview(null)
                    }}
                  />
                </label>
              </div>
            </div>
            {weightSection('Tipo de resposta (LLM)', 'response', RESPONSE_LABELS)}
            {weightSection('Valor estimado ou proposta', 'value', VALUE_LABELS)}
            {weightSection('Etapa do funil', 'stage', STAGE_LABELS)}
          </>
        )}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Pré-visualização e salvamento</h3>
          <span>valide o impacto antes de recalcular</span>
        </div>
        <p className="ln-hint">
          A pré-visualização é opcional. Salvar configuração cria uma nova versão sem recalcular
          os leads.
        </p>
        <label className="scoring-summary-field">
          <span>Resumo da alteração</span>
          <input
            type="text"
            value={changeSummary}
            placeholder="Ex.: Ajuste de pesos após revisão comercial"
            onChange={(event) => setChangeSummary(event.target.value)}
          />
        </label>
        <label className="scoring-apply-toggle">
          <input
            type="checkbox"
            checked={applyOnSave}
            onChange={(event) => setApplyOnSave(event.target.checked)}
          />
          <span>Recalcular todos os leads ao salvar (deixe desmarcado antes da aprovação inicial)</span>
        </label>
        <div className="scoring-actions">
          <button
            type="button"
            className="ln-btn"
            onClick={() => previewMutation.mutate()}
            disabled={previewMutation.isPending || total !== 100}
          >
            <Sparkles size={14} /> Pré-visualizar impacto
          </button>
          <button
            type="button"
            className="ln-btn ln-btn-primary"
            onClick={() => saveMutation.mutate()}
            disabled={saveMutation.isPending || total !== 100}
          >
            <Save size={14} /> {applyOnSave ? 'Salvar e recalcular' : 'Salvar configuração'}
          </button>
        </div>
        {preview && (
          <div className="scoring-preview">
            <div className="scoring-dist-row">
              <DistributionTable title="Distribuição atual" distribution={preview.current} />
              <DistributionTable title="Nova distribuição" distribution={preview.new} />
            </div>
            <p className="ln-hint">
              Leads que mudam de faixa: {preview.band_changes} · aumentam:{' '}
              {preview.changes.increased} · diminuem: {preview.changes.decreased} · setores
              desconhecidos: {preview.unknown_sectors.sectors.length}
            </p>
          </div>
        )}
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Setores desconhecidos</h3>
          <span>{unknownQuery.data?.sectors.length ?? 0} setor(es) na fila</span>
        </div>
        <p className="ln-hint">
          Setores encontrados em leads que ainda não batem com nenhum segmento ou sinônimo.
          Classifique para adicionar como sinônimo em uma nova versão, sem recalcular os leads até a aplicação.
          {unknownQuery.data?.unknown_without_sector
            ? ` Existem também ${unknownQuery.data.unknown_without_sector} lead(s) sem setor informado.`
            : ''}
        </p>
        <div className="ln-table-wrap">
          <table className="ln-table">
            <thead>
              <tr>
                <th>Setor encontrado</th>
                <th>Leads</th>
                <th>Classificar em</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {(unknownQuery.data?.sectors || []).slice(0, 50).map((item) => (
                <tr key={item.sector}>
                  <td>{item.sector}</td>
                  <td>{item.leads}</td>
                  <td>
                    <select
                      value={unknownChoice[item.sector] || segments[0]?.name || '__new__'}
                      onChange={(event) =>
                        setUnknownChoice((current) => ({
                          ...current,
                          [item.sector]: event.target.value,
                        }))
                      }
                    >
                      {segments.map((segment) => (
                        <option key={segment.name} value={segment.name}>
                          {segment.name}
                        </option>
                      ))}
                      <option value="__new__">Criar segmento com este nome</option>
                    </select>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="ln-btn ln-btn-primary"
                      disabled={classifyMutation.isPending}
                      onClick={() => {
                        const choice =
                          unknownChoice[item.sector] || segments[0]?.name || '__new__'
                        classifyMutation.mutate({
                          sector: item.sector,
                          segment_name: choice === '__new__' ? item.sector : choice,
                        })
                      }}
                    >
                      Classificar
                    </button>
                  </td>
                </tr>
              ))}
              {!(unknownQuery.data?.sectors || []).length && (
                <tr>
                  <td colSpan={4} className="ln-muted">
                    Nenhum setor desconhecido na fila.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="scoring-card">
        <div className="scoring-card-head">
          <h3>Histórico de versões</h3>
          <div className="scoring-head-actions">
            <span>{historyQuery.data?.length ?? 0} versão(ões)</span>
            <button
              type="button"
              className="ln-btn scoring-collapse-btn"
              aria-expanded={historyOpen}
              onClick={() => setHistoryOpen((value) => !value)}
            >
              {historyOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              {historyOpen ? 'Recolher' : 'Expandir'}
            </button>
          </div>
        </div>
        {!historyOpen && (
          <p className="ln-hint scoring-collapsed-hint">Expandir para ver o histórico de versões.</p>
        )}
        {historyOpen && (
        <div className="ln-table-wrap">
          <table className="ln-table">
            <thead>
              <tr>
                <th>Versão</th>
                <th>Data</th>
                <th>Usuário</th>
                <th>Resumo</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {(historyQuery.data || []).map((version) => (
                <tr key={version.id}>
                  <td>v{version.version}</td>
                  <td>{formatDate(version.created_at)}</td>
                  <td>{version.created_by || '—'}</td>
                  <td>{version.change_summary || '—'}</td>
                  <td>
                    <button
                      type="button"
                      className="ln-btn"
                      disabled={restoreMutation.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Restaurar a configuração da versão ${version.version}? Uma nova versão será criada, sem recalcular os leads até a aplicação.`
                          )
                        ) {
                          restoreMutation.mutate(version.version)
                        }
                      }}
                    >
                      <RotateCcw size={14} /> Restaurar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </div>
    </div>
  )
}
