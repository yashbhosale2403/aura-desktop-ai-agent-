import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { HOTKEY_COMBOS } from '../../data/auraContent';
import { gsap, prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import './HotkeysSection.css';

type K = { id: string; label?: string; w?: number; sub?: string };

const k = (id: string, w = 1, label?: string, sub?: string): K => ({ id, w, label, sub });
const letters = (s: string) => s.split('').map((c) => k(c));

const FROW: K[] = [k('Esc'), k('gap', 1), ...['F1', 'F2', 'F3', 'F4'].map((f) => k(f)), k('gap', 0.5), ...['F5', 'F6', 'F7', 'F8'].map((f) => k(f)), k('gap', 0.5), ...['F9', 'F10', 'F11', 'F12'].map((f) => k(f))];

const MAIN: K[][] = [
  [k('Backquote', 1, '`'), ...letters('1234567890'), k('Minus', 1, '-'), k('Equal', 1, '='), k('Backspace', 2, '⌫')],
  [k('Tab', 1.5), ...letters('QWERTYUIOP'), k('BracketL', 1, '['), k('BracketR', 1, ']'), k('Backslash', 1.5, '\\')],
  [k('Caps', 1.75), ...letters('ASDFGHJKL'), k('Semicolon', 1, ';'), k('Quote', 1, "'"), k('Enter', 2.25, 'Enter')],
  [k('ShiftL', 2.25, 'Shift'), ...letters('ZXCVBNM'), k('Comma', 1, ','), k('Period', 1, '.'), k('Slash', 1, '/'), k('ShiftR', 2.75, 'Shift')],
  [k('CtrlL', 1.5, 'Ctrl'), k('Win', 1.25, '⊞'), k('AltL', 1.25, 'Alt'), k('Space', 7, ''), k('AltR', 1.25, 'Alt'), k('Copilot', 1.25, '✦', 'F23'), k('CtrlR', 1.5, 'Ctrl')],
];

const NUMPAD: K[][] = [
  [k('NumLock', 1, 'Num'), k('NumSlash', 1, '/'), k('NumStar', 1, '*'), k('NumMinus', 1, '-')],
  [k('Num7', 1, '7'), k('Num8', 1, '8'), k('Num9', 1, '9'), k('NumPlus', 1, '+')],
  [k('Num4', 1, '4'), k('Num5', 1, '5'), k('Num6', 1, '6'), k('NumDot2', 1, '')],
  [k('Num1', 1, '1'), k('Num2', 1, '2'), k('Num3', 1, '3'), k('NumEnter', 1, '⏎')],
  [k('Num0', 2, '0'), k('NumDot', 1, '.'), k('NumBlank', 1, '')],
];

/** Every key AURA listens for, including the alternative push-to-talk keys. */
const BOUND = new Set(['F8', 'F9', 'Esc', 'NumSlash', 'Copilot', 'CtrlR', 'AltR', 'CtrlL', 'ShiftL', 'Space', 'T', 'H', 'R', 'S', 'Comma']);
const PTT = new Set(['F8', 'Copilot', 'NumSlash', 'CtrlR', 'AltR']);

const CODE_MAP: Record<string, string> = {
  Escape: 'Esc',
  Backquote: 'Backquote',
  Minus: 'Minus',
  Equal: 'Equal',
  Backspace: 'Backspace',
  Tab: 'Tab',
  BracketLeft: 'BracketL',
  BracketRight: 'BracketR',
  Backslash: 'Backslash',
  CapsLock: 'Caps',
  Semicolon: 'Semicolon',
  Quote: 'Quote',
  Enter: 'Enter',
  ShiftLeft: 'ShiftL',
  ShiftRight: 'ShiftR',
  Comma: 'Comma',
  Period: 'Period',
  Slash: 'Slash',
  ControlLeft: 'CtrlL',
  ControlRight: 'CtrlR',
  MetaLeft: 'Win',
  AltLeft: 'AltL',
  AltRight: 'AltR',
  Space: 'Space',
  F23: 'Copilot',
  NumLock: 'NumLock',
  NumpadDivide: 'NumSlash',
  NumpadMultiply: 'NumStar',
  NumpadSubtract: 'NumMinus',
  NumpadAdd: 'NumPlus',
  NumpadEnter: 'NumEnter',
  NumpadDecimal: 'NumDot',
};

const codeToId = (code: string) => {
  if (CODE_MAP[code]) return CODE_MAP[code];
  if (/^Key[A-Z]$/.test(code)) return code.slice(3);
  if (/^Digit\d$/.test(code)) return code.slice(5);
  if (/^Numpad\d$/.test(code)) return `Num${code.slice(6)}`;
  if (/^F\d{1,2}$/.test(code)) return code;
  return '';
};

const comboLabel = (id: string) => {
  const map: Record<string, string> = { CtrlL: 'Ctrl', ShiftL: 'Shift', Comma: ',', NumSlash: 'Num /', Space: 'Space' };
  return map[id] ?? id;
};

const Key: React.FC<{ def: K; pressed: Set<string>; col: number }> = ({ def, pressed, col }) => {
  if (def.id === 'gap') return <span className="key key--gap" style={{ '--w': def.w } as React.CSSProperties} />;
  const isPressed = pressed.has(def.id);
  const cls = ['key', BOUND.has(def.id) && 'is-bound', PTT.has(def.id) && 'is-ptt', isPressed && 'is-down', def.id === 'Num0' && 'key--wide']
    .filter(Boolean)
    .join(' ');
  return (
    <span className={cls} data-key={def.id} style={{ '--w': def.w ?? 1, '--c': col } as React.CSSProperties}>
      <span className="key__cap">
        {def.label ?? def.id}
        {def.sub && <small>{def.sub}</small>}
      </span>
    </span>
  );
};

export const HotkeysSection: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const [pressed, setPressed] = useState<Set<string>>(new Set());
  const [active, setActive] = useState(0);
  const touched = useRef(false);
  const activeRef = useRef(0);
  const timers = useRef<number[]>([]);
  const physical = useRef<Set<string>>(new Set());
  useReveal(rootRef);
  const inView = useInView(rootRef, '-20% 0px');

  const clearTimers = () => {
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = [];
  };

  const play = (i: number) => {
    clearTimers();
    activeRef.current = i;
    setActive(i);
    const keys = HOTKEY_COMBOS[i].keys;
    setPressed(new Set());
    keys.forEach((key, n) => {
      timers.current.push(
        window.setTimeout(() => setPressed((p) => new Set(p).add(key)), 140 + n * 150)
      );
    });
    timers.current.push(window.setTimeout(() => setPressed(new Set()), 140 + keys.length * 150 + 1000));
  };

  // Auto-cycle combos while visible and untouched
  useEffect(() => {
    if (!inView || touched.current || prefersReducedMotion()) return;
    play(activeRef.current);
    const id = window.setInterval(() => {
      if (touched.current) return;
      play((activeRef.current + 1) % HOTKEY_COMBOS.length);
    }, 3200);
    return () => {
      window.clearInterval(id);
      clearTimers();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inView]);

  // Mirror the visitor's physical keyboard while the section is on screen
  useEffect(() => {
    if (!inView) return;
    const sync = () => setPressed(new Set(physical.current));
    const down = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest('input, textarea, [contenteditable]')) return;
      const id = codeToId(e.code);
      if (!id) return;
      if (!touched.current) {
        touched.current = true;
        clearTimers();
      }
      physical.current.add(id);
      sync();
      const match = HOTKEY_COMBOS.findIndex(
        (c) => c.keys.length === physical.current.size && c.keys.every((x) => physical.current.has(x) || (x === 'CtrlL' && physical.current.has('CtrlR')))
      );
      if (match >= 0) {
        activeRef.current = match;
        setActive(match);
      }
    };
    const up = (e: KeyboardEvent) => {
      physical.current.delete(codeToId(e.code));
      sync();
    };
    const blur = () => {
      physical.current.clear();
      sync();
    };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    window.addEventListener('blur', blur);
    return () => {
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
      window.removeEventListener('blur', blur);
    };
  }, [inView]);

  useEffect(() => () => clearTimers(), []);

  // Keyboard tilts flat as it scrolls in
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        '.kb',
        { rotateX: 42, scale: 0.86, y: 60 },
        { rotateX: 12, scale: 1, y: 0, ease: 'none', scrollTrigger: { trigger: '.kb-wrap', start: 'top bottom', end: 'center 60%', scrub: 1 } }
      );
    }, root);
    return () => ctx.revert();
  }, []);

  const onPick = (i: number) => {
    touched.current = true;
    play(i);
  };

  const combo = HOTKEY_COMBOS[active];
  let col = 0;

  return (
    <section id="hotkeys" ref={rootRef} className="section hotkeys" data-glow="#3b82f6,#a259ff">
      <div className="container sec-head sec-head--center">
        <span className="eyebrow" data-reveal="fade">Global hotkeys</span>
        <SplitText className="h2" text={'Your keyboard,\n*supercharged.*'} />
        <p className="lead" data-reveal="up" data-delay="0.1">
          A 12 ms low-level hook works over any window, game or fullscreen app. Press keys on your own keyboard and
          watch them light up.
        </p>
      </div>

      <div className="container kb-wrap">
        <div className="kb" aria-hidden="true">
          <div className="kb__main">
            <div className="kb__row kb__row--f">
              {FROW.map((d, i) => (
                <Key key={`f${i}`} def={d} pressed={pressed} col={i} />
              ))}
            </div>
            {MAIN.map((row, r) => (
              <div key={r} className="kb__row">
                {row.map((d) => {
                  col += 1;
                  return <Key key={d.id} def={d} pressed={pressed} col={(col % 16) + r} />;
                })}
              </div>
            ))}
          </div>
          <div className="kb__num">
            <div className="kb__row kb__row--f kb__leds">
              <i className="is-on" />
              <i />
              <i />
            </div>
            {NUMPAD.map((row, r) => (
              <div key={r} className="kb__row">
                {row.map((d, i) =>
                  d.id === 'NumDot2' || d.id === 'NumBlank' ? (
                    <span key={d.id} className="key key--ghost" style={{ '--w': 1 } as React.CSSProperties} />
                  ) : (
                    <Key key={d.id} def={d} pressed={pressed} col={16 + i + r} />
                  )
                )}
              </div>
            ))}
          </div>
        </div>
        <div className="kb__legend mono">
          <span>
            <i className="dot dot--ptt" /> Push-to-talk keys
          </span>
          <span>
            <i className="dot dot--bound" /> AURA shortcuts
          </span>
        </div>
      </div>

      <div className="container combos">
        <div className="combos__now glass" key={combo.id}>
          <div className="combos__keys">
            {combo.keys.map((key, i) => (
              <React.Fragment key={key}>
                {i > 0 && <span className="combos__plus">+</span>}
                <span className="kbd combos__kbd">{comboLabel(key)}</span>
              </React.Fragment>
            ))}
          </div>
          <h3 className="combos__title">{combo.title}</h3>
          <p className="combos__desc">{combo.description}</p>
        </div>
        <div className="combos__list" data-reveal="up">
          {HOTKEY_COMBOS.map((c, i) => (
            <button key={c.id} type="button" className={`combos__item ${i === active ? 'is-active' : ''}`} onClick={() => onPick(i)}>
              <span className="mono">{c.keys.map(comboLabel).join(' + ')}</span>
              {c.title}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
};
