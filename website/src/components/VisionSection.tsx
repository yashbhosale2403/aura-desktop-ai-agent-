import React from 'react';
import { SplitHeading } from './SplitHeading';
import { PillButton } from './PillButton';
import './Sections.css';

interface VisionSectionProps {
  onNavigate: (target: string) => void;
}

export const VisionSection: React.FC<VisionSectionProps> = ({ onNavigate }) => {
  return (
    <section id="vision" className="band-elevated aura-section">
      <div className="aura-container">
        <div className="aura-story-top">
          <div>
            <span className="eyebrow">05 · PRIVACY &amp; CONTROLS</span>
            <SplitHeading
              as="h2"
              className="display-h2"
              lines={['Ambient When Idle.', 'Decisive On Demand.']}
            />
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', maxWidth: '430px' }}>
            <p className="aura-compact-lead">
              Strict zero-listen mic control, Windows DPAPI key vault, and one-click Quick Settings.
            </p>
            <div>
              <PillButton variant="outline" onClick={() => onNavigate('#cta')}>
                Clone &amp; Run on Windows
              </PillButton>
            </div>
          </div>
        </div>

        {/* Asymmetric Dual Capture Grid */}
        <div className="aura-story-gallery">
          <figure className="aura-story-fig aura-story-fig--wide">
            <div className="aura-story-frame">
              <img
                src="./assets/aura-dashboard-settings.webp"
                alt="AURA Main Window Quick Settings panel with background tray active indicator"
                loading="lazy"
              />
            </div>
            <figcaption className="legend-caption">
              Main Window Quick Settings — Wake Word, Noise Gate, Tray Mode &amp; Push-to-Talk toggles.
            </figcaption>
          </figure>

          <figure className="aura-story-fig aura-story-fig--offset">
            <div className="aura-story-frame">
              <img
                src="./assets/aura-settings.webp"
                alt="AURA Hardware Preferences and Strict Zero-Listen Idle policy configuration"
                loading="lazy"
              />
            </div>
            <figcaption className="legend-caption">
              Hardware &amp; Privacy Policies — Strict Zero-Listen Idle &amp; DPAPI Encrypted Vault.
            </figcaption>
          </figure>
        </div>
      </div>
    </section>
  );
};
