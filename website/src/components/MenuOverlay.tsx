import React, { useEffect } from 'react';
import { ArrowUpRight } from 'lucide-react';
import { GITHUB_REPO_URL, NAV_LINKS } from '../data/auraContent';
import './Overlays.css';

interface MenuOverlayProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (target: string) => void;
}

export const MenuOverlay: React.FC<MenuOverlayProps> = ({ open, onClose, onNavigate }) => {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && open) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const links = [...NAV_LINKS, { id: 'hotkeys', label: 'Hotkeys' }, { id: 'download', label: 'Download' }];

  return (
    <div className={`menu ${open ? 'is-open' : ''}`} role="dialog" aria-modal={open} aria-label="Site navigation" aria-hidden={!open}>
      <div className="menu__bg" />
      <nav className="menu__nav" aria-label="Chapters">
        {links.map((link, i) => (
          <button
            key={link.id}
            type="button"
            className="menu__link"
            style={{ transitionDelay: open ? `${0.12 + i * 0.045}s` : '0s' }}
            tabIndex={open ? 0 : -1}
            onClick={() => {
              onClose();
              onNavigate(`#${link.id}`);
            }}
          >
            <span className="menu__idx mono">{String(i + 1).padStart(2, '0')}</span>
            <span className="menu__label">{link.label}</span>
          </button>
        ))}
      </nav>
      <div className="menu__foot mono">
        <span>Windows 10 / 11 · x64</span>
        <a href={GITHUB_REPO_URL} target="_blank" rel="noopener noreferrer" tabIndex={open ? 0 : -1}>
          GitHub <ArrowUpRight size={13} />
        </a>
      </div>
    </div>
  );
};
