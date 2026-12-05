import React, { useEffect, useRef, useState } from 'react';
import { Globe2, Monitor } from 'lucide-react';
import { STACK_COMPARISON } from '../../data/auraContent';
import { prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { useSpotlight } from '../../hooks/useSpotlight';
import { SplitText } from '../fx/SplitText';
import './CloudCompanion.css';

const LINES: Array<{ cmd: string; res: string; ok?: boolean }> = [
  { cmd: 'GET  /healthz', res: '200 OK · {"status":"ok"}', ok: true },
  { cmd: 'POST /api/chat', res: '200 · streaming Gemini reply', ok: true },
  { cmd: 'POST /api/screenshot', res: '200 · magic-byte check passed', ok: true },
  { cmd: 'POST /api/document', res: '200 · 3 sections extracted', ok: true },
  { cmd: 'POST /api/workflow', res: '200 · exported summary.md', ok: true },
  { cmd: 'POST /api/chat  ×21 in 60 s', res: '429 · 20 req/min per-IP limit', ok: false },
];

/** Desktop app vs. the optional Cloud Run web companion, with a live request log. */
export const CloudCompanion: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const [shown, setShown] = useState(0);
  const [typed, setTyped] = useState('');
  useReveal(rootRef);
  const inView = useInView(rootRef, '-20% 0px');
  const onSpot = useSpotlight();

  useEffect(() => {
    if (!inView) return;
    if (prefersReducedMotion()) {
      setShown(LINES.length);
      return;
    }
    let line = 0;
    let ch = 0;
    let timer = 0;
    setShown(0);
    setTyped('');
    const step = () => {
      const cur = LINES[line];
      if (ch < cur.cmd.length) {
        ch += 1;
        setTyped(cur.cmd.slice(0, ch));
        timer = window.setTimeout(step, 38);
      } else {
        line += 1;
        ch = 0;
        setShown(line);
        setTyped('');
        if (line >= LINES.length) {
          timer = window.setTimeout(() => {
            line = 0;
            setShown(0);
            step();
          }, 3600);
        } else {
          timer = window.setTimeout(step, 520);
        }
      }
    };
    timer = window.setTimeout(step, 500);
    return () => window.clearTimeout(timer);
  }, [inView]);

  const { desktop, companion } = STACK_COMPARISON;

  return (
    <section id="cloud" ref={rootRef} className="section cloud" data-glow="#3b82f6,#22d3ee">
      <div className="container sec-head sec-head--center">
        <span className="eyebrow" data-reveal="fade">Two ways to run</span>
        <SplitText className="h2" text={'Native on Windows.\n*Light in the browser.*'} />
        <p className="lead" data-reveal="up" data-delay="0.1">
          The desktop app is the full product. The repo also ships a stateless FastAPI workspace for Cloud Run, with
          an honest scope: no OS hooks, no mic drivers, no local weights.
        </p>
      </div>

      <div className="container cloud__grid" onPointerMove={onSpot}>
        {[
          { d: desktop, Icon: Monitor, cls: 'cloud__card--desk' },
          { d: companion, Icon: Globe2, cls: 'cloud__card--web' },
        ].map(({ d, Icon, cls }, ci) => (
          <article key={d.title} className={`cloud__card glass spot ${cls}`} data-reveal={ci ? 'right' : 'left'}>
            <span className="cloud__badge mono">{d.badge}</span>
            <div className="cloud__title">
              <span className="cloud__icon">
                <Icon size={22} />
              </span>
              <div>
                <h3>{d.title}</h3>
                <p>{d.subtitle}</p>
              </div>
            </div>
            <dl className="cloud__points">
              {d.points.map((p) => (
                <div key={p.label}>
                  <dt className="mono">{p.label}</dt>
                  <dd>{p.value}</dd>
                </div>
              ))}
            </dl>
          </article>
        ))}
      </div>

      <div className="container" data-reveal="up">
        <div className="term">
          <div className="term__bar">
            <i />
            <i />
            <i />
            <span className="mono">aura-companion · Cloud Run · :8080</span>
            <span className="term__live mono">
              <span className="led led--green" /> live
            </span>
          </div>
          <div className="term__body mono">
            {LINES.slice(0, shown).map((l) => (
              <div key={l.cmd} className="term__line">
                <span className="term__prompt">›</span>
                <span className="term__cmd">{l.cmd}</span>
                <span className={`term__res ${l.ok ? 'is-ok' : 'is-warn'}`}>{l.res}</span>
              </div>
            ))}
            {shown < LINES.length && (
              <div className="term__line">
                <span className="term__prompt">›</span>
                <span className="term__cmd">
                  {typed}
                  <span className="term__caret" />
                </span>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
};
