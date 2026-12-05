import React, { useEffect, useRef, useState } from 'react';
import { Download, Search } from 'lucide-react';
import { GITHUB_RELEASES_URL, NAV_LINKS } from '../data/auraContent';
import { ScrollTrigger } from '../utils/motion';
import { Magnetic } from './fx/Magnetic';
import './Header.css';

interface HeaderProps {
  menuOpen: boolean;
  onToggleMenu: () => void;
  onOpenSearch: () => void;
  onNavigate: (target: string) => void;
}

export const Header: React.FC<HeaderProps> = ({ menuOpen, onToggleMenu, onOpenSearch, onNavigate }) => {
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [active, setActive] = useState<string>('');
  const navRef = useRef<HTMLElement>(null);
  const pillRef = useRef<HTMLSpanElement>(null);

  // Hide on scroll down, reveal on scroll up
  useEffect(() => {
    let lastY = window.scrollY;
    let ticking = false;
    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        const y = window.scrollY;
        setScrolled(y > 30);
        if (y > 200 && y > lastY + 6) setHidden(true);
        else if (y < lastY - 6 || y <= 200) setHidden(false);
        lastY = y;
        ticking = false;
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Track which chapter is on screen
  useEffect(() => {
    const triggers = NAV_LINKS.map((link) => {
      const el = document.getElementById(link.id);
      if (!el) return null;
      return ScrollTrigger.create({
        trigger: el,
        start: 'top 45%',
        end: 'bottom 45%',
        onToggle: (self) => {
          if (self.isActive) setActive(link.id);
        },
      });
    });
    const onTop = ScrollTrigger.create({
      trigger: document.body,
      start: 'top top',
      end: '+=500',
      onEnter: () => setActive(''),
      onEnterBack: () => setActive(''),
    });
    return () => {
      triggers.forEach((t) => t?.kill());
      onTop.kill();
    };
  }, []);

  // Slide the highlight pill under the hovered / active link
  const movePill = (target: HTMLElement | null) => {
    const pill = pillRef.current;
    const nav = navRef.current;
    if (!pill || !nav) return;
    if (!target) {
      pill.style.opacity = '0';
      return;
    }
    const n = nav.getBoundingClientRect();
    const r = target.getBoundingClientRect();
    pill.style.opacity = '1';
    pill.style.width = `${r.width}px`;
    pill.style.transform = `translateX(${r.left - n.left}px)`;
  };

  useEffect(() => {
    const el = navRef.current?.querySelector<HTMLElement>(`[data-id="${active}"]`) ?? null;
    movePill(el);
  }, [active]);

  return (
    <header className={`hdr ${scrolled ? 'hdr--scrolled' : ''} ${hidden && !menuOpen ? 'hdr--hidden' : ''}`}>
      <div className="hdr__inner">
        <a
          href="#hero"
          className="hdr__brand"
          aria-label="AURA home"
          onClick={(e) => {
            e.preventDefault();
            onNavigate('#hero');
          }}
        >
          <span className="hdr__logo">
            <img src="./assets/aura-icon.webp" alt="" width={30} height={30} />
          </span>
          <span className="hdr__word">AURA</span>
        </a>

        <nav
          ref={navRef}
          className="hdr__nav"
          aria-label="Primary"
          onPointerLeave={() => movePill(navRef.current?.querySelector<HTMLElement>(`[data-id="${active}"]`) ?? null)}
        >
          <span ref={pillRef} className="hdr__pill" aria-hidden="true" />
          {NAV_LINKS.map((link) => (
            <a
              key={link.id}
              href={`#${link.id}`}
              data-id={link.id}
              className={`hdr__link ${active === link.id ? 'is-active' : ''}`}
              onPointerEnter={(e) => movePill(e.currentTarget)}
              onClick={(e) => {
                e.preventDefault();
                onNavigate(`#${link.id}`);
              }}
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="hdr__actions">
          <button type="button" className="hdr__search" onClick={onOpenSearch} aria-label="Open command index (Ctrl+K)">
            <Search size={15} strokeWidth={2} />
            <span className="hdr__kbd">Ctrl K</span>
          </button>
          <Magnetic strength={0.25} className="hdr__dl-wrap">
            <a className="btn btn--primary btn--sm hdr__dl" href={GITHUB_RELEASES_URL} target="_blank" rel="noopener noreferrer">
              <Download size={15} strokeWidth={2.2} />
              <span>Download</span>
            </a>
          </Magnetic>
          <button
            type="button"
            className={`hdr__burger ${menuOpen ? 'is-open' : ''}`}
            onClick={onToggleMenu}
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
          >
            <span />
            <span />
          </button>
        </div>
      </div>
    </header>
  );
};
