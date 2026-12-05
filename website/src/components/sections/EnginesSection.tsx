import React, { useEffect, useRef, useState } from 'react';
import { Cloud, Cpu, Globe, KeyRound, MemoryStick, Shuffle } from 'lucide-react';
import { ENGINE_MODES, EngineMode, MODE_CHART, OFFLINE_TIERS } from '../../data/auraContent';
import { prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import { ScrambleText } from '../fx/ScrambleText';
import './EnginesSection.css';

const MODES: EngineMode[] = ['offline', 'hybrid', 'cloud'];
const MODE_ICON = { offline: Cpu, hybrid: Shuffle, cloud: Cloud };

/** Three-way engine switch with a live routing chart mirroring ai/hybrid_router.py. */
export const EnginesSection: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const [mode, setMode] = useState<EngineMode>('hybrid');
  const [tier, setTier] = useState(4);
  const touched = useRef(false);
  useReveal(rootRef);
  const inView = useInView(rootRef, '-25% 0px');

  // Auto-cycle the modes until the visitor picks one
  useEffect(() => {
    if (!inView || touched.current || prefersReducedMotion()) return;
    const id = window.setInterval(() => {
      if (touched.current) return;
      setMode((m) => MODES[(MODES.indexOf(m) + 1) % MODES.length]);
    }, 4200);
    return () => window.clearInterval(id);
  }, [inView]);

  const choose = (m: EngineMode) => {
    touched.current = true;
    setMode(m);
  };

  const info = ENGINE_MODES[mode];
  const modeIdx = MODES.indexOf(mode);
  const t = OFFLINE_TIERS[tier];
  const tierPct = [55, 12, 28, 60, 100, 78][tier] ?? 50;

  return (
    <section id="engines" ref={rootRef} className="section engines" data-mode={mode} data-glow="#22d3ee,#6c38f7">
      <div className="container sec-head sec-head--split">
        <div>
          <span className="eyebrow" data-reveal="fade">Dual engine</span>
          <SplitText className="h2" text={'Cloud power.\n*Offline privacy.*'} />
        </div>
        <p className="lead" data-reveal="up" data-delay="0.1">
          Pick where AURA thinks. Gemini Live for real-time duplex voice, Qwen on your own GPU for total privacy, or
          Hybrid, which routes each question on its own.
        </p>
      </div>

      <div className="container engines__grid">
        <div className="engines__main glass" data-reveal="up">
          <div className="seg" role="tablist" aria-label="Engine mode" style={{ '--i': modeIdx } as React.CSSProperties}>
            <span className="seg__thumb" aria-hidden="true" />
            {MODES.map((m) => {
              const Icon = MODE_ICON[m];
              return (
                <button
                  key={m}
                  type="button"
                  role="tab"
                  aria-selected={mode === m}
                  className={`seg__btn ${mode === m ? 'is-active' : ''}`}
                  onClick={() => choose(m)}
                >
                  <Icon size={16} /> {ENGINE_MODES[m].label}
                </button>
              );
            })}
          </div>

          <div className="route">
            <div className="route__head mono">
              <span>What happens</span>
              <span className="route__ends">
                <span>
                  <Cpu size={13} /> Your PC
                </span>
                <span>
                  Cloud <Cloud size={13} />
                </span>
              </span>
            </div>
            {MODE_CHART.map((row, i) => {
              const where = row[mode];
              return (
                <div key={row.what} className={`route__row route__row--${where === '—' ? 'off' : where === 'PC' ? 'pc' : 'cloud'}`}>
                  <span className="route__what">{row.what}</span>
                  <span className="route__track" style={{ '--d': `${i * 55}ms` } as React.CSSProperties}>
                    <span className="route__line" />
                    <span className="route__puck">
                      <span className="mono">{where === '—' ? 'off' : where}</span>
                    </span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        <aside className="engines__side" data-reveal="up" data-delay="0.12">
          <div className="engines__mode glass" key={mode}>
            <span className="engines__mode-label">
              <ScrambleText text={info.label} trigger={mode} />
              <small className="mono">mode</small>
            </span>
            <p className="engines__tagline">{info.tagline}</p>
            <dl className="engines__facts">
              <div>
                <dt>
                  <Globe size={14} /> Internet
                </dt>
                <dd>{info.internet}</dd>
              </div>
              <div>
                <dt>
                  <KeyRound size={14} /> API key
                </dt>
                <dd>{info.key}</dd>
              </div>
              <div>
                <dt>
                  <MemoryStick size={14} /> Local VRAM
                </dt>
                <dd>{info.vram}</dd>
              </div>
            </dl>
            <div className="gauge" aria-hidden="true">
              <span className="gauge__fill" style={{ width: `${info.vramPct}%` }} />
              {Array.from({ length: 24 }).map((_, i) => (
                <i key={i} />
              ))}
            </div>
            <ul className="engines__notes">
              {info.notes.map((n, i) => (
                <li key={n} style={{ animationDelay: `${0.1 + i * 0.08}s` }}>
                  {n}
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>

      <div className="container tiers" data-reveal="up">
        <div className="tiers__head">
          <h3 className="h3">
            Six offline tiers, <span className="serif grad-text">one click.</span>
          </h3>
          <p className="muted">From a 470 MB laptop model to a 7B coder with speculative decoding. AURA picks one for your VRAM.</p>
        </div>
        <div className="tiers__list" role="tablist" aria-label="Offline model tiers">
          {OFFLINE_TIERS.map((ot, i) => (
            <button
              key={ot.id}
              type="button"
              role="tab"
              aria-selected={tier === i}
              className={`tiers__btn ${tier === i ? 'is-active' : ''}`}
              onClick={() => setTier(i)}
              onPointerEnter={() => setTier(i)}
            >
              <span className="mono">{String(i + 1).padStart(2, '0')}</span>
              {ot.profile}
            </button>
          ))}
        </div>
        <div className="tiers__detail glass" key={t.id}>
          <div>
            <span className="tiers__k mono">Model</span>
            <strong className="tiers__model">{t.model}</strong>
          </div>
          <div>
            <span className="tiers__k mono">Best for</span>
            <p>{t.bestFor}</p>
          </div>
          <div>
            <span className="tiers__k mono">Note</span>
            <p>{t.contextNote}</p>
          </div>
          <div className="tiers__vram">
            <span className="tiers__k mono">VRAM · {t.vram}</span>
            <span className="tiers__bar">
              <i style={{ width: `${tierPct}%` }} />
            </span>
          </div>
        </div>
      </div>
    </section>
  );
};
