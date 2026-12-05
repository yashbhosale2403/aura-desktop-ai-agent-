import React, { useRef } from 'react';
import { ArrowUp, Download, Github } from 'lucide-react';
import { GITHUB_RELEASES_URL, GITHUB_REPO_URL, NAV_LINKS } from '../../data/auraContent';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import { Magnetic } from '../fx/Magnetic';
import './FinalCta.css';

interface FinalCtaProps {
  onNavigate: (target: string) => void;
}

export const FinalCta: React.FC<FinalCtaProps> = ({ onNavigate }) => {
  const rootRef = useRef<HTMLElement>(null);
  const wordRef = useRef<HTMLDivElement>(null);
  useReveal(rootRef);
  useInView(rootRef);

  const onMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = wordRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty('--x', `${((e.clientX - r.left) / r.width) * 100}%`);
    el.style.setProperty('--y', `${((e.clientY - r.top) / r.height) * 100}%`);
  };

  return (
    <section id="download" ref={rootRef} className="final" data-glow="#a259ff,#22d3ee">
      <div className="container final__cta">
        <span className="eyebrow" data-reveal="fade">Free &amp; open source</span>
        <SplitText className="h2 final__title" text={'Talk to your PC.\n*It talks back.*'} />
        <p className="lead" data-reveal="up" data-delay="0.1">
          One installer. No account. Works offline from the first launch, and plugs into Gemini whenever you add a key.
        </p>
        <div className="final__btns" data-reveal="up" data-delay="0.2">
          <Magnetic strength={0.5}>
            <a className="btn btn--primary final__dl" href={GITHUB_RELEASES_URL} target="_blank" rel="noopener noreferrer">
              <Download size={20} strokeWidth={2.2} /> Download for Windows
            </a>
          </Magnetic>
          <Magnetic>
            <a className="btn btn--ghost" href={GITHUB_REPO_URL} target="_blank" rel="noopener noreferrer">
              <Github size={18} /> Star on GitHub
            </a>
          </Magnetic>
        </div>
        <p className="final__req mono" data-reveal="fade" data-delay="0.3">
          Windows 10 / 11 · x64 · 8 GB RAM recommended · GPU optional
        </p>
      </div>

      <div ref={wordRef} className="final__word" onPointerMove={onMove} aria-hidden="true" data-reveal="up">
        <span className="final__word-base">AURA</span>
        <span className="final__word-glow">AURA</span>
      </div>

      <footer className="footer container">
        <div className="footer__brand">
          <span className="footer__logo">
            <img src="./assets/aura-icon.webp" alt="" width={28} height={28} /> AURA
          </span>
          <p className="muted">A native Windows AI agent that hears, sees and acts. Cloud or fully offline.</p>
        </div>
        <nav className="footer__col" aria-label="Footer">
          <span className="footer__k mono">Product</span>
          {NAV_LINKS.map((l) => (
            <button key={l.id} type="button" onClick={() => onNavigate(`#${l.id}`)}>
              {l.label}
            </button>
          ))}
        </nav>
        <div className="footer__col">
          <span className="footer__k mono">Project</span>
          <a href={GITHUB_REPO_URL} target="_blank" rel="noopener noreferrer">
            Source code
          </a>
          <a href={GITHUB_RELEASES_URL} target="_blank" rel="noopener noreferrer">
            Releases
          </a>
          <a href={`${GITHUB_REPO_URL}/issues`} target="_blank" rel="noopener noreferrer">
            Report an issue
          </a>
          <a href={`${GITHUB_REPO_URL}/blob/main/LICENSE`} target="_blank" rel="noopener noreferrer">
            MIT License
          </a>
        </div>
        <div className="footer__col">
          <span className="footer__k mono">Shortcuts</span>
          <span>
            <span className="kbd">F8</span> talk
          </span>
          <span>
            <span className="kbd">Ctrl</span> <span className="kbd">Shift</span> <span className="kbd">Space</span> Spotlight
          </span>
          <span>
            <span className="kbd">Ctrl</span> <span className="kbd">K</span> search this site
          </span>
        </div>
        <div className="footer__bottom">
          <span className="mono">© 2026 Yash Bhosale · MIT License</span>
          <button type="button" className="footer__top" onClick={() => onNavigate('#hero')}>
            Back to top <ArrowUp size={14} />
          </button>
        </div>
      </footer>
    </section>
  );
};
