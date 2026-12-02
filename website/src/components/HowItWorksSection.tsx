import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { WORKFLOW_STAGES } from '../data/auraContent';
import { SplitHeading } from './SplitHeading';
import { prefersReducedMotion } from '../utils/motion';
import './Sections.css';

export const HowItWorksSection: React.FC = () => {
  const [selectedStep, setSelectedStep] = useState(0);
  const sectionRef = useRef<HTMLElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = sectionRef.current;
    const bar = progressRef.current;
    if (!el || !bar || prefersReducedMotion()) return;

    const ctx = gsap.context(() => {
      gsap.fromTo(
        bar,
        { scaleX: 0.15 },
        {
          scaleX: 1,
          ease: 'none',
          scrollTrigger: {
            trigger: el,
            start: 'top 65%',
            end: 'bottom 65%',
            scrub: 0.6,
          },
        }
      );

      ScrollTrigger.create({
        trigger: el,
        start: 'top 60%',
        end: 'bottom 60%',
        onUpdate: (self) => {
          const idx = Math.min(3, Math.floor(self.progress * 4));
          setSelectedStep(idx);
        },
      });
    }, el);

    return () => ctx.revert();
  }, []);

  const activeStage = WORKFLOW_STAGES[selectedStep];

  return (
    <section id="how-it-works" ref={sectionRef} className="band-elevated aura-section">
      <div className="aura-container">
        <div className="aura-workflow-top">
          <div>
            <span className="eyebrow">03 · VOICE &amp; CONTEXT PIPELINE</span>
            <SplitHeading
              as="h2"
              className="display-h2"
              lines={['Listen. See.', 'Think. Act.']}
            />
          </div>
          <p className="aura-compact-lead" style={{ maxWidth: '420px' }}>
            Deterministic four-stage desktop execution with zero background eavesdropping.
          </p>
        </div>

        {/* Continuous Scroll-Driven Pipeline Rail */}
        <div className="aura-pipeline-rail" aria-hidden="true">
          <div ref={progressRef} className="aura-pipeline-rail__fill" />
        </div>

        <div className="aura-pipeline-steps" role="tablist" aria-label="AURA Four Stage Pipeline">
          {WORKFLOW_STAGES.map((stage, i) => {
            const isActive = i === selectedStep;
            return (
              <button
                key={stage.step}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`aura-pipeline-card ${isActive ? 'aura-pipeline-card--active' : ''}`}
                onClick={() => setSelectedStep(i)}
              >
                <div className="aura-pipeline-card__head">
                  <span className="mono-tag aura-pipeline-card__num">{stage.step}</span>
                  <span className="aura-pipeline-card__dot" />
                </div>
                <h3 className="display-h3" style={{ marginTop: '0.65rem' }}>
                  {stage.title}
                </h3>
                <p style={{ color: 'var(--ink-muted)', fontSize: '0.84rem', marginTop: '0.35rem' }}>
                  {stage.eyebrow}
                </p>
              </button>
            );
          })}
        </div>

        {/* Active Stage Architecture Readout */}
        <div className="aura-pipeline-detail">
          <div className="aura-pipeline-detail__left">
            <span className="eyebrow">
              STAGE {activeStage.step} · {activeStage.eyebrow}
            </span>
            <p className="body-editorial" style={{ marginTop: '1rem', fontSize: '1.12rem' }}>
              {activeStage.summary}
            </p>
            <div className="aura-pipeline-note mono-tag">
              <span style={{ color: 'var(--cyan-telemetry)' }}>●</span> {activeStage.accentNote}
            </div>
          </div>

          <div className="aura-pipeline-detail__right">
            <div className="mono-tag" style={{ color: 'var(--ink-muted)', marginBottom: '0.9rem' }}>
              RUNTIME MODULES · {activeStage.runtimeLabel}
            </div>
            <ul className="aura-module-list">
              {activeStage.modules.map((mod) => (
                <li key={mod}>
                  <span className="aura-module-bullet" />
                  <span>{mod}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
};
