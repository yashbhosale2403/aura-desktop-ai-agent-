import React, { useEffect, useRef, useState } from 'react';
import { Check, Copy, Maximize2, Volume2 } from 'lucide-react';
import { DEMO_SCENARIOS } from '../../data/auraContent';
import { prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import './SpotlightDemo.css';

type Phase = 'typing' | 'steps' | 'output' | 'hold';

const TYPE_MS = 34;
const STEP_MS = 620;
const OUT_MS = 16;
const HOLD_MS = 3000;

const durationOf = (i: number) => {
  const s = DEMO_SCENARIOS[i];
  return s.prompt.length * TYPE_MS + 350 + 3 * STEP_MS + s.outputPreview.length * OUT_MS + HOLD_MS;
};

/** A self-playing Spotlight bar: types a prompt, shows the pipeline, streams the answer. */
export const SpotlightDemo: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const [idx, setIdx] = useState(0);
  const [run, setRun] = useState(0);
  const [typed, setTyped] = useState('');
  const [phase, setPhase] = useState<Phase>('typing');
  const [step, setStep] = useState(0);
  const [out, setOut] = useState('');
  useReveal(rootRef);
  const inView = useInView(rootRef, '-20% 0px');

  const sc = DEMO_SCENARIOS[idx];

  useEffect(() => {
    if (!inView) return;
    const s = DEMO_SCENARIOS[idx];
    if (prefersReducedMotion()) {
      setTyped(s.prompt);
      setStep(3);
      setOut(s.outputPreview);
      setPhase('hold');
      return;
    }
    const timers: number[] = [];
    const at = (fn: () => void, ms: number) => timers.push(window.setTimeout(fn, ms));
    setTyped('');
    setOut('');
    setStep(0);
    setPhase('typing');

    let t = 0;
    for (let i = 1; i <= s.prompt.length; i++) {
      t += TYPE_MS;
      at(() => setTyped(s.prompt.slice(0, i)), t);
    }
    t += 350;
    at(() => setPhase('steps'), t);
    for (let k = 1; k <= 3; k++) {
      t += STEP_MS;
      at(() => setStep(k), t);
    }
    at(() => setPhase('output'), t);
    for (let i = 1; i <= s.outputPreview.length; i++) {
      t += OUT_MS;
      at(() => setOut(s.outputPreview.slice(0, i)), t);
    }
    at(() => setPhase('hold'), t);
    t += HOLD_MS;
    at(() => {
      setIdx((v) => (v + 1) % DEMO_SCENARIOS.length);
      setRun((r) => r + 1);
    }, t);
    return () => timers.forEach((x) => window.clearTimeout(x));
  }, [idx, run, inView]);

  const pick = (i: number) => {
    setIdx(i);
    setRun((r) => r + 1);
  };

  const steps = [
    { k: 'Parsed', v: `${sc.trigger} · ${sc.kind}` },
    { k: 'Engine', v: sc.engine },
    { k: 'Action', v: sc.actionSummary },
  ];

  return (
    <section id="demo" ref={rootRef} className="section demo" data-glow="#22d3ee,#e860ac">
      <div className="container sec-head sec-head--center">
        <span className="eyebrow" data-reveal="fade">Live demo</span>
        <SplitText className="h2" text={'Ask anything.\n*Watch it act.*'} />
        <p className="lead" data-reveal="up" data-delay="0.1">
          This is the Spotlight bar. Press Ctrl + Shift + Space over any app, type or speak, and AURA picks the tool,
          the engine and the action.
        </p>
      </div>

      <div className="container demo__wrap" data-reveal="scale">
        <div className="demo__desk">
          <div className="demo__wall" aria-hidden="true">
            <span className="demo__wall-a" />
            <span className="demo__wall-b" />
          </div>
          <div className="demo__bgwin" aria-hidden="true">
            <div className="demo__bgwin-bar">
              <i />
              <i />
              <i />
            </div>
            {Array.from({ length: 9 }).map((_, i) => (
              <span key={i} style={{ width: `${30 + ((i * 37) % 60)}%`, marginLeft: `${(i % 3) * 6}%` }} />
            ))}
          </div>

          <div className="demo__island mono" aria-hidden="true">
            <span className={`demo__island-dot demo__island-dot--${phase}`} />
            {phase === 'typing' ? 'Listening' : phase === 'steps' ? 'Thinking' : phase === 'output' ? 'Speaking' : 'Ready'}
          </div>

          <div className="demo__bar" role="img" aria-label={`Spotlight demo: ${sc.prompt}`}>
            <div className="demo__input">
              <img src="./assets/aura-icon.webp" alt="" width={26} height={26} />
              <span className="demo__typed">
                <PromptText text={typed} trigger={sc.trigger} />
                {phase === 'typing' && <span className="demo__caret" />}
              </span>
              <span className="kbd demo__esc">Esc</span>
            </div>

            <div className={`demo__body ${phase !== 'typing' ? 'is-open' : ''}`}>
              <div className="demo__body-inner">
              <div className="demo__steps">
                {steps.map((s, i) => {
                  const done = step > i;
                  const busy = phase === 'steps' && step === i;
                  return (
                    <div key={s.k} className={`demo__step ${done ? 'is-done' : ''} ${busy ? 'is-busy' : ''}`}>
                      <span className="demo__step-ico">{done ? <Check size={11} strokeWidth={3} /> : <i />}</span>
                      <span className="demo__step-k mono">{s.k}</span>
                      <span className="demo__step-v">{s.v}</span>
                    </div>
                  );
                })}
              </div>
              <div className={`demo__out ${phase === 'output' || phase === 'hold' ? 'is-on' : ''}`}>
                <p>
                  {out}
                  {phase === 'output' && <span className="demo__caret demo__caret--cyan" />}
                </p>
                <div className="demo__actions">
                  <span>
                    <Copy size={13} /> Copy
                  </span>
                  <span>
                    <Volume2 size={13} /> Speak
                  </span>
                  <span>
                    <Maximize2 size={13} /> Full view
                  </span>
                </div>
              </div>
              </div>
            </div>
          </div>

          <div className="demo__taskbar" aria-hidden="true">
            <span className="demo__start" />
            {Array.from({ length: 6 }).map((_, i) => (
              <span key={i} className={i === 2 ? 'is-on' : ''} />
            ))}
          </div>
        </div>

        <div className="demo__tabs" role="tablist" aria-label="Demo scenarios">
          {DEMO_SCENARIOS.map((s, i) => (
            <button
              key={s.id}
              type="button"
              role="tab"
              aria-selected={i === idx}
              className={`demo__tab ${i === idx ? 'is-active' : ''}`}
              onClick={() => pick(i)}
            >
              <span className="demo__tab-trig mono">{s.trigger}</span>
              <span className="demo__tab-kind">{s.kind}</span>
              {i === idx && (
                <span
                  key={run}
                  className="demo__tab-prog"
                  style={{ animationDuration: `${durationOf(i)}ms`, animationPlayState: inView ? 'running' : 'paused' }}
                />
              )}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
};

/** Highlights an @prefix at the start of the typed prompt. */
const PromptText: React.FC<{ text: string; trigger: string }> = ({ text, trigger }) => {
  if (trigger.startsWith('@') && text.startsWith('@')) {
    const n = Math.min(text.length, trigger.length);
    return (
      <>
        <span className="demo__prefix">{text.slice(0, n)}</span>
        {text.slice(n)}
      </>
    );
  }
  return <>{text}</>;
};
