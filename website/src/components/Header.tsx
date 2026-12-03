import React, { useEffect, useState } from 'react';
import { Search, X } from 'lucide-react';
import './Header.css';

interface HeaderProps {
  menuOpen: boolean;
  onToggleMenu: () => void;
  onOpenSearch: () => void;
  onNavigate: (target: string) => void;
}

export const Header: React.FC<HeaderProps> = ({
  menuOpen,
  onToggleMenu,
  onOpenSearch,
  onNavigate,
}) => {
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    let lastY = window.scrollY;
    let ticking = false;

    const handleScroll = () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        const y = window.scrollY;
        setScrolled(y > 40);
        if (!menuOpen && y > 140 && y > lastY + 8) {
          setHidden(true);
        } else if (y < lastY - 6 || y <= 140) {
          setHidden(false);
        }
        lastY = y;
        ticking = false;
      });
    };

    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, [menuOpen]);

  return (
    <header
      className={`aura-header ${scrolled ? 'aura-header--scrolled' : ''} ${
        hidden && !menuOpen ? 'aura-header--hidden' : ''
      }`}
    >
      <div className="aura-container aura-header__inner">
        <a
          href="#hero"
          className="aura-brand"
          aria-label="AURA Home"
          onClick={(e) => {
            e.preventDefault();
            onNavigate('#hero');
          }}
        >
          <span className="aura-brand__mark">
            <img src="./assets/aura-icon.webp" alt="" width={28} height={28} />
          </span>
          <span>AURA</span>
        </a>

        <div className="aura-header__actions">
          <button
            type="button"
            className="aura-icon-btn"
            onClick={onOpenSearch}
            aria-label="Open command and shortcut index"
            title="Quick Command Explorer (Ctrl+K)"
          >
            <Search size={15} strokeWidth={1.8} />
            <span className="aura-icon-btn__label mono-tag">Ctrl+K</span>
          </button>

          <button
            type="button"
            className={`aura-burger ${menuOpen ? 'aura-burger--open' : ''}`}
            onClick={onToggleMenu}
            aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={menuOpen}
          >
            {menuOpen ? (
              <X size={18} strokeWidth={1.75} />
            ) : (
              <>
                <span className="aura-burger__line" />
                <span className="aura-burger__line" />
                <span className="aura-burger__line" />
              </>
            )}
          </button>
        </div>
      </div>
    </header>
  );
};
