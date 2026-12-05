import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowDown, Download, Play } from 'lucide-react';
import {
  GITHUB_RELEASES_URL,
  HERO_CHIPS,
  HERO_DIALOGUES,
  ISLAND_STATES,
  IslandState,
} from '../../data/auraContent';
import { gsap, isFinePointer, prefersReducedMotion } from '../../utils/motion';
import { AuraOrb } from '../fx/AuraOrb';
import { SplitText } from '../fx/SplitText';
import { Magnetic } from '../fx/Magnetic';
import './Hero.css';

interface HeroSectionProps {
  ready: boolean;
  onNavigate: (target: string) => void;
}

export const HeroSection: React.FC<HeroSectionProps> = ({ ready, onNavigate }) => {
  const rootRef = useRef<HTMLElement>(null);
  const [state, setState] = useState<IslandState>('idle');
  const [heard, setHeard] = useState('');
  const [answer, setAnswer] = useState('');
  const [turn, setTurn] = useState(0);
  const [showTalk, setShowTalk] = useState(false);

  const stateRef = useRef<IslandState>('idle');
  const timers = useRef<number[]>([]);
  const typer = useRef<number | null>(null);
  const interacted = useRef(false);
  const turnRef = useRef(0);

  const dialogue = HERO_DIALOGUES[turn % HERO_DIALOGUES.length];

  const setPhase = (s: IslandState) => {
    stateRef.current = s;
    setState(s);
  };

  const clearAll = () => {
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = [];
    if (typer.current) window.clearInterval(typer.current);
    typer.current = null;
  };

  const later = (fn: () => void, ms: number) => {
    timers.current.push(window.setTimeout(fn, ms));
  };

  const typeInto = (text: string, setter: (s: string) => void, msPerChar: number, onDone?: () => void) => {
    if (typer.current) window.clearInterval(typer.current);
    let i = 0;
    typer.current = window.setInterval(() => {
      i += 1;
      setter(text.slice(0, i));
      if (i >= text.length) {
        if (typer.current) window.clearInterval(typer.current);
        typer.current = null;
        onDone?.();
      }
    }, msPerChar);
  };

  const startListening = useCallback(() => {
    clearAll();
    const d = HERO_DIALOGUES[turnRef.current % HERO_DIALOGUES.length];
    setShowTalk(true);
    setAnswer('');
    setHeard('');
    setPhase('listening');
    typeInto(d.ask, setHeard, 42);
  }, []);

  const stopListening = useCallback(() => {
    if (stateRef.current !== 'listening') return;
    clearAll();
    const d = HERO_DIALOGUES[turnRef.current % HERO_DIALOGUES.length];
    setHeard(d.ask);
    setPhase('processing');
    later(() => {
      setPhase('speaking');
      typeInto(d.answer, setAnswer, 24, () => {
        later(() => {
          setPhase('idle');
          later(() => {
            if (stateRef.current === 'idle') {
              setShowTalk(false);
              turnRef.current += 1;
              setTurn(turnRef.current);
            }
          }, 2600);
        }, 1500);
      });
    }, 1150);
  }, []);

  useEffect(() => () => clearAll(), []);

  // One automatic demo turn shortly after the hero appears
  useEffect(() => {
    if (!ready || prefersReducedMotion()) return;
    const a = window.setTimeout(() => {
      if (interacted.current) return;
      startListening();
      const b = window.setTimeout(() => {
        if (!interacted.current) stopListening();
      }, 1700);
      timers.current.push(b);
    }, 2600);
    return () => window.clearTimeout(a);
  }, [ready, startListening, stopListening]);

  // Hold F8 to talk while the hero is on screen
  useEffect(() => {
    const visible = () => {
      const r = rootRef.current?.getBoundingClientRect();
      return !!r && r.bottom > 120 && r.top < window.innerHeight - 120;
    };
    const down = (e: KeyboardEvent) => {
      if (e.key !== 'F8' || e.repeat || !visible()) return;
      e.preventDefault();
      interacted.current = true;
      startListening();
    };
    const up = (e: KeyboardEvent) => {
      if (e.key !== 'F8') return;
      stopListening();
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
    };
  }, [startListening, stopListening]);

  // Entrance timeline
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      const chars = root.querySelectorAll('.hero__title .split__ch');
      if (!ready) {
        gsap.set(chars, { yPercent: 115, opacity: 0, rotate: 8 });
        gsap.set('.hero__fade', { opacity: 0, y: 30 });
        gsap.set('.hero__chip', { opacity: 0, scale: 0.6 });
        gsap.set('.hero__orb-inner', { opacity: 0, scale: 0.86 });
        return;
      }
      const tl = gsap.timeline({ defaults: { ease: 'expo.out' } });
      tl.to('.hero__orb-inner', { opacity: 1, scale: 1, duration: 2.2 }, 0)
        .to(chars, { yPercent: 0, opacity: 1, rotate: 0, duration: 1.3, stagger: 0.028 }, 0.1)
        .to('.hero__fade', { opacity: 1, y: 0, duration: 1.2, stagger: 0.09 }, 0.55)
        .to('.hero__chip', { opacity: 1, scale: 1, duration: 1.1, stagger: 0.08, ease: 'back.out(1.8)' }, 0.9);
    }, root);
    return () => ctx.revert();
  }, [ready]);

  // Scroll-out parallax
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      const st = { trigger: root, start: 'top top', end: 'bottom top', scrub: true };
      gsap.to('.hero__orb-wrap', { yPercent: 22, scale: 0.82, opacity: 0.15, ease: 'none', scrollTrigger: st });
      gsap.to('.hero__content', { yPercent: -18, opacity: 0, ease: 'none', scrollTrigger: { ...st, end: '80% top' } });
      gsap.to('.hero__chips', { yPercent: -30, opacity: 0, ease: 'none', scrollTrigger: { ...st, end: '70% top' } });
      gsap.to('.hero__dock', { y: 60, opacity: 0, ease: 'none', scrollTrigger: { ...st, end: '50% top' } });
    }, root);
    return () => ctx.revert();
  }, []);

  // Mouse parallax on the floating chips
  useEffect(() => {
    const root = rootRef.current;
    if (!root || !isFinePointer() || prefersReducedMotion()) return;
    const chips = Array.from(root.querySelectorAll<HTMLElement>('.hero__chip-inner'));
    const movers = chips.map((el) => ({
      depth: parseFloat(el.dataset.depth || '0.5'),
      x: gsap.quickTo(el, 'x', { duration: 1.2, ease: 'power3' }),
      y: gsap.quickTo(el, 'y', { duration: 1.2, ease: 'power3' }),
    }));
    const onMove = (e: PointerEvent) => {
      const nx = e.clientX / window.innerWidth - 0.5;
      const ny = e.clientY / window.innerHeight - 0.5;
      movers.forEach((m) => {
        m.x(nx * 60 * m.depth);
        m.y(ny * 40 * m.depth);
      });
    };
    window.addEventListener('pointermove', onMove, { passive: true });
    return () => window.removeEventListener('pointermove', onMove);
  }, []);

  const meta = ISLAND_STATES[state];

  const onIslandDown = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    interacted.current = true;
    (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
    startListening();
  };

  const onIslandKey = (e: React.KeyboardEvent, down: boolean) => {
    if (e.key !== ' ' && e.key !== 'Enter') return;
    e.preventDefault();
    if (down && !e.repeat) {
      interacted.current = true;
      startListening();
    } else if (!down) {
      stopListening();
    }
  };

  return (
    <section
      id="hero"
      ref={rootRef}
      className="hero"
      data-state={state}
      style={{ '--state-color': meta.color } as React.CSSProperties}
    >
      <div className="hero__orb-wrap">
        <div className="hero__orb-inner">
          <div className="hero__orb-glow" />
          <AuraOrb state={state} layout="side" className="hero__orb" />
        </div>
      </div>

      <div className="hero__chips" aria-hidden="true">
        {HERO_CHIPS.map((chip, i) => (
          <div key={chip.label} className="hero__chip" style={{ left: `${chip.x}%`, top: `${chip.y}%` }}>
            <div className="hero__chip-inner" data-depth={chip.depth} style={{ animationDelay: `${i * -1.3}s` }}>
              <span className="hero__chip-label">{chip.label}</span>
              <span className="hero__chip-sub">{chip.sub}</span>
            </div>
          </div>
        ))}
      </div>

      <div className="container hero__content">
        <button type="button" className="hero__badge hero__fade" onClick={() => onNavigate('#engines')}>
          <span className="hero__badge-new">New</span>
          Hybrid mode: private work never leaves your PC
        </button>

        <SplitText as="h1" auto={false} className="hero__title h-display" text={'Your desktop.\nYour context.\n*Your AI.*'} />

        <p className="hero__sub hero__fade">
          AURA is a native Windows agent. Hold a key and speak: it sees your screen, runs real OS actions and answers
          out loud, with Gemini Live in the cloud or 100% offline on your GPU.
        </p>

        <div className="hero__ctas hero__fade">
          <Magnetic>
            <a className="btn btn--primary" href={GITHUB_RELEASES_URL} target="_blank" rel="noopener noreferrer">
              <Download size={18} strokeWidth={2.2} /> Download for Windows
            </a>
          </Magnetic>
          <Magnetic>
            <button type="button" className="btn btn--ghost" onClick={() => onNavigate('#demo')}>
              <Play size={16} strokeWidth={2.2} /> See it work
            </button>
          </Magnetic>
        </div>

        <p className="hero__fine hero__fade mono">Windows 10 / 11 · x64 · Free &amp; open source</p>
      </div>

      <div className="hero__dock">
        <div className="hero__dock-inner hero__fade">
        <div className={`talk ${showTalk ? 'is-visible' : ''}`} aria-live="polite">
          <div className="talk__row">
            <span className="talk__who">You</span>
            <p className="talk__text">
              {heard}
              {state === 'listening' && <span className="talk__caret" />}
            </p>
          </div>
          <div className={`talk__row talk__row--aura ${state === 'processing' || state === 'speaking' || answer ? 'is-on' : ''}`}>
            <span className="talk__who talk__who--aura">AURA</span>
            <div>
              <span className="talk__tool mono">
                {state === 'processing' ? (
                  <>
                    <span className="talk__spin" /> routing…
                  </>
                ) : (
                  <>⚡ {dialogue.tool}</>
                )}
              </span>
              <p className="talk__text">{answer}</p>
            </div>
          </div>
        </div>

        <button
          type="button"
          className="island"
          data-state={state}
          onPointerDown={onIslandDown}
          onPointerUp={stopListening}
          onPointerCancel={stopListening}
          onKeyDown={(e) => onIslandKey(e, true)}
          onKeyUp={(e) => onIslandKey(e, false)}
          onContextMenu={(e) => e.preventDefault()}
          aria-label="Press and hold to talk to the AURA demo"
          data-cursor="Hold"
        >
          <span className="island__viz" aria-hidden="true">
            {Array.from({ length: 7 }).map((_, i) => (
              <span key={i} style={{ animationDelay: `${i * 0.09}s` }} />
            ))}
          </span>
          <span className="island__text">
            <strong>{meta.label}</strong>
            <small>{meta.hint}</small>
          </span>
          <span className="kbd island__key">F8</span>
        </button>
        </div>
      </div>

      <button type="button" className="hero__scroll hero__fade" onClick={() => onNavigate('#cockpit')} aria-label="Scroll to product">
        <span className="hero__scroll-line" />
        <ArrowDown size={14} />
      </button>
    </section>
  );
};
