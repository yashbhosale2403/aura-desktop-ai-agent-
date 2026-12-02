import React, { useEffect, useRef } from 'react';
import gsap from 'gsap';
import { ArrowDown, ArrowUpRight } from 'lucide-react';
import { HeroWaterfallCanvas } from './HeroWaterfallCanvas';
import { SplitHeading } from './SplitHeading';
import { PillButton } from './PillButton';
import { GITHUB_REPO_URL, SHOWCASE_METRICS } from '../data/auraContent';
import { prefersReducedMotion } from '../utils/motion';
import './HeroSection.css';

interface HeroSectionProps {
  onNavigate: (target: string) => void;
  ready?: boolean;
}

export const HeroSection: React.FC<HeroSectionProps> = ({ onNavigate, ready = true }) => {
  const ringRef = useRef<SVGCircleElement>(null);
  const arrowRef = useRef<HTMLSpanElement>(null);
  const fadeGroupRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      if (!ready) {
        if (fadeGroupRef.current) {
          gsap.set(fadeGroupRef.current.children, { opacity: 0, y: 14 });
        }
        return;
      }

      if (ringRef.current) {
        const radius = 26;
        const circumference = 2 * Math.PI * radius;
        gsap.set(ringRef.current, {
          strokeDasharray: circumference,
          strokeDashoffset: circumference,
        });
        gsap.to(ringRef.current, {
          strokeDashoffset: 0,
          duration: 0.75,
          delay: 0.08,
          ease: 'power4.out',
        });
      }

      if (arrowRef.current) {
        gsap.to(arrowRef.current, {
          y: 4,
          duration: 0.8,
          repeat: 4,
          yoyo: true,
          delay: 0.45,
          ease: 'sine.inOut',
        });
      }

      if (fadeGroupRef.current) {
        gsap.fromTo(
          fadeGroupRef.current.children,
          { opacity: 0, y: 12 },
          {
            opacity: 1,
            y: 0,
            duration: 0.45,
            stagger: 0.06,
            delay: 0.04,
            ease: 'power2.out',
          }
        );
      }
    });

    return () => ctx.revert();
  }, [ready]);

  return (
    <section id="hero" className="aura-hero">
      <HeroWaterfallCanvas />
      <div className="aura-hero__vignette" aria-hidden="true" />
      <div className="aura-hero__glow" aria-hidden="true" />

      <div className="aura-container aura-hero__content">
        <span className="eyebrow">AURA · WINDOWS 10 / 11 DESKTOP AGENT</span>

        <SplitHeading
          as="h1"
          className="display-hero"
          immediate
          active={ready}
          delay={0}
          duration={0.45}
          stagger={0.055}
          highlightLastLine
          lines={['Your Desktop.', 'Your Context.', 'Your AI.']}
        />

        <div ref={fadeGroupRef} className="aura-hero__body">
          <p className="aura-hero__subtitle">
            Push-to-Talk voice, translucent Spotlight, WinRT screen vision, and offline Vulkan Qwen.
          </p>

          <div className="aura-hero__actions">
            <PillButton variant="primary" onClick={() => onNavigate('#features')}>
              Explore 67 Features
            </PillButton>
            <PillButton variant="outline" onClick={() => onNavigate('#experience')}>
              Inspect Desktop UI
            </PillButton>
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="aura-hero__repo link-sweep mono-tag"
            >
              GitHub Source <ArrowUpRight size={13} aria-hidden="true" />
            </a>
          </div>

          <div className="aura-hero__metrics" aria-label="AURA capability highlights">
            {SHOWCASE_METRICS.map((metric) => (
              <div key={metric.label} className="aura-hero__metric">
                <span className="aura-hero__metric-val">{metric.value}</span>
                <span className="aura-hero__metric-lbl mono-tag">{metric.label}</span>
              </div>
            ))}
          </div>
        </div>

        <button
          type="button"
          className="aura-scroll-ring"
          onClick={() => onNavigate('#experience')}
          aria-label="Scroll to Desktop Interfaces"
        >
          <svg className="ring-svg" viewBox="0 0 56 56" fill="none" aria-hidden="true">
            <circle cx="28" cy="28" r="26" stroke="rgba(235, 229, 255, 0.14)" strokeWidth="1" />
            <circle
              ref={ringRef}
              cx="28"
              cy="28"
              r="26"
              stroke="#a855f7"
              strokeWidth="1.25"
              strokeLinecap="round"
            />
          </svg>
          <span ref={arrowRef} style={{ display: 'inline-flex' }}>
            <ArrowDown size={17} strokeWidth={1.6} />
          </span>
        </button>
      </div>
    </section>
  );
};
