import React, { useLayoutEffect, useRef, useState } from 'react';
import { COCKPIT_HOTSPOTS } from '../../data/auraContent';
import { gsap, isNarrow, prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { SplitText } from '../fx/SplitText';
import './CockpitSection.css';

/** Pinned 3D reveal of the real dashboard; scroll walks a tooltip across each hotspot. */
export const CockpitSection: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(-1);
  useReveal(rootRef);

  useLayoutEffect(() => {
    const root = rootRef.current;
    const stage = stageRef.current;
    if (!root || !stage || prefersReducedMotion()) {
      setActive(0);
      return;
    }
    const mm = gsap.matchMedia();
    mm.add('(min-width: 900px)', () => {
      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: stage,
          start: 'top top+=70',
          end: '+=230%',
          pin: true,
          scrub: 1,
          onUpdate: (self) => {
            const p = self.progress;
            const idx = p < 0.24 ? -1 : Math.min(COCKPIT_HOTSPOTS.length - 1, Math.floor(((p - 0.24) / 0.72) * COCKPIT_HOTSPOTS.length));
            setActive((prev) => (prev === idx ? prev : idx));
          },
        },
      });
      tl.fromTo(
        '.cockpit__frame',
        { rotateX: 38, scale: 0.72, y: 40, opacity: 0.35 },
        { rotateX: 0, scale: 1, y: 0, opacity: 1, ease: 'power2.out', duration: 1 }
      )
        .fromTo('.cockpit__dot', { scale: 0, opacity: 0 }, { scale: 1, opacity: 1, stagger: 0.06, duration: 0.3 }, 0.75)
        .to('.cockpit__frame', { scale: 1.03, duration: 2.6, ease: 'none' }, 1.05);
    });
    mm.add('(max-width: 899px)', () => {
      setActive(0);
      gsap.fromTo(
        '.cockpit__frame',
        { rotateX: 20, scale: 0.9, opacity: 0.4 },
        { rotateX: 0, scale: 1, opacity: 1, ease: 'power2.out', scrollTrigger: { trigger: stage, start: 'top 85%', end: 'top 35%', scrub: 1 } }
      );
    });
    return () => mm.revert();
  }, []);

  const spot = active >= 0 ? COCKPIT_HOTSPOTS[active] : null;
  const flip = spot ? spot.x > 60 : false;
  const below = spot ? spot.y < 18 : false;

  return (
    <section id="cockpit" ref={rootRef} className="section cockpit" data-glow="#6c38f7,#22d3ee">
      <div className="container sec-head sec-head--center">
        <span className="eyebrow" data-reveal="fade">The studio dashboard</span>
        <SplitText className="h2" text={'One window.\n*Every* superpower.'} />
        <p className="lead" data-reveal="up" data-delay="0.15">
          A three-column cockpit with a live waveform orb, engine switching, telemetry and one-tap tools. Scroll to take
          the tour.
        </p>
      </div>

      <div ref={stageRef} className="cockpit__stage">
        <div className="cockpit__persp">
          <div className="cockpit__frame">
            <div className="cockpit__chrome">
              <span className="cockpit__app">
                <img src="./assets/aura-icon.webp" alt="" width={16} height={16} /> AURA · Studio Dashboard
              </span>
              <span className="cockpit__win" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            </div>
            <div className="cockpit__screen">
              <img
                src="./assets/aura-dashboard-overview.webp"
                alt="AURA studio dashboard with waveform orb, conversation, quick controls and telemetry"
                width={1475}
                height={905}
                loading="lazy"
                decoding="async"
              />
              <div className="cockpit__scan" aria-hidden="true" />
              {COCKPIT_HOTSPOTS.map((h, i) => (
                <button
                  key={h.id}
                  type="button"
                  className={`cockpit__dot ${i === active ? 'is-active' : ''}`}
                  style={{ left: `${h.x}%`, top: `${h.y}%` }}
                  onClick={() => setActive(i)}
                  aria-label={h.title}
                >
                  <span>{i + 1}</span>
                </button>
              ))}
              {spot && (
                <div
                  className={`cockpit__tip ${flip ? 'is-flip' : ''} ${below ? 'is-below' : ''}`}
                  style={{ left: `${spot.x}%`, top: `${spot.y}%` }}
                  key={spot.id}
                >
                  <span className="cockpit__tip-idx mono">
                    {String(active + 1).padStart(2, '0')} / {String(COCKPIT_HOTSPOTS.length).padStart(2, '0')}
                  </span>
                  <strong>{spot.title}</strong>
                  <p>{spot.body}</p>
                </div>
              )}
            </div>
          </div>
        </div>

        <ol className="cockpit__legend" aria-label="Dashboard tour">
          {COCKPIT_HOTSPOTS.map((h, i) => (
            <li key={h.id} className={i === active ? 'is-active' : ''}>
              <button type="button" onClick={() => setActive(i)}>
                <span className="mono">{String(i + 1).padStart(2, '0')}</span>
                {h.title}
              </button>
              {isNarrow() && <p>{h.body}</p>}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
};
