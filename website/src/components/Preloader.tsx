import React, { useEffect, useRef, useState } from 'react';
import { gsap, prefersReducedMotion } from '../utils/motion';
import './Preloader.css';

const MILESTONES = ['Win32 pre-splash', 'Audio engine', 'Hotkey hooks', 'Voice models', 'Ready'];

interface PreloaderProps {
  onReveal: () => void;
}

/** Staged-startup intro: counter + ring + milestone log, then a split-curtain reveal. */
export const Preloader: React.FC<PreloaderProps> = ({ onReveal }) => {
  const [done, setDone] = useState(() => prefersReducedMotion());
  const rootRef = useRef<HTMLDivElement>(null);
  const countRef = useRef<HTMLSpanElement>(null);
  const ringRef = useRef<SVGCircleElement>(null);
  const stepRef = useRef<HTMLSpanElement>(null);
  const revealRef = useRef(onReveal);
  revealRef.current = onReveal;

  useEffect(() => {
    if (prefersReducedMotion()) {
      revealRef.current();
      return;
    }
    const root = rootRef.current;
    if (!root) return;

    let revealed = false;
    const reveal = () => {
      if (revealed) return;
      revealed = true;
      revealRef.current();
    };

    const ctx = gsap.context(() => {
      const circumference = 2 * Math.PI * 54;
      const progress = { p: 0 };
      const tl = gsap.timeline({ onComplete: () => setDone(true) });

      gsap.set(ringRef.current, { strokeDasharray: circumference, strokeDashoffset: circumference });

      tl.fromTo('.pre__char', { yPercent: 120, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.9, stagger: 0.07, ease: 'expo.out' }, 0.05)
        .fromTo('.pre__meta', { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: 0.6, ease: 'power3.out' }, 0.25)
        .to(
          progress,
          {
            p: 100,
            duration: 1.55,
            ease: 'power2.inOut',
            onUpdate: () => {
              const p = progress.p;
              if (countRef.current) countRef.current.textContent = String(Math.round(p)).padStart(3, '0');
              if (ringRef.current) ringRef.current.style.strokeDashoffset = String(circumference * (1 - p / 100));
              const idx = Math.min(MILESTONES.length - 1, Math.floor((p / 100) * MILESTONES.length));
              if (stepRef.current && stepRef.current.textContent !== MILESTONES[idx]) stepRef.current.textContent = MILESTONES[idx];
            },
          },
          0.15
        )
        .to('.pre__center', { scale: 1.08, opacity: 0, duration: 0.55, ease: 'power3.in' }, '+=0.05')
        .add(reveal, '-=0.2')
        .to('.pre__half--top', { yPercent: -100, duration: 1, ease: 'expo.inOut' }, '-=0.25')
        .to('.pre__half--bottom', { yPercent: 100, duration: 1, ease: 'expo.inOut' }, '<')
        .to('.pre__seam', { scaleX: 0, opacity: 0, duration: 0.6, ease: 'power2.out' }, '<');

      // Never block the page for long, even if the tab was backgrounded
      gsap.delayedCall(6, () => {
        reveal();
        setDone(true);
      });
    }, root);

    return () => ctx.revert();
  }, []);

  if (done) return null;

  return (
    <div ref={rootRef} className="pre" aria-hidden="true">
      <div className="pre__half pre__half--top" />
      <div className="pre__half pre__half--bottom" />
      <div className="pre__seam" />

      <div className="pre__center">
        <div className="pre__ring">
          <svg viewBox="0 0 120 120">
            <defs>
              <linearGradient id="preGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#22d3ee" />
                <stop offset="55%" stopColor="#a259ff" />
                <stop offset="100%" stopColor="#e860ac" />
              </linearGradient>
            </defs>
            <circle cx="60" cy="60" r="54" className="pre__track" />
            <circle ref={ringRef} cx="60" cy="60" r="54" className="pre__progress" />
          </svg>
          <span ref={countRef} className="pre__count">
            000
          </span>
        </div>

        <div className="pre__word">
          {['A', 'U', 'R', 'A'].map((c, i) => (
            <span key={i} className="pre__char">
              {c}
            </span>
          ))}
        </div>

        <div className="pre__meta">
          <span className="pre__dot" />
          <span ref={stepRef}>{MILESTONES[0]}</span>
        </div>
      </div>
    </div>
  );
};
