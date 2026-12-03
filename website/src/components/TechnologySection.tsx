import React, { useState } from 'react';
import { OFFLINE_TIERS, STACK_COMPARISON } from '../data/auraContent';
import { SplitHeading } from './SplitHeading';
import './Sections.css';

export const TechnologySection: React.FC = () => {
  const [selectedTier, setSelectedTier] = useState(OFFLINE_TIERS[0]);

  return (
    <section id="technology" className="band-void aura-section">
      <div className="aura-container">
        <div className="aura-tech-header">
          <div>
            <span className="eyebrow">04 · DUAL-ENGINE &amp; CLOUD RUN</span>
            <SplitHeading
              as="h2"
              className="display-h2"
              lines={['Dual-Engine Precision.', 'Clear Runtime Boundaries.']}
            />
          </div>
          <p className="aura-compact-lead" style={{ maxWidth: '440px' }}>
            Native Windows automation and Vulkan GGUF inference separated cleanly from the stateless
            Cloud Run web companion.
          </p>
        </div>

        {/* 6 Authentic Offline Qwen Model Tiers */}
        <div className="aura-tier-strip">
          <div className="aura-tier-strip__head">
            <span className="eyebrow">OFFLINE MODEL TIERS · WINDOWS VULKAN / CUDA</span>
            <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
              llama-cpp-python · Flash Attention · Piper ONNX
            </span>
          </div>

          <div className="aura-tier-buttons" role="tablist" aria-label="Offline Qwen Model Tiers">
            {OFFLINE_TIERS.map((tier) => (
              <button
                key={tier.id}
                type="button"
                role="tab"
                aria-selected={selectedTier.id === tier.id}
                className={`aura-tier-btn ${selectedTier.id === tier.id ? 'aura-tier-btn--active' : ''}`}
                onClick={() => setSelectedTier(tier)}
              >
                <div className="aura-tier-btn__top">
                  <span>{tier.profile}</span>
                  <span className="mono-tag aura-tier-btn__vram">{tier.vram}</span>
                </div>
                <span className="mono-tag">{tier.model}</span>
              </button>
            ))}
          </div>

          <div className="aura-tier-readout">
            <div>
              <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                SELECTED PROFILE
              </span>
              <div style={{ fontSize: '1.15rem', fontWeight: 500, marginTop: '0.2rem' }}>
                {selectedTier.profile} — {selectedTier.model} ({selectedTier.vram})
              </div>
            </div>
            <div>
              <span className="mono-tag" style={{ color: 'var(--ink-muted)' }}>
                RECOMMENDED WORKLOAD
              </span>
              <div style={{ color: 'var(--ink-secondary)', marginTop: '0.2rem' }}>
                {selectedTier.bestFor} · <span className="mono-tag">{selectedTier.contextNote}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Compact Native Windows vs FastAPI Cloud Run Summary */}
        <div className="aura-stack-grid">
          <div className="aura-stack-col">
            <div className="aura-stack-head">
              <span className="mono-tag aura-stack-badge aura-stack-badge--desktop">
                {STACK_COMPARISON.desktop.badge}
              </span>
              <h3 className="display-h3" style={{ marginTop: '0.75rem' }}>
                {STACK_COMPARISON.desktop.title}
              </h3>
              <p className="aura-compact-lead" style={{ marginTop: '0.35rem' }}>
                {STACK_COMPARISON.desktop.subtitle}
              </p>
            </div>

            <dl className="aura-spec-table">
              {STACK_COMPARISON.desktop.points.map((pt) => (
                <div key={pt.label} className="aura-spec-row">
                  <dt className="mono-tag">{pt.label}</dt>
                  <dd>{pt.value}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="aura-stack-col aura-stack-col--companion">
            <div className="aura-stack-head">
              <span className="mono-tag aura-stack-badge aura-stack-badge--cloud">
                {STACK_COMPARISON.companion.badge}
              </span>
              <h3 className="display-h3" style={{ marginTop: '0.75rem' }}>
                {STACK_COMPARISON.companion.title}
              </h3>
              <p className="aura-compact-lead" style={{ marginTop: '0.35rem' }}>
                {STACK_COMPARISON.companion.subtitle}
              </p>
            </div>

            <dl className="aura-spec-table">
              {STACK_COMPARISON.companion.points.map((pt) => (
                <div key={pt.label} className="aura-spec-row">
                  <dt className="mono-tag">{pt.label}</dt>
                  <dd>{pt.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </div>
    </section>
  );
};
