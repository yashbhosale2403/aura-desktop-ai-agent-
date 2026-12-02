import React, { useEffect, useRef } from 'react';
import gsap from 'gsap';
import { prefersReducedMotion, WIPE_EASE } from '../utils/motion';

interface SplitHeadingProps {
  as?: 'h1' | 'h2' | 'h3';
  lines: string[];
  className?: string;
  immediate?: boolean;
  active?: boolean;
  delay?: number;
  duration?: number;
  stagger?: number;
  highlightLastLine?: boolean;
}

export const SplitHeading: React.FC<SplitHeadingProps> = ({
  as: Tag = 'h2',
  lines,
  className = 'display-h2',
  immediate = false,
  active = true,
  delay = 0,
  duration = 1.05,
  stagger = 0.14,
  highlightLastLine = false,
}) => {
  const containerRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || prefersReducedMotion()) return;

    const lineNodes = el.querySelectorAll<HTMLElement>('.split-line-inner');
    if (!lineNodes.length) return;

    const ctx = gsap.context(() => {
      gsap.set(lineNodes, {
        y: 36,
        rotate: 2.2,
        skewX: -2.2,
        opacity: 0,
        clipPath: 'inset(0 0 100% 0)',
        transformOrigin: 'left bottom',
      });

      if (immediate && !active) {
        return;
      }

      const animVars: gsap.TweenVars = {
        y: 0,
        rotate: 0,
        skewX: 0,
        opacity: 1,
        clipPath: 'inset(0 0 -20% 0)',
        duration,
        stagger,
        delay,
        ease: WIPE_EASE,
      };

      if (!immediate) {
        animVars.scrollTrigger = {
          trigger: el,
          start: 'top 84%',
          once: true,
        };
      }

      gsap.to(lineNodes, animVars);
    }, el);

    return () => ctx.revert();
  }, [lines.join('|'), immediate, active, delay, duration, stagger]);

  return (
    <Tag ref={containerRef} className={className}>
      {lines.map((line, i) => {
        const isItalic = highlightLastLine && i === lines.length - 1;
        return (
          <span key={`${line}-${i}`} className="split-line-mask">
            <span
              className="split-line-inner"
              style={isItalic ? { fontStyle: 'italic', color: 'var(--violet-soft)' } : undefined}
            >
              {line}
            </span>
          </span>
        );
      })}
    </Tag>
  );
};
