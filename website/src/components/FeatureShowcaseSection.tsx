import React, { useMemo, useState } from 'react';
import {
  Database,
  Lock,
  MicOff,
  Play,
  Search,
  ShieldCheck,
  Sparkles,
  Terminal,
  Volume2,
  X,
} from 'lucide-react';
import {
  DEMO_SCENARIOS,
  FEATURE_CATEGORIES,
  FeatureCategoryId,
  FeatureItem,
  FeatureScope,
  SECURITY_BADGES,
  VOICE_ROSTER,
} from '../data/auraContent';
import { SplitHeading } from './SplitHeading';
import './Sections.css';

type TabSelection = FeatureCategoryId | 'all';

const SCOPE_CLASS: Record<FeatureScope, string> = {
  Cloud: 'aura-scope-pill--cloud',
  Offline: 'aura-scope-pill--offline',
  Hybrid: 'aura-scope-pill--hybrid',
  Desktop: 'aura-scope-pill--desktop',
  'Web Companion': 'aura-scope-pill--web',
};

const SECURITY_ICONS: Record<string, React.ReactNode> = {
  dpapi: <Lock size={16} strokeWidth={1.7} />,
  'zero-listen': <MicOff size={16} strokeWidth={1.7} />,
  'log-redaction': <ShieldCheck size={16} strokeWidth={1.7} />,
  'local-fts5': <Database size={16} strokeWidth={1.7} />,
  'cloudrun-hardening': <Terminal size={16} strokeWidth={1.7} />,
};

export const FeatureShowcaseSection: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabSelection>('engines');
  const [filterQuery, setFilterQuery] = useState('');
  const [activeScenarioId, setActiveScenarioId] = useState(DEMO_SCENARIOS[0].id);
  const [pulseKey, setPulseKey] = useState(0);

  const normalizedQuery = filterQuery.trim().toLowerCase();

  const totalCount = useMemo(
    () => FEATURE_CATEGORIES.reduce((sum, cat) => sum + cat.items.length, 0),
    []
  );

  const visibleGroups = useMemo(() => {
    if (normalizedQuery) {
      return FEATURE_CATEGORIES.map((cat) => ({
        ...cat,
        items: cat.items.filter(
          (item) =>
            item.title.toLowerCase().includes(normalizedQuery) ||
            item.badge.toLowerCase().includes(normalizedQuery) ||
            item.description.toLowerCase().includes(normalizedQuery) ||
            item.scope.toLowerCase().includes(normalizedQuery)
        ),
      })).filter((cat) => cat.items.length > 0);
    }

    if (activeTab === 'all') {
      return FEATURE_CATEGORIES;
    }

    return FEATURE_CATEGORIES.filter((cat) => cat.id === activeTab);
  }, [activeTab, normalizedQuery]);

  const activeCategory = useMemo(
    () => FEATURE_CATEGORIES.find((cat) => cat.id === activeTab),
    [activeTab]
  );

  const activeScenario = useMemo(
    () => DEMO_SCENARIOS.find((s) => s.id === activeScenarioId) ?? DEMO_SCENARIOS[0],
    [activeScenarioId]
  );

  const renderTile = (item: FeatureItem) => (
    <article
      key={item.id}
      className={`aura-feature-tile ${item.highlight ? 'aura-feature-tile--highlight' : ''}`}
    >
      <div className="aura-feature-tile__top">
        <span className={`aura-scope-pill mono-tag ${SCOPE_CLASS[item.scope]}`}>
          {item.scope}
        </span>
        <span className="aura-feature-tile__badge mono-tag">{item.badge}</span>
      </div>
      <h3 className="aura-feature-tile__title">{item.title}</h3>
      <p className="aura-feature-tile__desc">{item.description}</p>
    </article>
  );

  return (
    <section id="features" className="band-void aura-section">
      <div className="aura-container">
        {/* Editorial Section Header */}
        <div className="aura-features-head">
          <div>
            <span className="eyebrow">02 · COMPLETE FEATURE CATALOG</span>
            <SplitHeading
              as="h2"
              className="display-h2"
              lines={['Every Capability.', 'Zero Clutter.']}
            />
          </div>
          <div className="aura-features-head__right">
            <p className="aura-compact-lead">
              {totalCount} code-verified Windows desktop, voice, vision, and Cloud Run capabilities.
            </p>
            <div className="aura-feature-filter">
              <Search size={15} className="aura-feature-filter__icon" aria-hidden="true" />
              <input
                type="text"
                value={filterQuery}
                onChange={(e) => setFilterQuery(e.target.value)}
                placeholder="Filter by tool, hotkey, Qwen, WASAPI..."
                aria-label="Filter AURA features"
                className="aura-feature-filter__input"
              />
              {filterQuery && (
                <button
                  type="button"
                  onClick={() => setFilterQuery('')}
                  className="aura-feature-filter__clear"
                  aria-label="Clear feature filter"
                >
                  <X size={14} />
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Interactive Category Tabs */}
        <div className="aura-cat-tabs" role="tablist" aria-label="AURA Feature Categories">
          {FEATURE_CATEGORIES.map((cat) => {
            const selected = !normalizedQuery && activeTab === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={`aura-cat-tab ${selected ? 'aura-cat-tab--active' : ''}`}
                onClick={() => {
                  setFilterQuery('');
                  setActiveTab(cat.id);
                }}
              >
                <span className="mono-tag aura-cat-tab__idx">{cat.index}</span>
                <span>{cat.shortLabel}</span>
                <span className="mono-tag aura-cat-tab__num">{cat.items.length}</span>
              </button>
            );
          })}

          <button
            type="button"
            role="tab"
            aria-selected={!normalizedQuery && activeTab === 'all'}
            className={`aura-cat-tab ${!normalizedQuery && activeTab === 'all' ? 'aura-cat-tab--active' : ''}`}
            onClick={() => {
              setFilterQuery('');
              setActiveTab('all');
            }}
          >
            <Sparkles size={13} aria-hidden="true" />
            <span>All {totalCount}</span>
          </button>
        </div>

        {/* Category Context Bar */}
        {!normalizedQuery && activeCategory && activeTab !== 'all' && (
          <div className="aura-cat-context">
            <div>
              <span className="mono-tag aura-cat-context__eyebrow">{activeCategory.eyebrow}</span>
              <p className="aura-cat-context__headline">{activeCategory.headline}</p>
            </div>
            <span className="mono-tag aura-cat-context__count">{activeCategory.countLabel}</span>
          </div>
        )}

        {/* Breathable Feature Grid */}
        <div className="aura-feature-groups">
          {visibleGroups.map((group) => (
            <div key={group.id} className="aura-feature-group">
              {(activeTab === 'all' || Boolean(normalizedQuery)) && (
                <div className="aura-feature-group__head">
                  <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                    {group.index} · {group.label.toUpperCase()}
                  </span>
                  <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
                    {group.items.length} items
                  </span>
                </div>
              )}
              <div className="aura-feature-grid">{group.items.map(renderTile)}</div>
            </div>
          ))}

          {visibleGroups.length === 0 && (
            <div className="aura-feature-empty">
              <p>
                No capabilities match <span className="mono-tag">&ldquo;{filterQuery}&rdquo;</span>.
              </p>
              <button
                type="button"
                className="aura-mode-tab"
                onClick={() => setFilterQuery('')}
              >
                Reset Filter
              </button>
            </div>
          )}
        </div>

        {/* Interactive Live Hotkey & Action Simulator */}
        <div className="aura-simulator" aria-label="Interactive Action and Hotkey Explorer">
          <div className="aura-simulator__head">
            <div>
              <span className="eyebrow">INTERACTIVE ACTION EXPLORER</span>
              <h3 className="display-h3" style={{ marginTop: '0.55rem' }}>
                Trigger Once. Execute In Place.
              </h3>
            </div>
            <span className="mono-tag aura-simulator__hint">
              Select any trigger to trace AURA&apos;s live runtime path
            </span>
          </div>

          <div className="aura-simulator__grid">
            <div className="aura-simulator__triggers" role="tablist" aria-label="Action Triggers">
              {DEMO_SCENARIOS.map((scenario) => {
                const isSelected = scenario.id === activeScenario.id;
                return (
                  <button
                    key={scenario.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    className={`aura-sim-trigger ${isSelected ? 'aura-sim-trigger--active' : ''}`}
                    onClick={() => {
                      setActiveScenarioId(scenario.id);
                      setPulseKey((k) => k + 1);
                    }}
                  >
                    <div className="aura-sim-trigger__row">
                      <span className="mono-tag aura-sim-trigger__cmd">{scenario.trigger}</span>
                      <span className="mono-tag aura-sim-trigger__kind">{scenario.kind}</span>
                    </div>
                    <span className="aura-sim-trigger__engine mono-tag">{scenario.engine}</span>
                  </button>
                );
              })}
            </div>

            <div key={pulseKey} className="aura-simulator__console">
              <div className="aura-sim-console__bar">
                <span className="aura-sim-console__dots" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  AURA SPOTLIGHT · {activeScenario.kind.toUpperCase()}
                </span>
                <span className="mono-tag aura-sim-console__live">
                  <Play size={11} /> SIMULATED
                </span>
              </div>

              <div className="aura-sim-console__prompt">
                <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
                  INPUT
                </span>
                <p className="mono-tag">{activeScenario.prompt}</p>
              </div>

              <div className="aura-sim-console__trace">
                <span className="mono-tag" style={{ color: 'var(--cyan-telemetry)' }}>
                  PIPELINE · {activeScenario.engine}
                </span>
                <p>{activeScenario.actionSummary}</p>
              </div>

              <div className="aura-sim-console__output">
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  RESULT
                </span>
                <p>{activeScenario.outputPreview}</p>
              </div>
            </div>
          </div>
        </div>

        {/* Voice & Speech Roster */}
        <div className="aura-roster-block">
          <div className="aura-roster-block__head">
            <span className="eyebrow">VOICE &amp; SPEECH ROSTER</span>
            <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
              <Volume2 size={14} style={{ display: 'inline', verticalAlign: '-2px', marginRight: 6 }} />
              15 Neural &amp; Cloud Personas · 4 STT Tiers · 5 Earcons
            </span>
          </div>

          <div className="aura-roster-grid">
            <div className="aura-roster-card aura-roster-card--wide">
              <div className="aura-roster-card__top">
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  {VOICE_ROSTER.gemini.countLabel}
                </span>
                <span className="aura-roster-card__sub">{VOICE_ROSTER.gemini.detail}</span>
              </div>
              <div className="aura-voice-pills">
                {VOICE_ROSTER.gemini.voices.map((v) => (
                  <span key={v} className="aura-voice-pill mono-tag">
                    {v}
                  </span>
                ))}
              </div>
            </div>

            <div className="aura-roster-card">
              <div className="aura-roster-card__top">
                <span className="mono-tag" style={{ color: 'var(--cyan-telemetry)' }}>
                  {VOICE_ROSTER.piper.countLabel}
                </span>
                <span className="aura-roster-card__sub">{VOICE_ROSTER.piper.detail}</span>
              </div>
              <div className="aura-piper-list">
                {VOICE_ROSTER.piper.voices.map((v) => (
                  <div key={v.name} className="aura-piper-item">
                    <span className="mono-tag">{v.name}</span>
                    <span>{v.style}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="aura-roster-card">
              <div className="aura-roster-card__top">
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  {VOICE_ROSTER.whisper.countLabel}
                </span>
                <span className="aura-roster-card__sub">{VOICE_ROSTER.whisper.detail}</span>
              </div>
              <div className="aura-voice-pills">
                {VOICE_ROSTER.whisper.tiers.map((t) => (
                  <span key={t} className="aura-voice-pill mono-tag">
                    {t}
                  </span>
                ))}
              </div>

              <div className="aura-roster-card__divider" />

              <div className="aura-roster-card__top">
                <span className="mono-tag" style={{ color: 'var(--ink-primary)' }}>
                  {VOICE_ROSTER.earcons.countLabel}
                </span>
                <span className="aura-roster-card__sub">{VOICE_ROSTER.earcons.detail}</span>
              </div>
              <div className="aura-voice-pills">
                {VOICE_ROSTER.earcons.chimes.map((c) => (
                  <span key={c} className="aura-voice-pill aura-voice-pill--muted mono-tag">
                    {c}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Security & Privacy Guarantees */}
        <div className="aura-security-strip" aria-label="Security and Privacy Guarantees">
          <div className="aura-security-strip__head">
            <span className="eyebrow">SECURITY &amp; ZERO-LISTEN GUARANTEES</span>
            <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
              DPAPI Encrypted · Zero Plaintext Secrets
            </span>
          </div>
          <div className="aura-security-grid">
            {SECURITY_BADGES.map((badge) => (
              <div key={badge.id} className="aura-security-card">
                <div className="aura-security-card__icon" aria-hidden="true">
                  {SECURITY_ICONS[badge.id] ?? <ShieldCheck size={16} />}
                </div>
                <span className="mono-tag aura-security-card__mech">{badge.mechanism}</span>
                <h4 className="aura-security-card__title">{badge.title}</h4>
                <p className="aura-security-card__desc">{badge.summary}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Signature Electric-Violet Vector Line-Art Frieze */}
      <div className="aura-frieze marquee-wrapper" aria-hidden="true">
        <div className="marquee-track">
          {[0, 1].map((dup) => (
            <div key={dup} className="aura-frieze__row">
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <rect x="10" y="14" width="100" height="40" rx="20" />
                <circle cx="34" cy="34" r="10" />
                <path d="M54 34 H92" />
              </svg>
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <path d="M18 34 V24 M30 44 V24 M42 54 V14 M54 46 V22 M66 56 V12 M78 44 V24 M90 40 V28 M102 36 V32" />
              </svg>
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <rect x="20" y="10" width="80" height="48" rx="4" />
                <path d="M20 24 H100 M36 38 L52 38 M36 46 H78" />
              </svg>
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <circle cx="60" cy="34" r="22" />
                <circle cx="60" cy="34" r="8" />
                <path d="M26 34 H38 M82 34 H94 M60 4 V14 M60 54 V64" />
              </svg>
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <rect x="18" y="16" width="26" height="36" rx="4" />
                <rect x="52" y="16" width="26" height="36" rx="4" />
                <path d="M88 22 H108 M88 34 H104 M88 46 H108" />
              </svg>
              <svg viewBox="0 0 120 68" className="aura-frieze__svg">
                <path d="M24 52 L60 12 L96 52 M40 38 H80" />
              </svg>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
