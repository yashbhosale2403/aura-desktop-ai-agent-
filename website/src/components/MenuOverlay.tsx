import React, { useEffect } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { GITHUB_REPO_URL, MENU_PREVIEWS, MENU_SECTIONS } from '../data/auraContent';

interface MenuOverlayProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (target: string) => void;
}

export const MenuOverlay: React.FC<MenuOverlayProps> = ({ open, onClose, onNavigate }) => {
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && open) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const handleLink = (id: string) => {
    onClose();
    onNavigate(`#${id}`);
  };

  return (
    <div
      className={`aura-menu-overlay ${open ? 'aura-menu-overlay--open' : ''}`}
      role="dialog"
      aria-modal={open}
      aria-label="Full Site Navigation"
    >
      <div className="aura-menu-col">
        <div>
          <span className="eyebrow" style={{ marginBottom: '1.5rem' }}>
            NAVIGATION
          </span>
          <nav aria-label="Primary chapters">
            <ul className="aura-menu-nav">
              {MENU_SECTIONS.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    className="aura-menu-link"
                    onClick={() => handleLink(item.id)}
                  >
                    <span>{item.label}</span>
                    <sup className="aura-menu-count">{item.count}</sup>
                  </button>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="aura-menu-footer-meta">
          <span>Windows 10 / 11 Desktop Agent + FastAPI Source</span>
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="link-sweep"
            style={{ width: 'fit-content', color: 'var(--ink-primary)' }}
          >
            GitHub Repository <ArrowUpRight size={13} style={{ display: 'inline' }} />
          </a>
        </div>
      </div>

      {MENU_PREVIEWS.map((preview) => (
        <div key={preview.title} className="aura-menu-col aura-menu-col--preview">
          <button
            type="button"
            className="aura-menu-preview-card"
            onClick={() => handleLink(preview.id)}
          >
            <div>
              <span className="eyebrow" style={{ marginBottom: '0.85rem' }}>
                {preview.eyebrow}
              </span>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
                <span className="display-h3">{preview.title}</span>
                <sup className="aura-menu-count">{preview.count}</sup>
              </div>
            </div>

            <div className="aura-menu-preview-frame">
              <img src={preview.image} alt={preview.title} loading="lazy" />
            </div>

            <p className="body-editorial" style={{ fontSize: '0.92rem' }}>
              {preview.caption}
            </p>
          </button>
        </div>
      ))}
    </div>
  );
};
