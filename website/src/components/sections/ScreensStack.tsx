import React, { useLayoutEffect, useRef } from 'react';
import { Check } from 'lucide-react';
import { PRODUCT_SCREENS } from '../../data/auraContent';
import { gsap, prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { SplitText } from '../fx/SplitText';
import './ScreensStack.css';

/** Sticky stacked cards: each screen slides over the last, which sinks back and dims. */
export const ScreensStack: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  useReveal(rootRef);

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      const cards = gsap.utils.toArray<HTMLElement>('.stack__card');
      cards.forEach((card, i) => {
        const inner = card.querySelector('.stack__inner');
        const img = card.querySelector('.stack__shot img');
        if (img) {
          gsap.fromTo(img, { scale: 1.12 }, { scale: 1, ease: 'none', scrollTrigger: { trigger: card, start: 'top bottom', end: 'top top', scrub: true } });
        }
        const next = cards[i + 1];
        if (!next || !inner) return;
        gsap.to(inner, {
          scale: 0.9 + i * 0.012,
          rotateX: -6,
          filter: 'brightness(0.45)',
          ease: 'none',
          scrollTrigger: { trigger: next, start: 'top bottom', end: 'top 15%', scrub: true },
        });
      });
    }, root);
    return () => ctx.revert();
  }, []);

  return (
    <section id="screens" ref={rootRef} className="section screens" data-glow="#6c38f7,#e860ac">
      <div className="container sec-head sec-head--split">
        <div>
          <span className="eyebrow" data-reveal="fade">Inside the app</span>
          <SplitText className="h2" text={'Six screens.\n*Zero clutter.*'} />
        </div>
        <p className="lead" data-reveal="up" data-delay="0.1">
          Real captures from the Windows build. A native PySide6 interface that starts in under 50 ms and stays out of
          your way until you call it.
        </p>
      </div>

      <div className="container stack">
        {PRODUCT_SCREENS.map((s, i) => (
          <article key={s.id} className="stack__card" style={{ '--i': i } as React.CSSProperties}>
            <div className="stack__inner">
              <div className="stack__copy">
                <div className="stack__meta">
                  <span className="stack__idx mono">{s.index}</span>
                  <span className="stack__tag mono">{s.tag}</span>
                </div>
                <h3 className="stack__title">{s.title}</h3>
                <p className="stack__sub">{s.subtitle}</p>
                <p className="stack__desc">{s.description}</p>
                <ul className="stack__hl">
                  {s.highlights.map((h) => (
                    <li key={h}>
                      <Check size={14} /> {h}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="stack__shot" style={{ aspectRatio: s.aspect }}>
                <img src={s.image} alt={s.title} loading="lazy" decoding="async" />
              </div>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
};
