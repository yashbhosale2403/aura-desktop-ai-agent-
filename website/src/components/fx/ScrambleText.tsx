import React, { useEffect, useRef } from 'react';
import { prefersReducedMotion } from '../../utils/motion';

const GLYPHS = '!<>-_\\/[]{}—=+*^?#AURA01';

interface ScrambleTextProps {
  text: string;
  className?: string;
  /** Change this to replay the scramble. */
  trigger?: unknown;
  speed?: number;
}

/** Decodes text through random glyphs whenever `text` or `trigger` changes. */
export const ScrambleText: React.FC<ScrambleTextProps> = ({ text, className = '', trigger, speed = 1 }) => {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (prefersReducedMotion()) {
      el.textContent = text;
      return;
    }
    let frame = 0;
    let raf = 0;
    const total = Math.max(18, text.length * 1.4) / speed;
    const tick = () => {
      frame += 1;
      const progress = frame / total;
      let out = '';
      for (let i = 0; i < text.length; i++) {
        if (text[i] === ' ') out += ' ';
        else if (i / text.length < progress) out += text[i];
        else out += GLYPHS[Math.floor(Math.random() * GLYPHS.length)];
      }
      el.textContent = out;
      if (progress < 1) raf = requestAnimationFrame(tick);
      else el.textContent = text;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [text, trigger, speed]);

  return (
    <span ref={ref} className={className} aria-label={text}>
      {text}
    </span>
  );
};
