import React, { useEffect, useRef } from 'react';
import { gsap, prefersReducedMotion } from '../../utils/motion';

interface CounterProps {
  value: number;
  prefix?: string;
  suffix?: string;
  duration?: number;
}

/** Counts up from 0 the first time it scrolls into view. */
export const Counter: React.FC<CounterProps> = ({ value, prefix = '', suffix = '', duration = 2 }) => {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (prefersReducedMotion()) {
      el.textContent = `${prefix}${value}${suffix}`;
      return;
    }
    const obj = { n: 0 };
    const tween = gsap.to(obj, {
      n: value,
      duration,
      ease: 'power3.out',
      onUpdate: () => {
        el.textContent = `${prefix}${Math.round(obj.n)}${suffix}`;
      },
      scrollTrigger: { trigger: el, start: 'top 92%', once: true },
    });
    return () => {
      tween.scrollTrigger?.kill();
      tween.kill();
    };
  }, [value, prefix, suffix, duration]);

  return (
    <span ref={ref}>
      {prefix}0{suffix}
    </span>
  );
};
