import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { prefersReducedMotion, WIPE_EASE } from '../utils/motion';
import './PreloaderIntro.css';

interface PreloaderIntroProps {
  onComplete?: () => void;
}

const BRAND_CHARS = ['A', 'U', 'R', 'A'] as const;

export const PreloaderIntro: React.FC<PreloaderIntroProps> = ({ onComplete }) => {
  const reducedMotionOnMount = prefersReducedMotion();
  const [isFinished, setIsFinished] = useState<boolean>(reducedMotionOnMount);
  const [isLifting, setIsLifting] = useState<boolean>(false);

  const rootRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const glowRef = useRef<HTMLDivElement>(null);
  const underlineRef = useRef<HTMLSpanElement>(null);
  const captionRef = useRef<HTMLSpanElement>(null);

  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;
  const hasCompletedRef = useRef(false);

  const notifyComplete = () => {
    if (hasCompletedRef.current) return;
    hasCompletedRef.current = true;
    onCompleteRef.current?.();
  };

  useEffect(() => {
    if (prefersReducedMotion()) {
      setIsFinished(true);
      notifyComplete();
      return;
    }

    const root = rootRef.current;
    if (!root) {
      setIsFinished(true);
      notifyComplete();
      return;
    }

    const ctx = gsap.context(() => {
      const chars = root.querySelectorAll<HTMLElement>('.aura-preloader__char');

      const tl = gsap.timeline({
        defaults: { overwrite: 'auto' },
        onComplete: () => {
          setIsFinished(true);
          notifyComplete();
        },
      });

      if (glowRef.current) {
        tl.to(
          glowRef.current,
          {
            opacity: 1,
            duration: 0.55,
            ease: 'power2.out',
          },
          0.04
        );
      }

      tl.to(
        chars,
        {
          y: 0,
          rotate: 0,
          opacity: 1,
          clipPath: 'inset(0 0 -14% 0)',
          duration: 0.62,
          stagger: 0.055,
          ease: WIPE_EASE,
        },
        0.06
      );

      if (underlineRef.current) {
        tl.to(
          underlineRef.current,
          {
            scaleX: 1,
            duration: 0.52,
            ease: 'expo.inOut',
          },
          0.26
        );
      }

      if (captionRef.current) {
        tl.to(
          captionRef.current,
          {
            y: 0,
            opacity: 1,
            duration: 0.42,
            ease: 'power3.out',
          },
          0.42
        );
      }

      // Brief editorial hold, then soft inner lift + expo.out curtain wipe
      if (stageRef.current) {
        tl.to(
          stageRef.current,
          {
            y: -28,
            opacity: 0,
            duration: 0.42,
            ease: 'power3.in',
          },
          '+=0.2'
        );
      }

      tl.to(
        root,
        {
          yPercent: -100,
          duration: 0.78,
          ease: WIPE_EASE,
          onStart: () => setIsLifting(true),
        },
        '-=0.22'
      );
    }, root);

    return () => {
      ctx.revert();
    };
  }, []);

  if (isFinished) {
    return null;
  }

  return (
    <div
      ref={rootRef}
      className={`aura-preloader${isLifting ? ' aura-preloader--lifting' : ''}`}
      aria-hidden="true"
    >
      <div ref={glowRef} className="aura-preloader__glow" />

      <div ref={stageRef} className="aura-preloader__stage">
        <div className="aura-preloader__wordmark-mask">
          <div className="aura-preloader__wordmark">
            {BRAND_CHARS.map((char, index) => (
              <span key={`${char}-${index}`} className="aura-preloader__char">
                {char}
              </span>
            ))}
          </div>
        </div>

        <div className="aura-preloader__underline-track">
          <span ref={underlineRef} className="aura-preloader__underline" />
        </div>

        <div className="aura-preloader__caption-mask">
          <span ref={captionRef} className="aura-preloader__caption">
            Desktop Intelligence
          </span>
        </div>
      </div>
    </div>
  );
};
