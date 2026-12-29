import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './automations.css'
import AutomationsOrb from './AutomationsOrb'
import { BrandIcon } from './BrandIcons'
import * as I from './AutomationIcons'
import { CATEGORIES, MORE_CATEGORIES, SAMPLE_AUTOMATIONS, SORTS, TEMPLATES, agoLabel, modeLabel } from '../lib/automations'

const CATEGORY_ICONS = { grid: I.Grid, workflow: I.Workflow, briefcase: I.Briefcase, chat: I.Chat, cloud: I.Cloud, code: I.Code, calendar: I.Calendar }
const IS_MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '')
const SOON = 'The workflow builder arrives with the n8n connection.'

// Closes a popover on Escape or on a press outside of it.
function useDismiss(open, onClose) {
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const down = (e) => ref.current && !ref.current.contains(e.target) && onClose()
    const key = (e) => e.key === 'Escape' && onClose()
    document.addEventListener('pointerdown', down)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('pointerdown', down)
      document.removeEventListener('keydown', key)
    }
  }, [open, onClose])
  return ref
}

function Toggle({ on, onChange, label }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} className="au-toggle" onClick={() => onChange(!on)}>
      <i />
    </button>
  )
}

function AutomationCard({ a, onToggle, onRun }) {
  const [menu, setMenu] = useState(false)
  const close = useCallback(() => setMenu(false), [])
  const host = useDismiss(menu, close)
  const active = a.status === 'active'

  return (
    <article className={`au-card ${a.lit ? 'is-lit' : ''}`}>
      <div className="au-card-top">
        <div className={`au-tile ${a.art ? 'is-art' : ''}`}>
          <BrandIcon name={a.icon} size={a.art ? 60 : 34} />
        </div>
        <div className="au-card-body">
          <h3 className="au-card-title">{a.title}</h3>
          <p className="au-card-desc">{a.description}</p>
        </div>
        <div className="au-menu-host" ref={host}>
          <button type="button" className="au-dots" aria-label={`More options for ${a.title}`} aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu((m) => !m)}>
            <I.Dots />
          </button>
          {menu && (
            <div role="menu" className="au-pop">
              <button type="button" role="menuitem" onClick={() => { close(); onRun(a.id) }}>Run now</button>
              <button type="button" role="menuitem" onClick={() => { close(); onToggle(a.id, !active) }}>{active ? 'Pause' : 'Resume'}</button>
            </div>
          )}
        </div>
      </div>

      <div className="au-card-foot">
        <span className={`au-status ${active ? 'is-active' : 'is-paused'}`}><i aria-hidden="true" />{active ? 'Active' : 'Paused'}</span>
        {active && (
          <>
            <span className="au-sep" aria-hidden="true">•</span>
            <span>{modeLabel(a.mode)}</span>
          </>
        )}
        <span className="au-last"><I.Clock width={15} height={15} />Last run: {agoLabel(a.lastRunMin)}</span>
        <span className="au-ctl">
          {a.mode === 'manual' ? (
            <button type="button" className={`au-run ${a.running ? 'is-running' : ''}`} disabled={a.running} aria-label={a.running ? `${a.title} is running` : `Run ${a.title}`} onClick={() => onRun(a.id)}>
              {a.running ? <span className="au-spin" /> : <I.Play width={18} height={18} />}
            </button>
          ) : (
            <Toggle on={active} onChange={(on) => onToggle(a.id, on)} label={`${a.title}: ${active ? 'on' : 'off'}`} />
          )}
        </span>
      </div>
    </article>
  )
}

export default function AutomationsView({ onOpenSidebar, sidebarCollapsed, onToggleSidebar }) {
  const [items, setItems] = useState(SAMPLE_AUTOMATIONS)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('all')
  const [sort, setSort] = useState('recent')
  const [layout, setLayout] = useState('grid')
  const [moreOpen, setMoreOpen] = useState(false)
  const [sortOpen, setSortOpen] = useState(false)
  const [notice, setNotice] = useState(null)
  const [scrolled, setScrolled] = useState(false)
  const searchRef = useRef(null)
  const timers = useRef(new Set())

  const closeMore = useCallback(() => setMoreOpen(false), [])
  const closeSort = useCallback(() => setSortOpen(false), [])
  const moreRef = useDismiss(moreOpen, closeMore)
  const sortRef = useDismiss(sortOpen, closeSort)

  // Ctrl/Cmd + K jumps to the search box.
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        searchRef.current?.focus()
        searchRef.current?.select()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    const pending = timers.current
    return () => pending.forEach(clearTimeout)
  }, [])

  const later = (fn, ms) => {
    const t = setTimeout(() => { timers.current.delete(t); fn() }, ms)
    timers.current.add(t)
  }
  const soon = () => {
    setNotice(SOON)
    later(() => setNotice(null), 4500)
  }

  const setStatus = useCallback((id, on) => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, status: on ? 'active' : 'paused' } : x))), [])
  const run = useCallback((id) => {
    setItems((xs) => xs.map((x) => (x.id === id ? { ...x, running: true } : x)))
    later(() => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, running: false, lastRunMin: 0 } : x))), 1300)
  }, [])

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    const cmp = SORTS.find((s) => s.id === sort)?.compare
    return items
      .filter((a) => (category === 'all' ? true : category === 'mine' ? a.mine : a.categories.includes(category)))
      .filter((a) => !q || `${a.title} ${a.description} ${a.icon}`.toLowerCase().includes(q))
      .sort(cmp)
  }, [items, query, category, sort])

  const extra = MORE_CATEGORIES.find((c) => c.id === category)
  const sortLabel = SORTS.find((s) => s.id === sort)?.label

  return (
    <section className="relative z-10 flex min-w-0 flex-1 flex-col">
      {/* The page scrolls from the very top of the screen, so nothing is sliced off by a hard edge: the toolbar
          floats over it and a soft fade (shown once the page has moved) lets cards slip away beneath it. */}
      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden" onScroll={(e) => setScrolled(e.currentTarget.scrollTop > 8)}>
        <div className="au-wrap">
          <div className="au-hero">
            <div className="au-hero-text">
              <p className="au-eyebrow">Automations &amp; Integrations</p>
              <h1 className="au-title">Connect. Automate. <em>Do more.</em></h1>
              <p className="au-lede">
                <span>Create custom workflows and connect with your favorite tools.</span>
                <span>Your assistant can handle the repetitive, so you can focus on what truly matters.</span>
              </p>
            </div>
            <div className="au-orb"><AutomationsOrb /></div>
          </div>

          <div className="au-layout">
            <label className="au-search">
              <I.Search width={26} height={26} />
              <input
                ref={searchRef} type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Escape' && setQuery('')}
                placeholder="Search for an automation… e.g. “backup my files”, “notify me”, or “create a report”"
                aria-label="Search automations" autoComplete="off" spellCheck={false}
              />
              <kbd className="au-kbd" aria-hidden="true">{IS_MAC ? '⌘ K' : 'Ctrl K'}</kbd>
            </label>

            <div className="au-pills" role="group" aria-label="Categories">
              {CATEGORIES.map((c) => {
                const Icon = CATEGORY_ICONS[c.icon]
                return (
                  <button key={c.id} type="button" className="au-pill" aria-pressed={category === c.id} onClick={() => setCategory(c.id)}>
                    <Icon width={20} height={20} />
                    {c.label}
                  </button>
                )
              })}
              <div className="au-more" ref={moreRef}>
                <button type="button" className="au-pill" aria-pressed={Boolean(extra)} aria-haspopup="menu" aria-expanded={moreOpen} onClick={() => setMoreOpen((o) => !o)}>
                  {extra ? extra.label : 'More'}
                  <I.ChevronDown width={18} height={18} />
                </button>
                {moreOpen && (
                  <div role="menu" className="au-pop is-left">
                    {MORE_CATEGORIES.map((c) => (
                      <button key={c.id} type="button" role="menuitem" onClick={() => { setCategory(c.id); closeMore() }}>{c.label}</button>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="au-main">
              <div className="au-head">
                <h2><I.Sparkle width={26} height={26} />Your Automations</h2>
                <div className="au-head-ctl">
                  <div className="au-sort" ref={sortRef}>
                    <button type="button" className="au-sort-btn" aria-haspopup="menu" aria-expanded={sortOpen} onClick={() => setSortOpen((o) => !o)}>
                      Sort by: <b>{sortLabel}</b><I.ChevronDown width={17} height={17} />
                    </button>
                    {sortOpen && (
                      <div role="menu" className="au-pop">
                        {SORTS.map((s) => (
                          <button key={s.id} type="button" role="menuitemradio" aria-checked={sort === s.id} onClick={() => { setSort(s.id); closeSort() }}>{s.label}</button>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="au-views" role="group" aria-label="Layout">
                    <button type="button" aria-pressed={layout === 'grid'} aria-label="Grid view" onClick={() => setLayout('grid')}><I.Grid width={20} height={20} /></button>
                    <button type="button" aria-pressed={layout === 'list'} aria-label="List view" onClick={() => setLayout('list')}><I.List width={20} height={20} /></button>
                  </div>
                </div>
              </div>

              {visible.length > 0 ? (
                <div className={`au-grid ${layout === 'list' ? 'is-list' : ''}`}>
                  {visible.map((a) => (
                    <AutomationCard key={a.id} a={a} onToggle={setStatus} onRun={run} />
                  ))}
                </div>
              ) : (
                <div className="au-empty" role="status">
                  <p>{query ? `No automations match “${query.trim()}”.` : 'No automations in this category yet.'}</p>
                  {query ? (
                    <button type="button" className="au-link" onClick={() => setQuery('')}>Clear search</button>
                  ) : (
                    <button type="button" className="au-link" onClick={() => setCategory('all')}>Show all automations</button>
                  )}
                </div>
              )}
              <p className="au-foot">These are sample automations. Yours appear here once n8n is connected.</p>
            </div>

            <aside className="au-rail" aria-label="Create a workflow">
              <I.Sparkle className="au-rail-star" width={38} height={38} />
              <h2>Create Your Own Workflow</h2>
              <p>Combine actions, set triggers, and let ARCHON handle the rest.</p>
              <button type="button" className="au-scratch" onClick={soon}>
                <I.Workflow width={24} height={24} />
                <span>Start from scratch</span>
                <I.ChevronRight width={18} height={18} />
              </button>
              <hr />
              <h3 className="au-rail-sub"><I.Flame size={20} />Popular Templates</h3>
              {TEMPLATES.map((t) => (
                <button key={t.id} type="button" className="au-template" onClick={soon}>
                  <span className="au-tile is-sm"><BrandIcon name={t.icon} size={28} /></span>
                  <span className="au-template-text"><b>{t.title}</b><small>{t.description}</small></span>
                  <I.ChevronRight width={18} height={18} />
                </button>
              ))}
              {notice && <p className="au-notice" role="status">{notice}</p>}
            </aside>
          </div>
        </div>
      </div>

      <div className={`au-fade ${scrolled ? 'is-on' : ''}`} aria-hidden="true" />
      <header className="pointer-events-none absolute inset-x-0 top-0 z-20 flex h-[calc(4rem+env(safe-area-inset-top))] items-center gap-3 px-5 pt-[env(safe-area-inset-top)] sm:px-7">
        <button type="button" onClick={onOpenSidebar} aria-label="Open menu" className="pointer-events-auto -ml-2 grid h-10 w-10 place-items-center rounded-full text-mute transition-colors hover:text-gold lg:hidden">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h10" /></svg>
        </button>
        <button
          type="button" onClick={onToggleSidebar} aria-label={sidebarCollapsed ? 'Show sidebar' : 'Hide sidebar'} aria-pressed={!sidebarCollapsed}
          title={sidebarCollapsed ? 'Show sidebar (Ctrl+B)' : 'Hide sidebar (Ctrl+B)'}
          className="pointer-events-auto -ml-2 hidden h-10 w-10 place-items-center rounded-full text-mute transition-colors hover:text-gold lg:grid"
        >
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="16" rx="5" /><path d="M9.500 4v16" /></svg>
        </button>
      </header>
    </section>
  )
}