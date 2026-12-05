import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Search, Sparkles, X } from 'lucide-react';
import { FEATURE_CATEGORIES, FeatureCategoryId, FeatureItem, TOTAL_FEATURES } from '../../data/auraContent';
import { Flip, gsap, prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useSpotlight } from '../../hooks/useSpotlight';
import { SplitText } from '../fx/SplitText';
import './FeatureCatalog.css';

type Filter = 'highlights' | 'all' | FeatureCategoryId;

interface Card extends FeatureItem {
  cat: FeatureCategoryId;
  catLabel: string;
  n: number;
}

const CARDS: Card[] = FEATURE_CATEGORIES.flatMap((c) =>
  c.items.map((it, i) => ({ ...it, cat: c.id, catLabel: c.shortLabel, n: i + 1 }))
);

const scopeClass = (s: string) => `scope scope--${s.split(' ')[0]}`;

/** Every shipped capability, filterable with FLIP-animated reflow. */
export const FeatureCatalog: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const flipState = useRef<Flip.FlipState | null>(null);
  const [filter, setFilter] = useState<Filter>('highlights');
  const [query, setQuery] = useState('');
  useReveal(rootRef);
  const onSpot = useSpotlight();

  const q = query.trim().toLowerCase();
  const visible = useMemo(() => {
    const set = new Set<string>();
    CARDS.forEach((c) => {
      const inFilter = filter === 'all' ? true : filter === 'highlights' ? !!c.highlight : c.cat === filter;
      const inQuery =
        !q || `${c.title} ${c.badge} ${c.description} ${c.scope} ${c.catLabel}`.toLowerCase().includes(q);
      if ((q ? true : inFilter) && inQuery) set.add(c.id);
    });
    return set;
  }, [filter, q]);

  const capture = () => {
    if (!gridRef.current || prefersReducedMotion()) return;
    flipState.current = Flip.getState(gridRef.current.querySelectorAll('.feat'));
  };

  const pick = (f: Filter) => {
    if (f === filter && !q) return;
    capture();
    setQuery('');
    setFilter(f);
  };

  useLayoutEffect(() => {
    const state = flipState.current;
    if (!state) return;
    flipState.current = null;
    Flip.from(state, {
      duration: 0.7,
      ease: 'power3.inOut',
      stagger: 0.012,
      absolute: true,
      nested: true,
      prune: true,
      onEnter: (els) => gsap.fromTo(els, { opacity: 0, scale: 0.85, y: 30 }, { opacity: 1, scale: 1, y: 0, duration: 0.6, delay: 0.15, stagger: 0.02, ease: 'expo.out' }),
      onLeave: (els) => gsap.to(els, { opacity: 0, scale: 0.85, duration: 0.35, ease: 'power2.in' }),
    });
  }, [visible]);

  const tabs: Array<{ id: Filter; label: string; count: number }> = [
    { id: 'highlights', label: 'Highlights', count: CARDS.filter((c) => c.highlight).length },
    { id: 'all', label: 'Everything', count: TOTAL_FEATURES },
    ...FEATURE_CATEGORIES.map((c) => ({ id: c.id as Filter, label: c.shortLabel, count: c.items.length })),
  ];

  const activeCat = FEATURE_CATEGORIES.find((c) => c.id === filter);

  return (
    <section id="features" ref={rootRef} className="section catalog" data-glow="#a259ff,#e860ac">
      <div className="container sec-head sec-head--split">
        <div>
          <span className="eyebrow" data-reveal="fade">
            {TOTAL_FEATURES} capabilities
          </span>
          <SplitText className="h2" text={'Every feature.\n*Seriously,* everything.'} />
        </div>
        <p className="lead" data-reveal="up" data-delay="0.1">
          Every card below ships in the current build. Filter by area, or search for the thing you need, like
          “offline”, “timer” or “OCR”.
        </p>
      </div>

      <div className="container catalog__bar" data-reveal="up">
        <div className="catalog__tabs" role="tablist" aria-label="Feature categories">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={!q && filter === t.id}
              className={`catalog__tab ${!q && filter === t.id ? 'is-active' : ''}`}
              onClick={() => pick(t.id)}
            >
              {t.id === 'highlights' && <Sparkles size={14} />}
              {t.label}
              <span className="catalog__count mono">{t.count}</span>
            </button>
          ))}
        </div>
        <label className="catalog__search">
          <Search size={16} />
          <input
            type="search"
            placeholder="Search features"
            value={query}
            onChange={(e) => {
              capture();
              setQuery(e.target.value);
            }}
            aria-label="Search features"
          />
          {query && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => {
                capture();
                setQuery('');
              }}
            >
              <X size={14} />
            </button>
          )}
        </label>
      </div>

      <div className="container catalog__meta mono" aria-live="polite">
        <span>
          {q ? `“${query.trim()}”` : activeCat ? activeCat.label : filter === 'all' ? 'All capabilities' : 'Editor’s highlights'}
        </span>
        <span>
          {visible.size} / {TOTAL_FEATURES}
        </span>
      </div>

      <div ref={gridRef} className="container catalog__grid" onPointerMove={onSpot}>
        {CARDS.map((c) => (
          <article
            key={c.id}
            data-flip-id={c.id}
            className={`feat spot ${c.highlight ? 'feat--hl' : ''}`}
            style={{ display: visible.has(c.id) ? undefined : 'none' }}
          >
            <div className="feat__top">
              <span className="feat__cat mono">
                {c.catLabel} · {String(c.n).padStart(2, '0')}
              </span>
              <span className={scopeClass(c.scope)}>{c.scope}</span>
            </div>
            <h3 className="feat__title">{c.title}</h3>
            <p className="feat__desc">{c.description}</p>
            <span className="feat__badge mono">{c.badge}</span>
          </article>
        ))}
        {visible.size === 0 && (
          <p className="catalog__empty">
            Nothing matches “{query.trim()}”. Try “voice”, “screen” or “offline”.
          </p>
        )}
      </div>
    </section>
  );
};
