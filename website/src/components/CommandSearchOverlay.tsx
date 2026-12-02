import React, { useEffect, useMemo, useRef, useState } from 'react';
import { X, ArrowRight } from 'lucide-react';
import { COMMAND_PALETTE_ITEMS } from '../data/auraContent';

interface CommandSearchOverlayProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (target: string) => void;
}

export const CommandSearchOverlay: React.FC<CommandSearchOverlayProps> = ({
  open,
  onClose,
  onNavigate,
}) => {
  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 60);
    } else {
      setQuery('');
    }
  }, [open]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (open) onClose();
        else inputRef.current?.focus();
      } else if (e.key === 'Escape' && open) {
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return COMMAND_PALETTE_ITEMS;
    return COMMAND_PALETTE_ITEMS.filter(
      (item) =>
        item.trigger.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.kind.toLowerCase().includes(q)
    );
  }, [query]);

  return (
    <div
      className={`aura-command-overlay ${open ? 'aura-command-overlay--open' : ''}`}
      role="dialog"
      aria-modal={open}
      aria-label="AURA Command and Shortcut Index"
    >
      <div className="aura-container">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: '2.5rem',
          }}
        >
          <span className="eyebrow">AURA COMMAND &amp; SHORTCUT INDEX</span>
          <button
            type="button"
            className="aura-burger aura-burger--open"
            onClick={onClose}
            aria-label="Close command index"
          >
            <X size={18} strokeWidth={1.75} />
          </button>
        </div>

        <input
          ref={inputRef}
          id="aura-command-search"
          name="command-query"
          type="text"
          className="aura-command-input"
          placeholder="Search @screen, @note, @doc, F8, Spotlight..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Filter AURA commands and shortcuts"
        />

        <div className="aura-command-results">
          {filtered.map((item) => (
            <button
              key={item.trigger}
              type="button"
              className="aura-command-item"
              onClick={() => {
                onClose();
                onNavigate(item.targetSection);
              }}
            >
              <div>
                <span className="mono-tag" style={{ color: 'var(--violet-soft)' }}>
                  {item.trigger}
                </span>
                <div style={{ fontSize: '0.75rem', color: 'var(--ink-muted)', marginTop: 2 }}>
                  {item.kind} · {item.environment}
                </div>
              </div>
              <span style={{ color: 'var(--ink-secondary)', fontSize: '0.94rem' }}>
                {item.description}
              </span>
              <ArrowRight size={16} strokeWidth={1.6} aria-hidden="true" />
            </button>
          ))}
          {filtered.length === 0 && (
            <p style={{ padding: '1.5rem 0', color: 'var(--ink-muted)' }}>
              No matching commands found. Try <span className="mono-tag">@screen</span>,{' '}
              <span className="mono-tag">Spotlight</span>, or <span className="mono-tag">F8</span>.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};
