import React, { useEffect, useRef } from 'react';
import { gsap, isFinePointer, prefersReducedMotion } from '../../utils/motion';

/** Dot + trailing ring cursor. Grows over interactive elements; shows data-cursor labels. */
export const CustomCursor: React.FC = () => {
  const rootRef = useRef<HTMLDivElement>(null);
  const dotRef = useRef<HTMLDivElement>(null);
  const ringRef = useRef<HTMLDivElement>(null);
  const labelRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!isFinePointer() || prefersReducedMotion()) return;
    const root = rootRef.current;
    const dot = dotRef.current;
    const ring = ringRef.current;
    const label = labelRef.current;
    if (!root || !dot || !ring || !label) return;

    document.documentElement.classList.add('has-cursor');
    root.classList.add('cursor--hidden');

    const dotX = gsap.quickTo(dot, 'x', { duration: 0.08, ease: 'power3' });
    const dotY = gsap.quickTo(dot, 'y', { duration: 0.08, ease: 'power3' });
    const ringX = gsap.quickTo(ring, 'x', { duration: 0.5, ease: 'power3' });
    const ringY = gsap.quickTo(ring, 'y', { duration: 0.5, ease: 'power3' });

    const onMove = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return;
      root.classList.remove('cursor--hidden');
      dotX(e.clientX);
      dotY(e.clientY);
      ringX(e.clientX);
      ringY(e.clientY);
    };

    const onOver = (e: PointerEvent) => {
      const target = e.target as HTMLElement;
      const labelled = target.closest<HTMLElement>('[data-cursor]');
      const interactive = target.closest('a, button, [role="button"], input, label, [data-hover]');
      if (labelled) {
        label.textContent = labelled.dataset.cursor || '';
        root.classList.add('cursor--label');
        root.classList.remove('cursor--hover');
      } else if (interactive) {
        root.classList.add('cursor--hover');
        root.classList.remove('cursor--label');
      } else {
        root.classList.remove('cursor--hover', 'cursor--label');
      }
    };

    const onDown = () => root.classList.add('cursor--down');
    const onUp = () => root.classList.remove('cursor--down');
    const onLeave = () => root.classList.add('cursor--hidden');

    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerover', onOver, { passive: true });
    window.addEventListener('pointerdown', onDown, { passive: true });
    window.addEventListener('pointerup', onUp, { passive: true });
    document.documentElement.addEventListener('pointerleave', onLeave);

    return () => {
      document.documentElement.classList.remove('has-cursor');
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerover', onOver);
      window.removeEventListener('pointerdown', onDown);
      window.removeEventListener('pointerup', onUp);
      document.documentElement.removeEventListener('pointerleave', onLeave);
    };
  }, []);

  return (
    <div ref={rootRef} className="cursor" aria-hidden="true">
      <div ref={ringRef} className="cursor__ring">
        <span ref={labelRef} className="cursor__label" />
      </div>
      <div ref={dotRef} className="cursor__dot" />
    </div>
  );
};
