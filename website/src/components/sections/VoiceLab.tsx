import React, { useEffect, useRef, useState } from 'react';
import { AudioLines, Bell, Gauge, Mic2, Sparkles, Volume2, Waves } from 'lucide-react';
import { VOICE_ROSTER } from '../../data/auraContent';
import { prefersReducedMotion } from '../../utils/motion';
import { useReveal } from '../../hooks/useReveal';
import { useInView } from '../../hooks/useInView';
import { SplitText } from '../fx/SplitText';
import './VoiceLab.css';

const SPEEDS = [0.8, 1, 1.25, 1.5];
const CHIME_ICONS = [Sparkles, Waves, Bell, AudioLines, Volume2];
const BARS = 132;
const COLORS = ['#22d3ee', '#6c8cff', '#a259ff', '#e860ac', '#ffaa8a', '#22d3ee'];

type Ctx = { ctx: AudioContext; out: GainNode; analyser: AnalyserNode };

/** Small WebAudio synth that recreates AURA's five earcon styles. */
function playChime(a: Ctx, which: number, speed: number) {
  const { ctx, out } = a;
  const t0 = ctx.currentTime + 0.02;
  const k = 1 / speed;
  const tone = (freq: number, start: number, dur: number, type: OscillatorType = 'sine', gain = 0.22) => {
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = type;
    o.frequency.value = freq;
    const s = t0 + start * k;
    const d = dur * k;
    g.gain.setValueAtTime(0.0001, s);
    g.gain.exponentialRampToValueAtTime(gain, s + Math.min(0.012, d / 4));
    g.gain.exponentialRampToValueAtTime(0.0001, s + d);
    o.connect(g).connect(out);
    o.start(s);
    o.stop(s + d + 0.05);
  };
  switch (which) {
    case 0: // Subtle
      tone(880, 0, 0.22, 'sine', 0.16);
      tone(1320, 0.01, 0.16, 'sine', 0.05);
      break;
    case 1: // Pulse
      tone(660, 0, 0.09, 'triangle', 0.2);
      tone(990, 0.11, 0.12, 'triangle', 0.2);
      break;
    case 2: // Bell
      tone(1046.5, 0, 1.3, 'sine', 0.2);
      tone(1046.5 * 2.76, 0, 0.6, 'sine', 0.05);
      tone(1046.5 * 5.4, 0, 0.25, 'sine', 0.025);
      break;
    case 3: // Startup triad C-E-G
      tone(523.25, 0, 0.9, 'sine', 0.14);
      tone(659.25, 0.12, 0.8, 'sine', 0.13);
      tone(783.99, 0.24, 0.9, 'sine', 0.13);
      tone(1046.5, 0.36, 1.0, 'sine', 0.07);
      break;
    default: // Answer ready
      tone(783.99, 0, 0.18, 'sine', 0.18);
      tone(1046.5, 0.13, 0.5, 'sine', 0.18);
      break;
  }
}

export const VoiceLab: React.FC = () => {
  const rootRef = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const audio = useRef<Ctx | null>(null);
  const kick = useRef(0);
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = useState<number | null>(null);
  const inView = useInView(rootRef);
  useReveal(rootRef);

  const ensureAudio = () => {
    if (audio.current) return audio.current;
    const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AC) return null;
    const ctx = new AC();
    const out = ctx.createGain();
    out.gain.value = 0.9;
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    analyser.smoothingTimeConstant = 0.82;
    out.connect(analyser);
    analyser.connect(ctx.destination);
    audio.current = { ctx, out, analyser };
    return audio.current;
  };

  const onChime = (i: number) => {
    const a = ensureAudio();
    kick.current = 1;
    setPlaying(i);
    window.setTimeout(() => setPlaying((p) => (p === i ? null : p)), 1300 / speed);
    if (!a) return;
    if (a.ctx.state === 'suspended') void a.ctx.resume();
    playChime(a, i, speed);
  };

  useEffect(() => () => void audio.current?.ctx.close(), []);

  // Radial spectrum
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !inView) return;
    const g = canvas.getContext('2d');
    if (!g) return;
    const reduced = prefersReducedMotion();
    let raf = 0;
    let w = 0;
    let h = 0;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const resize = () => {
      const r = canvas.getBoundingClientRect();
      w = r.width;
      h = r.height;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    const grad = (ctx2: CanvasRenderingContext2D) => {
      const cg = typeof ctx2.createConicGradient === 'function' ? ctx2.createConicGradient(-Math.PI / 2, w / 2, h / 2) : null;
      if (!cg) return '#a259ff';
      COLORS.forEach((c, i) => cg.addColorStop(i / (COLORS.length - 1), c));
      return cg;
    };

    const data = new Uint8Array(256);
    const levels = new Float32Array(BARS);
    let t = 0;
    const draw = () => {
      t += 0.016;
      kick.current *= 0.965;
      const a = audio.current;
      if (a) a.analyser.getByteFrequencyData(data);
      g.clearRect(0, 0, w, h);
      const cx = w / 2;
      const cy = h / 2;
      const R = Math.min(w, h) * 0.27;
      const maxLen = Math.min(w, h) * 0.14;
      const stroke = grad(g);
      g.globalCompositeOperation = 'lighter';
      g.lineCap = 'round';
      g.lineWidth = Math.max(2, (Math.PI * 2 * R) / BARS - 2.2);
      g.strokeStyle = stroke;
      for (let i = 0; i < BARS; i++) {
        const half = i < BARS / 2 ? i : BARS - i;
        const bin = Math.floor((half / (BARS / 2)) * 90) + 2;
        const fft = a ? data[bin] / 255 : 0;
        const idle = 0.16 + 0.12 * Math.sin(t * 1.6 + i * 0.22) * Math.sin(t * 0.7 + i * 0.05) + 0.06 * Math.sin(t * 3.1 + i * 0.9);
        const target = Math.max(idle, fft * 1.15) + kick.current * 0.3 * Math.abs(Math.sin(i * 0.37 + t * 6));
        levels[i] += (target - levels[i]) * 0.22;
        const len = 4 + levels[i] * maxLen;
        const ang = (i / BARS) * Math.PI * 2 - Math.PI / 2;
        const cos = Math.cos(ang);
        const sin = Math.sin(ang);
        g.globalAlpha = 0.55 + Math.min(levels[i], 1) * 0.45;
        g.beginPath();
        g.moveTo(cx + cos * R, cy + sin * R);
        g.lineTo(cx + cos * (R + len), cy + sin * (R + len));
        g.stroke();
      }
      // inner breathing ring
      g.globalAlpha = 0.35 + kick.current * 0.4;
      g.lineWidth = 1.5;
      g.beginPath();
      g.arc(cx, cy, R - 10 - Math.sin(t * 2) * 3, 0, Math.PI * 2);
      g.stroke();
      g.globalAlpha = 1;
      g.globalCompositeOperation = 'source-over';
      if (!reduced) raf = requestAnimationFrame(draw);
    };
    draw();
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [inView]);

  const { gemini, piper, whisper, earcons } = VOICE_ROSTER;

  return (
    <section id="voice" ref={rootRef} className="section voice" data-glow="#e860ac,#22d3ee">
      <div className="container sec-head sec-head--split">
        <div>
          <span className="eyebrow" data-reveal="fade">Voice lab</span>
          <SplitText className="h2" text={'It listens close.\n*It speaks back.*'} />
        </div>
        <p className="lead" data-reveal="up" data-delay="0.1">
          Fifteen voices across cloud and offline, Whisper speech recognition on your GPU, and audio cues you can feel.
          Tap a chime to hear AURA’s earcons, synthesized live in your browser.
        </p>
      </div>

      <div className="container voice__grid">
        <div className="voice__stage" data-reveal="scale">
          <canvas ref={canvasRef} className="voice__canvas" aria-hidden="true" />
          <div className="voice__orbit" aria-hidden="true">
            {gemini.voices.map((v, i) => (
              <span key={v} className="voice__name" style={{ '--a': `${(i / gemini.voices.length) * 360}deg` } as React.CSSProperties}>
                <span>{v}</span>
              </span>
            ))}
          </div>
          <div className="voice__core">
            <span className="voice__core-k mono">{playing !== null ? 'Now playing' : 'Gemini Live'}</span>
            <strong>{playing !== null ? earcons.chimes[playing] : '11 voices'}</strong>
            <span className="voice__core-s mono">{playing !== null ? `${speed}× · SOLA` : '14 accent profiles'}</span>
          </div>
        </div>

        <div className="voice__panels">
          <div className="voice__card glass" data-reveal="up">
            <div className="voice__card-head">
              <span>
                <Bell size={16} /> {earcons.countLabel}
              </span>
            </div>
            <div className="chimes">
              {earcons.chimes.map((c, i) => {
                const Icon = CHIME_ICONS[i];
                return (
                  <button
                    key={c}
                    type="button"
                    className={`chime ${playing === i ? 'is-playing' : ''}`}
                    onClick={() => onChime(i)}
                    data-cursor="Play"
                  >
                    <Icon size={18} />
                    <span>{c}</span>
                  </button>
                );
              })}
            </div>
            <div className="speed">
              <span className="speed__k mono">
                <Gauge size={14} /> SOLA speed, pitch preserved
              </span>
              <div className="speed__pills" role="radiogroup" aria-label="Playback speed">
                {SPEEDS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    role="radio"
                    aria-checked={speed === s}
                    className={`speed__pill ${speed === s ? 'is-active' : ''}`}
                    onClick={() => setSpeed(s)}
                  >
                    {s}×
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="voice__card glass" data-reveal="up" data-delay="0.08">
            <div className="voice__card-head">
              <span>
                <Volume2 size={16} /> {piper.countLabel}
              </span>
            </div>
            <div className="piper">
              {piper.voices.map((v, i) => (
                <div key={v.name} className="piper__v" style={{ '--i': i } as React.CSSProperties}>
                  <span className="piper__wave" aria-hidden="true">
                    {Array.from({ length: 5 }).map((_, k) => (
                      <i key={k} />
                    ))}
                  </span>
                  <strong>{v.name}</strong>
                  <small>{v.style}</small>
                </div>
              ))}
            </div>
            <p className="voice__note muted">{piper.detail}</p>
          </div>

          <div className="voice__card glass" data-reveal="up" data-delay="0.16">
            <div className="voice__card-head">
              <span>
                <Mic2 size={16} /> {whisper.countLabel}
              </span>
            </div>
            <div className="whisper">
              {whisper.tiers.map((w, i) => (
                <span key={w} className="whisper__t mono" style={{ '--w': `${30 + i * 22}%` } as React.CSSProperties}>
                  <i />
                  {w}
                </span>
              ))}
            </div>
            <p className="voice__note muted">{whisper.detail}</p>
          </div>
        </div>
      </div>
    </section>
  );
};
