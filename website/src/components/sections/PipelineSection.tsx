import React, { useLayoutEffect, useRef, useState } from 'react';
import { Check, Cloud, Cpu, Mic, ScanText, Zap } from 'lucide-react';
import { WORKFLOW_STAGES } from '../../data/auraContent';
import { gsap, prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import './PipelineSection.css';

const ICONS = [Mic, ScanText, Cpu, Zap];

const TOOLS = [
  'open_application',
  'open_folder',
  'search_and_open_file',
  'open_url_or_search',
  'system_control',
  'set_timer',
  'read_selection',
  'replace_selection',
  'read_clipboard',
  'copy_to_clipboard',
  'capture_screen_for_vision',
  'read_document',
  'save_note',
  'run_macro',
  'web_search',
  'get_system_info',
];

const OCR_LINES = [
  { t: 'PS C:\\dev\\aura> npm run build', c: 'cmd' },
  { t: '> vite build', c: '' },
  { t: 'Error: Cannot find module ./config/paths', c: 'err' },
  { t: '    at build.ps1:14:3', c: 'err' },
  { t: 'Build failed in 1.84s', c: 'warn' },
  { t: 'PS C:\\dev\\aura> _', c: 'cmd' },
];

/* ---------- Stage visuals ---------- */
const ListenVisual = () => (
  <div className="pv pv--listen">
    <div className="pv-listen__key">
      <span className="kbd-3d">F8</span>
      <span className="pv-listen__hold mono">hold</span>
    </div>
    <div className="pv-listen__wave" aria-hidden="true">
      {Array.from({ length: 38 }).map((_, i) => (
        <span key={i} style={{ animationDelay: `${(i % 9) * -0.11}s`, '--h': `${30 + Math.abs(Math.sin(i * 0.7)) * 70}%` } as React.CSSProperties} />
      ))}
    </div>
    <div className="pv-listen__meters">
      <div className="pv-meter">
        <span className="mono">Spotify</span>
        <div className="pv-meter__bar">
          <i className="pv-meter__fill pv-meter__fill--duck" />
        </div>
        <span className="mono pv-meter__val">−80%</span>
      </div>
      <div className="pv-meter">
        <span className="mono">Mic</span>
        <div className="pv-meter__bar">
          <i className="pv-meter__fill pv-meter__fill--mic" />
        </div>
        <span className="mono pv-meter__val pv-led">open</span>
      </div>
    </div>
    <p className="pv__caption mono">180 ms pre-roll · Silero VAD · Faster-Whisper</p>
  </div>
);

const SeeVisual = () => (
  <div className="pv pv--see">
    <div className="pv-term">
      <div className="pv-term__bar">
        <i />
        <i />
        <i />
        <span className="mono">Windows Terminal</span>
      </div>
      <div className="pv-term__body mono">
        {OCR_LINES.map((l, i) => (
          <div key={i} className={`pv-term__line ${l.c}`} style={{ '--i': i } as React.CSSProperties}>
            <span>{l.t}</span>
          </div>
        ))}
        <div className="pv-term__scan" />
      </div>
    </div>
    <div className="pv-see__out">
      <span className="chip">
        <ScanText size={14} /> 6 lines read
      </span>
      <span className="chip pv-see__hit">line 14 · missing module</span>
    </div>
    <p className="pv__caption mono">PrintWindow → Windows.Media.Ocr → Qwen2.5-VL</p>
  </div>
);

const ThinkVisual = () => (
  <div className="pv pv--think">
    <svg className="pv-router" viewBox="0 0 520 300" aria-hidden="true">
      <defs>
        <linearGradient id="pvGradPc" x1="0" x2="1">
          <stop offset="0" stopColor="#e860ac" />
          <stop offset="1" stopColor="#b87cf8" />
        </linearGradient>
        <linearGradient id="pvGradCloud" x1="0" x2="1">
          <stop offset="0" stopColor="#e860ac" />
          <stop offset="1" stopColor="#22d3ee" />
        </linearGradient>
      </defs>
      <path className="pv-router__path" d="M70 150 C 160 150, 170 70, 260 70 S 380 70, 450 70" stroke="url(#pvGradCloud)" />
      <path className="pv-router__path pv-router__path--b" d="M70 150 C 160 150, 170 230, 260 230 S 380 230, 450 230" stroke="url(#pvGradPc)" />
      <path className="pv-router__flow" d="M70 150 C 160 150, 170 70, 260 70 S 380 70, 450 70" stroke="#22d3ee" />
      <path className="pv-router__flow pv-router__flow--b" d="M70 150 C 160 150, 170 230, 260 230 S 380 230, 450 230" stroke="#b87cf8" />
    </svg>
    <div className="pv-node pv-node--in">
      <span className="mono">your question</span>
    </div>
    <div className="pv-node pv-node--cloud">
      <Cloud size={16} />
      <span>
        <strong>Gemini Live</strong>
        <small className="mono">web · big questions</small>
      </span>
    </div>
    <div className="pv-node pv-node--pc">
      <Cpu size={16} />
      <span>
        <strong>Your PC · Qwen</strong>
        <small className="mono">apps · screen · files</small>
      </span>
    </div>
    <div className="pv-think__q pv-think__q--1 mono">"latest RTX prices" → Cloud</div>
    <div className="pv-think__q pv-think__q--2 mono">"open my notes" → PC</div>
    <p className="pv__caption mono">Hybrid router · @cloud / @offline override · 6 s local fallback</p>
  </div>
);

const ActVisual = () => (
  <div className="pv pv--act">
    <div className="pv-tools">
      {TOOLS.map((t, i) => (
        <span key={t} className="pv-tool mono" style={{ '--i': i } as React.CSSProperties}>
          {t}
        </span>
      ))}
    </div>
    <div className="pv-macro">
      <div className="pv-macro__head">
        <span className="mono">@macro focus mode</span>
        <span className="pv-macro__timer mono">25:00</span>
      </div>
      {['Open VS Code', 'Start 25 min timer', 'Brightness to 40%', 'Mute distractions'].map((s, i) => (
        <div key={s} className="pv-macro__step" style={{ '--i': i } as React.CSSProperties}>
          <span className="pv-macro__check">
            <Check size={12} strokeWidth={3} />
          </span>
          {s}
        </div>
      ))}
    </div>
    <p className="pv__caption mono">16 OS tools · 18 system controls · spoken by Piper or Gemini</p>
  </div>
);

const VISUALS = [ListenVisual, SeeVisual, ThinkVisual, ActVisual];

export const PipelineSection: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const pinRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  useReveal(rootRef);
  useInView(rootRef);

  useLayoutEffect(() => {
    const root = rootRef.current;
    const pin = pinRef.current;
    const track = trackRef.current;
    if (!root || !pin || !track || prefersReducedMotion()) return;
    const mm = gsap.matchMedia();

    mm.add('(min-width: 900px)', () => {
      const distance = () => track.scrollWidth - window.innerWidth;
      const tween = gsap.to(track, {
        x: () => -distance(),
        ease: 'none',
        scrollTrigger: {
          trigger: pin,
          start: 'top top',
          end: () => `+=${distance()}`,
          pin: true,
          scrub: 1,
          invalidateOnRefresh: true,
          onUpdate: (self) => {
            const idx = Math.min(WORKFLOW_STAGES.length - 1, Math.round(self.progress * (WORKFLOW_STAGES.length - 1)));
            setActive((p) => (p === idx ? p : idx));
            gsap.set('.pipe__bar i', { scaleX: self.progress });
          },
        },
      });
      gsap.utils.toArray<HTMLElement>('.pipe__panel').forEach((panel) => {
        gsap.fromTo(
          panel.querySelector('.pipe__visual'),
          { rotateY: -14, x: 120 },
          {
            rotateY: 0,
            x: 0,
            ease: 'none',
            scrollTrigger: { trigger: panel, containerAnimation: tween, start: 'left right', end: 'center center', scrub: true },
          }
        );
        gsap.fromTo(
          panel.querySelector('.pipe__num'),
          { xPercent: 40 },
          {
            xPercent: -40,
            ease: 'none',
            scrollTrigger: { trigger: panel, containerAnimation: tween, start: 'left right', end: 'right left', scrub: true },
          }
        );
      });
    });

    mm.add('(max-width: 899px)', () => {
      gsap.utils.toArray<HTMLElement>('.pipe__panel').forEach((panel, i) => {
        gsap.timeline({
          scrollTrigger: {
            trigger: panel,
            start: 'top 60%',
            end: 'bottom 40%',
            onToggle: (self) => self.isActive && setActive(i),
          },
        });
      });
    });

    return () => mm.revert();
  }, []);

  return (
    <section id="pipeline" ref={rootRef} className="section pipeline" data-glow="#ff9575,#a259ff">
      <div className="container sec-head sec-head--split">
        <div>
          <span className="eyebrow" data-reveal="fade">How it works</span>
          <SplitText className="h2" text={'From a keypress\nto *done.*'} />
        </div>
        <p className="lead" data-reveal="up" data-delay="0.1">
          Four stages run in about the time it takes to let go of F8. AURA listens, looks at your screen, picks the right
          brain and then actually does the thing.
        </p>
      </div>

      <div ref={pinRef} className="pipe__pin">
        <div className="pipe__hud container">
          <div className="pipe__steps">
            {WORKFLOW_STAGES.map((s, i) => (
              <span key={s.step} className={`pipe__step ${i === active ? 'is-active' : ''} ${i < active ? 'is-done' : ''}`}>
                <span className="mono">{s.step}</span> {s.title}
              </span>
            ))}
          </div>
          <div className="pipe__bar">
            <i />
          </div>
        </div>

        <div ref={trackRef} className="pipe__track">
          {WORKFLOW_STAGES.map((s, i) => {
            const Icon = ICONS[i];
            const Visual = VISUALS[i];
            return (
              <article key={s.step} className={`pipe__panel ${i === active ? 'is-active' : ''}`} data-stage={i}>
                <div className="pipe__copy">
                  <span className="pipe__num" aria-hidden="true">
                    {s.step}
                  </span>
                  <span className="pipe__eyebrow mono">
                    <Icon size={14} /> {s.eyebrow}
                  </span>
                  <h3 className="pipe__title">{s.title}</h3>
                  <p className="pipe__summary">{s.summary}</p>
                  <ul className="pipe__mods">
                    {s.modules.map((m) => (
                      <li key={m}>
                        <Check size={14} /> {m}
                      </li>
                    ))}
                  </ul>
                  <span className="pipe__runtime mono">{s.runtimeLabel}</span>
                </div>
                <div className="pipe__visual">
                  <Visual />
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
};
