import { useCallback } from 'react';

/** Pointer handler that feeds --mx / --my to `.spot` cards (event-delegated). */
export function useSpotlight() {
  return useCallback((e: React.PointerEvent<HTMLElement>) => {
    const card = (e.target as HTMLElement).closest<HTMLElement>('.spot');
    if (!card) return;
    const r = card.getBoundingClientRect();
    card.style.setProperty('--mx', `${e.clientX - r.left}px`);
    card.style.setProperty('--my', `${e.clientY - r.top}px`);
  }, []);
}
