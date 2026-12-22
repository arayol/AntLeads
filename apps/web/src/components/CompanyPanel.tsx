import { useEffect, useRef } from 'react'
import { useTranslation } from '../i18n'
import type { CompanyView } from '../data/companyView'
import { LEAD_STAGES, formatBRL, formatDateBR, normalizeLinkedInUrl } from '../data/leads'

function stageColorVar(stage: string): string {
  const match = LEAD_STAGES.find((item) => item.value === stage)
  return match ? `var(${match.colorVar})` : 'var(--lf-faint)'
}

export default function CompanyPanel({
  company,
  onClose,
  onOpenContact,
}: {
  company: CompanyView
  onClose: () => void
  onOpenContact: (contactId: string) => void
}) {
  const { t } = useTranslation()
  const closeRef = useRef<HTMLButtonElement>(null)
  const titleId = `lf-company-title-${company.key.replace(/[^a-zA-Z0-9_-]/g, '-')}`

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    closeRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && document.querySelectorAll('.lf-drawer').length === 1) {
        event.preventDefault()
        onClose()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      previous?.focus?.()
    }
  }, [onClose])

  const displayName = company.isNoCompany ? t('No company') : company.name

  return (
    <>
      <div className="lf-scrim" onClick={onClose} />
      <aside
        className="lf-drawer lf-company-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <div className="lf-dhead">
          <div>
            <h2 id={titleId}>{displayName}</h2>
            <div className="lf-sub">
              {t('{{count}} contacts', { count: company.contacts.length })}
            </div>
          </div>
          <button
            type="button"
            className="lf-btn lf-ghost"
            onClick={onClose}
            ref={closeRef}
          >
            {t('Close')}
          </button>
        </div>

        {company.nameVariants.length > 1 && (
          <div className="lf-comp-variants">
            <span className="lf-sub">{t('Name variants')}:</span>{' '}
            {company.nameVariants.map((variant) => (
              <span className="lf-tag" key={variant}>
                {variant}
              </span>
            ))}
          </div>
        )}
        {company.needsReview && (
          <div className="lf-alert lf-alert-warning" role="note">
            {t('Potential duplicate company name — review')}
          </div>
        )}

        <div className="lf-section lf-first-section">
          <h3>{t('Company summary')}</h3>
          <div className="lf-grid2">
            <div>
              <span className="lf-label">{t('Stage')}</span>
              <div>
                <span
                  className="lf-stage"
                  style={{ background: stageColorVar(company.stage), color: 'var(--lf-bg)' }}
                >
                  {t(company.stage)}
                </span>
              </div>
              {company.hasDivergentStages && (
                <div className="lf-warn lf-hint">{t('Divergent stages')}</div>
              )}
            </div>
            <div>
              <span className="lf-label">{t('Value')}</span>
              <div>{formatBRL(company.estimatedValue)}</div>
            </div>
            <div>
              <span className="lf-label">{t('Responsible')}</span>
              <div>{company.owners.length ? company.owners.join(', ') : t('Unassigned')}</div>
            </div>
            <div>
              <span className="lf-label">{t('Next action')}</span>
              <div>
                {company.nextActionDate ? formatDateBR(company.nextActionDate) : t('No action')}
              </div>
            </div>
            <div>
              <span className="lf-label">{t('Next touch')}</span>
              <div>—</div>
            </div>
            <div className="lf-comp-message">
              <span className="lf-label">{t('Next message')}</span>
              <div>{company.nextMessage || '—'}</div>
            </div>
          </div>
        </div>

        <div className="lf-section">
          <h3>{t('Contacts ({{count}})', { count: company.contacts.length })}</h3>
          <div className="lf-comp-contacts">
            {company.contacts.map((contact) => {
              const info = contact.contact_info ?? {}
              const linkedin = info.linkedin ? normalizeLinkedInUrl(info.linkedin) : ''
              return (
                <article className="lf-contact-card" key={contact.id}>
                  <div className="lf-contact-head">
                    <div>
                      <b>{contact.name}</b>
                      {info.title && <div className="lf-sub">{info.title}</div>}
                    </div>
                    <span
                      className="lf-stage"
                      style={{ background: stageColorVar(contact.stage), color: 'var(--lf-bg)' }}
                    >
                      {t(contact.stage)}
                    </span>
                  </div>
                  <div className="lf-contact-links">
                    {info.email && (
                      <div>
                        <span className="lf-label">{t('Email')}:</span>{' '}
                        <a href={`mailto:${info.email}`}>{info.email}</a>
                      </div>
                    )}
                    {info.phone && (
                      <div>
                        <span className="lf-label">{t('Phone')}:</span> {info.phone}
                      </div>
                    )}
                    {linkedin && (
                      <div>
                        <span className="lf-label">LinkedIn:</span>{' '}
                        <a href={linkedin} target="_blank" rel="noopener noreferrer">
                          {info.linkedin}
                        </a>
                      </div>
                    )}
                    {info.aniversario && (
                      <div>
                        <span className="lf-label">{t('Birthday')}:</span> {info.aniversario}
                      </div>
                    )}
                  </div>
                  <div className="lf-contact-actions">
                    <button
                      type="button"
                      className="lf-btn"
                      onClick={() => onOpenContact(contact.id)}
                    >
                      {t('Open contact')}
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
        </div>

        <div className="lf-section">
          <h3>{t('Touch history ({{count}})', { count: company.timeline.length })}</h3>
          {company.timeline.length ? (
            <div className="lf-timeline">
              {company.timeline.map((item, index) => (
                <article className="lf-evt" key={item.id ?? `${item.contactId}-${item.date}-${index}`}>
                  <small>
                    {formatDateBR(item.date)} · {t(item.channel)} · {item.contactName}
                  </small>
                  {item.summary && (
                    <p className="lf-touch-summary" title={item.summary}>
                      {item.summary}
                    </p>
                  )}
                  {item.text && (
                    <details className="lf-touch-details">
                      <summary>{t('View text')}</summary>
                      <div className="lf-touch-text">{item.text}</div>
                    </details>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="lf-sub">{t('No touches recorded.')}</div>
          )}
        </div>
      </aside>
    </>
  )
}
