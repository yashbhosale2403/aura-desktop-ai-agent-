import { RefObject, useLayoutEffect } from 'react';
import { gsap, prefersReducedMotion } from '../utils/motion';

type RevealKind = 'up' | 'fade' | 'scale' | 'left' | 'right' | 'blur' | 'clip';

const FROM: Record<RevealKind, gsap.TweenVars> = {
  up: { y: 60, opacity: 0 },
  fade: { opacity: 0 },
  scale: { scale: 0.88, opacity: 0, y: 30 },
  left: { x: -70, opacity: 0 },
  right: { x: 70, opacity: 0 },
  blur: { opacity: 0, filter: 'blur(14px)', y: 24 },
  clip: { opacity: 0, clipPath: 'inset(0 0 100% 0 round 24px)', y: 40 },
};

/**
 * Animates every `[data-reveal]` and `[data-split]` element inside `scope`
 * the first time it scrolls into view.
 *   data-reveal="up|fade|scale|left|right|blur|clip"  data-delay="0.1"
 *   data-stagger="0.08" on a parent of [data-reveal-item] children
 */
export function useReveal(scope: RefObject<HTMLElement>, deps: unknown[] = []) {
  useLayoutEffect(() => {
    const root = scope.current;
    if (!root || prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      gsap.utils.toArray<HTMLElement>('[data-reveal]', root).forEach((el) => {
        const kind = (el.dataset.reveal as RevealKind) || 'up';
        const delay = parseFloat(el.dataset.delay || '0');
        const from = FROM[kind] ?? FROM.up;
        const to: gsap.TweenVars = {
          duration: kind === 'fade' ? 1.2 : 1.25,
          delay,
          ease: 'expo.out',
          scrollTrigger: { trigger: el, start: 'top 90%', once: true },
        };
        for (const key of Object.keys(from)) {
          if (key === 'opacity' || key === 'scale') to[key] = 1;
          else if (key === 'filter') to.filter = 'blur(0px)';
          else if (key === 'clipPath') to.clipPath = 'inset(0 0 0% 0 round 24px)';
          else to[key] = 0;
        }
        if (from.filter || from.clipPath) to.clearProps = 'filter,clipPath';
        gsap.fromTo(el, from, to);
      });

      gsap.utils.toArray<HTMLElement>('[data-split]', root).forEach((el) => {
        const chars = el.querySelectorAll('.split__ch');
        const delay = parseFloat(el.dataset.delay || '0');
        gsap.fromTo(
          chars,
          { yPercent: 110, rotate: 6, opacity: 0 },
          {
            yPercent: 0,
            rotate: 0,
            opacity: 1,
            duration: 1.15,
            delay,
            stagger: { each: 0.018 },
            ease: 'expo.out',
            scrollTrigger: { trigger: el, start: 'top 88%', once: true },
          }
        );
      });
    }, root);

    return () => ctx.revert();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
