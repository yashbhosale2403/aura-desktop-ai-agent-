import { RefObject, useEffect, useState } from 'react';

/** Tracks whether an element is near the viewport and mirrors it to data-live for CSS pausing. */
export function useInView(ref: RefObject<HTMLElement>, rootMargin = '120px 0px') {
  const [inView, setInView] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        setInView(entry.isIntersecting);
        el.dataset.live = entry.isIntersecting ? 'true' : 'false';
      },
      { rootMargin }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [ref, rootMargin]);

  return inView;
}
