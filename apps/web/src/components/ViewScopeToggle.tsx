import { useState } from 'react'
import { useTranslation } from '../i18n'

export type ViewScope = 'people' | 'companies'

const STORAGE_KEY = 'antleads.viewMode'

export function useViewScope(): [ViewScope, (scope: ViewScope) => void] {
  const [scope, setScopeState] = useState<ViewScope>(() => {
    try {
      return window.localStorage.getItem(STORAGE_KEY) === 'companies' ? 'companies' : 'people'
    } catch {
      return 'people'
    }
  })

  const setScope = (next: ViewScope) => {
    setScopeState(next)
    try {
      window.localStorage.setItem(STORAGE_KEY, next)
    } catch {
      // ignore storage errors
    }
  }

  return [scope, setScope]
}

export function ViewScopeToggle({
  scope,
  onChange,
}: {
  scope: ViewScope
  onChange: (scope: ViewScope) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="lf-seg lf-scope-toggle" role="group" aria-label={t('View by')}>
      <button
        type="button"
        aria-pressed={scope === 'people'}
        onClick={() => onChange('people')}
      >
        {t('People')}
      </button>
      <button
        type="button"
        aria-pressed={scope === 'companies'}
        onClick={() => onChange('companies')}
      >
        {t('Companies')}
      </button>
    </div>
  )
}
