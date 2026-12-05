import React, { useRef, useState } from 'react';
import { Database, EyeOff, KeyRound, MicOff, ShieldCheck, ServerCog } from 'lucide-react';
import { SECURITY_BADGES } from '../../data/auraContent';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { useSpotlight } from '../../hooks/useSpotlight';
import { SplitText } from '../fx/SplitText';
import './SecuritySection.css';

const ICONS = [KeyRound, MicOff, EyeOff, Database, ServerCog];

/** Rotating vault rings around a shield; each badge lights its own ring. */
export const SecuritySection: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const [hot, setHot] = useState<number | null>(null);
  useReveal(rootRef);
  useInView(rootRef);
  const onSpot = useSpotlight();

  return (
    <section id="security" ref={rootRef} className="section security" data-glow="#3ddc97,#22d3ee">
      <div className="container security__grid">
        <div className="security__copy">
          <span className="eyebrow" data-reveal="fade">Privacy by design</span>
          <SplitText className="h2" text={'Private\n*by default.*'} />
          <p className="lead" data-reveal="up" data-delay="0.1">
            The mic is closed until you press a key. Keys are sealed in the Windows vault. Logs scrub themselves. Your
            memory lives in a local database, not someone else’s cloud.
          </p>
          <div className="security__status" data-reveal="up" data-delay="0.2">
            <span className="led" /> Mic: closed
            <span className="security__sep" />
            <span className="led led--green" /> Vault: sealed
          </div>
        </div>

        <div className="vault" data-reveal="scale" aria-hidden="true">
          <svg viewBox="0 0 500 500" className="vault__svg">
            <defs>
              <linearGradient id="vaultGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stopColor="#22d3ee" />
                <stop offset="0.5" stopColor="#a259ff" />
                <stop offset="1" stopColor="#3ddc97" />
              </linearGradient>
            </defs>
            {[220, 184, 148, 112, 78].map((r, i) => (
              <g key={r} className={`vault__ring vault__ring--${i} ${hot === i ? 'is-hot' : ''}`}>
                <circle cx="250" cy="250" r={r} className="vault__track" />
                <circle
                  cx="250"
                  cy="250"
                  r={r}
                  className="vault__dash"
                  strokeDasharray={`${(r * Math.PI * 2) / (10 + i * 4)} ${(r * Math.PI * 2) / (24 + i * 6)}`}
                />
                <circle cx={250 + r} cy="250" r="4" className="vault__node" />
              </g>
            ))}
          </svg>
          <div className="vault__core">
            <ShieldCheck size={44} strokeWidth={1.6} />
            <span className="mono">DPAPI</span>
          </div>
        </div>
      </div>

      <div className="container security__badges" onPointerMove={onSpot}>
        {SECURITY_BADGES.map((b, i) => {
          const Icon = ICONS[i];
          return (
            <article
              key={b.id}
              className="sbadge glass spot"
              data-reveal="up"
              data-delay={i * 0.07}
              onPointerEnter={() => setHot(i)}
              onPointerLeave={() => setHot(null)}
            >
              <span className="sbadge__icon">
                <Icon size={20} />
              </span>
              <span className="sbadge__mech mono">{b.mechanism}</span>
              <h3 className="sbadge__title">{b.title}</h3>
              <p className="sbadge__sum">{b.summary}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
};
