import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowRight, CornerDownLeft, Search } from 'lucide-react';
import { COMMAND_PALETTE_ITEMS } from '../data/auraContent';
import './Overlays.css';

interface CommandSearchOverlayProps {
  open: boolean;
  onClose: () => void;
  onNavigate: (target: string) => void;
}

/** Ctrl+K palette styled after AURA's Spotlight bar, with arrow-key navigation. */
export const CommandSearchOverlay: React.FC<CommandSearchOverlayProps> = ({ open, onClose, onNavigate }) => {
  const [query, setQuery] = useState('');
  const [cursor, setCursor] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return COMMAND_PALETTE_ITEMS;
    return COMMAND_PALETTE_ITEMS.filter((item) =>
      `${item.trigger} ${item.description} ${item.kind} ${item.environment}`.toLowerCase().includes(q)
    );
  }, [query]);

  useEffect(() => {
    if (open) {
      const t = window.setTimeout(() => inputRef.current?.focus(), 80);
      return () => window.clearTimeout(t);
    }
    setQuery('');
    setCursor(0);
  }, [open]);

  useEffect(() => setCursor(0), [query]);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${cursor}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [cursor]);

  const choose = (index: number) => {
    const item = results[index];
    if (!item) return;
    onClose();
    onNavigate(item.targetSection);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setCursor((c) => Math.min(results.length - 1, c + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setCursor((c) => Math.max(0, c - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      choose(cursor);
    } else if (e.key === 'Escape') {
      onClose();
    }
  };

  return (
    <div className={`palette ${open ? 'is-open' : ''}`} aria-hidden={!open}>
      <div className="palette__scrim" onClick={onClose} />
      <div className="palette__box" role="dialog" aria-modal={open} aria-label="AURA command and shortcut index" onKeyDown={onKeyDown}>
        <div className="palette__bar">
          <Search size={18} className="palette__icon" />
          <input
            ref={inputRef}
            className="palette__input"
            placeholder="Search @screen, F8, Spotlight, history…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Filter commands"
            tabIndex={open ? 0 : -1}
          />
          <span className="kbd">Esc</span>
        </div>
        <div ref={listRef} className="palette__list" role="listbox">
          {results.map((item, i) => (
            <button
              key={item.trigger}
              type="button"
              role="option"
              aria-selected={i === cursor}
              data-index={i}
              tabIndex={-1}
              className={`palette__item ${i === cursor ? 'is-active' : ''}`}
              onPointerMove={() => setCursor(i)}
              onClick={() => choose(i)}
            >
              <span className={`palette__kind palette__kind--${item.kind}`}>{item.kind}</span>
              <span className="palette__trigger">{item.trigger}</span>
              <span className="palette__desc">{item.description}</span>
              <ArrowRight size={15} className="palette__go" />
            </button>
          ))}
          {results.length === 0 && <p className="palette__empty">No match. Try @screen, F8 or history.</p>}
        </div>
        <div className="palette__foot mono">
          <span>
            <span className="kbd">↑</span> <span className="kbd">↓</span> navigate
          </span>
          <span>
            <span className="kbd">
              <CornerDownLeft size={12} />
            </span>{' '}
            jump to section
          </span>
        </div>
      </div>
    </div>
  );
};
