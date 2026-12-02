import React, { useState } from 'react';
import { ArrowUpRight, Check, Copy } from 'lucide-react';
import { GITHUB_RELEASES_URL, GITHUB_REPO_URL } from '../data/auraContent';
import { SplitHeading } from './SplitHeading';
import { PillButton } from './PillButton';
import './Sections.css';

interface CtaFooterSectionProps {
  onNavigate: (target: string) => void;
}

const CLONE_SNIPPET = `git clone https://github.com/yashbhosale2403/aura-desktop-ai-agent-.git
cd aura-desktop-ai-agent-
python -m venv .venv && .\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt && python main.py`;

export const CtaFooterSection: React.FC<CtaFooterSectionProps> = ({ onNavigate }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard?.writeText(CLONE_SNIPPET).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2200);
    });
  };

  return (
    <>
      <section id="cta" className="band-void aura-section aura-cta-band">
        <div className="aura-container">
          <div className="aura-cta-grid">
            <div>
              <span className="eyebrow">06 · GET STARTED ON WINDOWS</span>
              <SplitHeading
                as="h2"
                className="display-h2"
                highlightLastLine
                lines={['Own Your Desktop', 'Intelligence.']}
              />
              <p className="aura-compact-lead" style={{ marginTop: '1.1rem', maxWidth: '480px' }}>
                Run from Python 3.11+ on Windows 10/11 or deploy the stateless{' '}
                <span className="mono-tag">cloudrun/</span> FastAPI companion.
              </p>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.9rem', marginTop: '1.65rem' }}>
                <PillButton
                  variant="primary"
                  href={GITHUB_REPO_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Open GitHub Repository
                </PillButton>
                <PillButton
                  variant="outline"
                  href={GITHUB_RELEASES_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  View Releases
                </PillButton>
              </div>
            </div>

            <div className="aura-quickstart-card">
              <div className="aura-quickstart-card__head">
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  WINDOWS QUICK START (PYTHON 3.11+)
                </span>
                <button type="button" className="aura-copy-btn mono-tag" onClick={handleCopy}>
                  {copied ? <Check size={14} /> : <Copy size={14} />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
              <pre className="aura-quickstart-code mono-tag">
                <code>{CLONE_SNIPPET}</code>
              </pre>
              <div className="aura-quickstart-card__foot">
                <span style={{ color: 'var(--ink-muted)', fontSize: '0.82rem' }}>
                  MIT License · PySide6 + Win32
                </span>
                <span className="mono-tag" style={{ color: 'var(--ink-muted)', fontSize: '0.76rem' }}>
                  Secrets encrypted via Windows DPAPI
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <footer className="band-void aura-footer">
        <div className="aura-container">
          <div className="aura-footer__grid">
            <div className="aura-footer__col">
              <span className="eyebrow">SECTIONS</span>
              <ul className="aura-footer__links">
                <li>
                  <button type="button" className="link-sweep" onClick={() => onNavigate('#hero')}>
                    Introduction
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className="link-sweep"
                    onClick={() => onNavigate('#experience')}
                  >
                    Desktop Screens
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className="link-sweep"
                    onClick={() => onNavigate('#features')}
                  >
                    Feature Catalog
                  </button>
                </li>
              </ul>
            </div>

            <div className="aura-footer__col">
              <span className="eyebrow">ARCHITECTURE</span>
              <ul className="aura-footer__links">
                <li>
                  <button
                    type="button"
                    className="link-sweep"
                    onClick={() => onNavigate('#how-it-works')}
                  >
                    Voice Pipeline
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className="link-sweep"
                    onClick={() => onNavigate('#technology')}
                  >
                    Dual-Engine &amp; Cloud Run
                  </button>
                </li>
                <li>
                  <button type="button" className="link-sweep" onClick={() => onNavigate('#vision')}>
                    Privacy &amp; Controls
                  </button>
                </li>
              </ul>
            </div>

            <div className="aura-footer__col">
              <span className="eyebrow">OPEN SOURCE</span>
              <ul className="aura-footer__links">
                <li>
                  <a
                    href={GITHUB_REPO_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-sweep"
                  >
                    GitHub Repository <ArrowUpRight size={14} style={{ display: 'inline' }} />
                  </a>
                </li>
                <li>
                  <a
                    href={`${GITHUB_REPO_URL}/blob/main/SECURITY.md`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-sweep"
                  >
                    Security &amp; Zero-Listen Policy
                  </a>
                </li>
                <li>
                  <a
                    href={`${GITHUB_REPO_URL}/blob/main/LICENSE`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-sweep"
                  >
                    MIT License
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="aura-footer__wordmark-band" aria-hidden="true">
            <svg viewBox="0 0 1200 220" className="aura-footer__wordmark" role="presentation">
              <text
                x="50%"
                y="182"
                textAnchor="middle"
                fill="currentColor"
                fontFamily="Instrument Serif, Georgia, serif"
                fontSize="230"
                letterSpacing="-0.02em"
              >
                AURA
              </text>
            </svg>
          </div>

          <div className="aura-footer__bottom">
            <span>Windows 10 / 11 Desktop Agent</span>
            <span>Your Desktop. Your Context. Your AI.</span>
            <span>PySide6 · Gemini Live · Vulkan Qwen</span>
          </div>
        </div>
      </footer>
    </>
  );
};
