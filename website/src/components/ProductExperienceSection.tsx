import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ArrowLeft, ArrowRight, Maximize2, X } from 'lucide-react';
import { PRODUCT_SCREENS } from '../data/auraContent';
import { SplitHeading } from './SplitHeading';
import { prefersReducedMotion } from '../utils/motion';
import './Sections.css';

export const ProductExperienceSection: React.FC = () => {
  const [activeIdx, setActiveIdx] = useState(0);
  const [direction, setDirection] = useState<1 | -1>(1);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const frameRef = useRef<HTMLDivElement>(null);

  const current = PRODUCT_SCREENS[activeIdx];
  const prevScreen = PRODUCT_SCREENS[(activeIdx - 1 + PRODUCT_SCREENS.length) % PRODUCT_SCREENS.length];
  const nextScreen = PRODUCT_SCREENS[(activeIdx + 1) % PRODUCT_SCREENS.length];

  const go = (delta: 1 | -1) => {
    setDirection(delta);
    setActiveIdx((prev) => (prev + delta + PRODUCT_SCREENS.length) % PRODUCT_SCREENS.length);
  };

  useEffect(() => {
    const el = frameRef.current;
    if (!el || prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        {
          x: direction * 54,
          rotate: direction * 2.2,
          scale: 0.965,
          opacity: 0.35,
        },
        {
          x: 0,
          rotate: 0,
          scale: 1,
          opacity: 1,
          duration: 0.85,
          ease: 'power3.out',
        }
      );
    }, el);

    return () => ctx.revert();
  }, [activeIdx, direction]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && lightboxOpen) setLightboxOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [lightboxOpen]);

  return (
    <section id="experience" className="band-elevated aura-section">
      <div className="aura-container">
        {/* DBW Work / Exhibition style asymmetric top row */}
        <div className="aura-exhibition-header">
          <div>
            <span className="eyebrow">01 · DESKTOP INTERFACES</span>
            <SplitHeading
              as="h2"
              className="display-h2"
              lines={['Real Interfaces,', 'Captured Live.']}
            />
          </div>

          <div className="aura-exhibition-header__right">
            <p className="aura-compact-lead">
              Native Windows 11 PySide6 surfaces — cockpit, Spotlight, 16 tools, FTS5 history, and DPAPI settings.
            </p>
            <div className="aura-carousel-controls">
              <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
                {current.index} / 0{PRODUCT_SCREENS.length}
              </span>
              <div style={{ display: 'flex', gap: '0.6rem' }}>
                <button
                  type="button"
                  className="aura-circle-arrow"
                  onClick={() => go(-1)}
                  aria-label="Previous interface capture"
                >
                  <ArrowLeft size={16} />
                </button>
                <button
                  type="button"
                  className="aura-circle-arrow"
                  onClick={() => go(1)}
                  aria-label="Next interface capture"
                >
                  <ArrowRight size={16} />
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Screen selector tabs */}
        <div className="aura-screen-tabs" role="tablist" aria-label="AURA Product Captures">
          {PRODUCT_SCREENS.map((item, i) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={i === activeIdx}
              className={`aura-screen-tab ${i === activeIdx ? 'aura-screen-tab--active' : ''}`}
              onClick={() => {
                setDirection(i >= activeIdx ? 1 : -1);
                setActiveIdx(i);
              }}
            >
              <span className="mono-tag">{item.index}</span>
              <span>{item.shortLabel}</span>
            </button>
          ))}
        </div>

        {/* Multi-column editorial composition */}
        <div className="aura-exhibition-stage">
          <button
            type="button"
            className="aura-stage-side aura-stage-side--prev"
            onClick={() => go(-1)}
            aria-label={`View ${prevScreen.title}`}
          >
            <img src={prevScreen.image} alt={prevScreen.title} loading="lazy" />
          </button>

          <div ref={frameRef} className="aura-stage-main">
            <div className="aura-stage-main__topbar">
              <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                {current.tag}
              </span>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.8rem' }}>
                <span className="aura-env-badge">{current.environment}</span>
                <button
                  type="button"
                  className="aura-expand-btn"
                  onClick={() => setLightboxOpen(true)}
                  aria-label={`Inspect ${current.title} in full view`}
                >
                  <Maximize2 size={14} />
                  <span>Inspect</span>
                </button>
              </div>
            </div>

            <button
              type="button"
              className="aura-stage-image-btn"
              onClick={() => setLightboxOpen(true)}
              aria-label={`Open full resolution view of ${current.title}`}
            >
              <img
                src={current.image}
                alt={`${current.title} — ${current.subtitle}`}
                loading="lazy"
              />
            </button>

            <div className="aura-stage-caption-row">
              <div>
                <h3 className="display-h3" style={{ fontSize: 'clamp(24px, 2.2vw, 34px)' }}>
                  {current.title}
                </h3>
                <p className="body-editorial" style={{ marginTop: '0.45rem', fontSize: '0.96rem' }}>
                  {current.description}
                </p>
              </div>

              <ul className="aura-highlight-list mono-tag">
                {current.highlights.map((h) => (
                  <li key={h}>{h}</li>
                ))}
              </ul>
            </div>
          </div>

          <button
            type="button"
            className="aura-stage-side aura-stage-side--next"
            onClick={() => go(1)}
            aria-label={`View ${nextScreen.title}`}
          >
            <img src={nextScreen.image} alt={nextScreen.title} loading="lazy" />
          </button>
        </div>
      </div>

      {/* High-resolution modal inspector */}
      {lightboxOpen && (
        <div
          className="aura-lightbox"
          role="dialog"
          aria-modal="true"
          aria-label={current.title}
          onClick={() => setLightboxOpen(false)}
        >
          <div className="aura-lightbox__inner" onClick={(e) => e.stopPropagation()}>
            <div className="aura-lightbox__head">
              <div>
                <span className="eyebrow">{current.tag}</span>
                <div style={{ marginTop: '0.35rem', fontSize: '1.1rem', fontWeight: 500 }}>
                  {current.title}
                </div>
              </div>
              <button
                type="button"
                className="aura-burger aura-burger--open"
                onClick={() => setLightboxOpen(false)}
                aria-label="Close screenshot inspector"
              >
                <X size={18} />
              </button>
            </div>
            <img src={current.image} alt={current.title} className="aura-lightbox__img" />
            <p className="legend-caption">
              {current.environment} · {current.subtitle}
            </p>
          </div>
        </div>
      )}
    </section>
  );
};
