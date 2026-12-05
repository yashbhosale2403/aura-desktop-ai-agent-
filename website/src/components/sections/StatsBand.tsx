import React, { useRef } from 'react';
import { STATS } from '../../data/auraContent';
import { useReveal } from '../../hooks/useReveal';
import { Counter } from '../fx/Counter';
import './StatsBand.css';

export const StatsBand: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  useReveal(rootRef);
  return (
    <section ref={rootRef} className="stats" aria-label="AURA in numbers">
      <div className="container stats__grid">
        {STATS.map((s, i) => (
          <div key={s.label} className="stats__item" data-reveal="up" data-delay={i * 0.08}>
            <span className="stats__num">
              <Counter value={s.value} prefix={s.prefix ?? ''} suffix={s.suffix} />
            </span>
            <span className="stats__label mono">{s.label}</span>
          </div>
        ))}
      </div>
    </section>
  );
};
