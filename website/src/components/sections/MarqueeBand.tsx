import React, { useLayoutEffect, useRef } from 'react';
import { MARQUEE_ROWS } from '../../data/auraContent';
import { clamp, gsap, prefersReducedMotion, ScrollTrigger } from '../../utils/motion';
import { useInView } from '../../hooks/useInView';
import './MarqueeBand.css';

/** Two counter-running capability ribbons that speed up, reverse and skew with scroll velocity. */
export const MarqueeBand: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  useInView(rootRef);

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      const tracks = gsap.utils.toArray<HTMLElement>('.marquee__track');
      const loops = tracks.map((track, i) =>
        gsap.fromTo(
          track,
          { xPercent: i % 2 ? -50 : 0 },
          { xPercent: i % 2 ? 0 : -50, duration: 46 + i * 8, ease: 'none', repeat: -1 }
        )
      );
      const skewTo = gsap.quickTo('.marquee__rows', 'skewY', { duration: 0.8, ease: 'power3' });
      let direction = 1;
      ScrollTrigger.create({
        trigger: root,
        start: 'top bottom',
        end: 'bottom top',
        onUpdate: (self) => {
          const v = self.getVelocity();
          direction = self.direction;
          const boost = 1 + Math.min(Math.abs(v) / 350, 5);
          loops.forEach((loop) => gsap.to(loop, { timeScale: direction * boost, duration: 0.2, overwrite: true }));
          loops.forEach((loop) => gsap.to(loop, { timeScale: direction, duration: 1.4, delay: 0.25, ease: 'power2.out' }));
          skewTo(clamp(v / -260, -3.5, 3.5));
        },
        onLeave: () => skewTo(0),
        onLeaveBack: () => skewTo(0),
      });
    }, root);
    return () => ctx.revert();
  }, []);

  return (
    <section ref={rootRef} className="marquee" aria-label="AURA capabilities">
      <div className="marquee__rows">
        {MARQUEE_ROWS.map((row, r) => (
          <div key={r} className={`marquee__row marquee__row--${r}`}>
            <div className="marquee__track">
              {[...row, ...row].map((item, i) => (
                <span key={i} className={`marquee__item ${i % 2 ? 'is-outline' : ''}`}>
                  {item}
                  <svg className="marquee__star" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 0c.6 6.4 5.6 11.4 12 12-6.4.6-11.4 5.6-12 12-.6-6.4-5.6-11.4-12-12C6.4 11.4 11.4 6.4 12 0Z" />
                  </svg>
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
};
