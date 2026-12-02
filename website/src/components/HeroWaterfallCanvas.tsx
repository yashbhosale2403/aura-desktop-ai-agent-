import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { prefersReducedMotion } from '../utils/motion';

interface CardSpec {
  eyebrow: string;
  title: string;
  accent: string;
  kind: 'wave' | 'spotlight' | 'vision' | 'memory' | 'engine' | 'macro';
}

const COLUMN_DATA: CardSpec[][] = [
  [
    { eyebrow: 'VOICE STREAM', title: 'Zero-Listen Idle', accent: '#38bdf8', kind: 'wave' },
    { eyebrow: 'SPOTLIGHT', title: 'Ctrl + Shift + Space', accent: '#a855f7', kind: 'spotlight' },
    { eyebrow: 'LOCAL GPU', title: 'Qwen3-4B · Vulkan', accent: '#c49bff', kind: 'engine' },
  ],
  [
    { eyebrow: 'SCREEN VISION', title: 'WinRT OCR · 1280px', accent: '#8b5cf6', kind: 'vision' },
    { eyebrow: 'CLOUD DUPLEX', title: 'Gemini Live Audio', accent: '#38bdf8', kind: 'wave' },
    { eyebrow: 'SQLITE FTS5', title: 'Topic Memory Recall', accent: '#a855f7', kind: 'memory' },
  ],
  [
    { eyebrow: 'OS TOOLS (16)', title: 'replace_selection', accent: '#c49bff', kind: 'macro' },
    { eyebrow: 'NEURAL TTS', title: 'Piper ONNX Offline', accent: '#38bdf8', kind: 'wave' },
    { eyebrow: 'SECURITY', title: 'DPAPI Encrypted Key', accent: '#8b5cf6', kind: 'spotlight' },
  ],
];

function createEditorialPlateTexture(spec: CardSpec): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 440;
  canvas.height = 540;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    // Deep obsidian card field
    const bg = ctx.createLinearGradient(0, 0, 440, 540);
    bg.addColorStop(0, '#120f1e');
    bg.addColorStop(1, '#09080f');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 440, 540);

    // Subtle radial ambient glow
    const radial = ctx.createRadialGradient(220, 220, 10, 220, 220, 230);
    radial.addColorStop(0, `${spec.accent}24`);
    radial.addColorStop(1, 'transparent');
    ctx.fillStyle = radial;
    ctx.fillRect(0, 0, 440, 540);

    // Hairline architectural frame
    ctx.strokeStyle = 'rgba(235, 229, 255, 0.16)';
    ctx.lineWidth = 2;
    ctx.strokeRect(14, 14, 412, 512);

    // Eyebrow
    ctx.fillStyle = spec.accent;
    ctx.font = '600 16px "Plus Jakarta Sans", sans-serif';
    ctx.fillText(spec.eyebrow, 42, 66);

    // Subtle divider line
    ctx.strokeStyle = 'rgba(235, 229, 255, 0.1)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(42, 86);
    ctx.lineTo(398, 86);
    ctx.stroke();

    // Central product-art geometry
    ctx.save();
    if (spec.kind === 'wave') {
      const bars = 26;
      for (let i = 0; i < bars; i++) {
        const bx = 56 + i * 12.8;
        const dist = Math.abs(i - bars / 2) / (bars / 2);
        const h = (1 - dist * 0.72) * (50 + ((i * 37) % 68));
        ctx.fillStyle = i < bars / 2 ? '#38bdf878' : '#a855f788';
        ctx.fillRect(bx, 255 - h / 2, 5, h);
      }
    } else if (spec.kind === 'spotlight') {
      ctx.strokeStyle = '#a855f766';
      ctx.lineWidth = 2;
      ctx.strokeRect(48, 178, 344, 58);
      ctx.fillStyle = '#c49bff';
      ctx.font = '500 20px "JetBrains Mono", monospace';
      ctx.fillText('@screen  summarize build', 68, 214);
      ctx.fillStyle = 'rgba(185, 177, 212, 0.45)';
      ctx.fillRect(48, 260, 290, 8);
      ctx.fillRect(48, 282, 220, 8);
    } else if (spec.kind === 'vision') {
      ctx.strokeStyle = '#8b5cf680';
      ctx.lineWidth = 2;
      ctx.strokeRect(64, 160, 312, 180);
      ctx.strokeStyle = '#38bdf890';
      ctx.beginPath();
      ctx.moveTo(64, 195);
      ctx.lineTo(100, 195);
      ctx.moveTo(220, 225);
      ctx.arc(220, 250, 42, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      for (let r = 0; r < 3; r++) {
        ctx.strokeStyle = `rgba(196, 155, 255, ${0.42 - r * 0.1})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(220, 250, 48 + r * 32, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.fillStyle = spec.accent;
      ctx.beginPath();
      ctx.arc(220, 250, 8, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    // Title near bottom
    ctx.fillStyle = '#f5f2ff';
    ctx.font = '400 32px Georgia, serif';
    ctx.fillText(spec.title, 42, 466);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export const HeroWaterfallCanvas: React.FC = () => {
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'high-performance' });
    } catch {
      return;
    }

    const reduced = prefersReducedMotion();
    const width = host.clientWidth || window.innerWidth;
    const height = host.clientHeight || window.innerHeight;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height);
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 50);
    camera.position.z = 7.4;

    const cardGeom = new THREE.PlaneGeometry(1.75, 2.15);
    const textures: THREE.CanvasTexture[] = [];
    const materials: THREE.MeshBasicMaterial[] = [];

    const colGroups: { group: THREE.Group; meshes: THREE.Mesh[]; speed: number }[] = [];
    const speeds = [0.42, 0.56, 0.46];

    COLUMN_DATA.forEach((cards, colIdx) => {
      const group = new THREE.Group();
      const meshes: THREE.Mesh[] = [];
      // Duplicate cards inside each column for seamless endless wrap
      const stacked = [...cards, ...cards];

      stacked.forEach((spec, idx) => {
        const tex = createEditorialPlateTexture(spec);
        textures.push(tex);
        const mat = new THREE.MeshBasicMaterial({
          map: tex,
          transparent: true,
          opacity: colIdx === 1 ? 0.28 : 0.34,
        });
        materials.push(mat);

        const mesh = new THREE.Mesh(cardGeom, mat);
        mesh.position.y = idx * 2.65 - 6.6;
        mesh.position.z = colIdx === 1 ? -0.9 : -0.3;
        group.add(mesh);
        meshes.push(mesh);
      });

      scene.add(group);
      colGroups.push({ group, meshes, speed: speeds[colIdx] });
    });

    const layoutColumns = () => {
      const w = host.clientWidth || window.innerWidth;
      const h = host.clientHeight || window.innerHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer?.setSize(w, h);

      if (w <= 640) {
        colGroups[0].group.visible = true;
        colGroups[0].group.position.x = 0;
        colGroups[1].group.visible = false;
        colGroups[2].group.visible = false;
      } else if (w <= 960) {
        colGroups[0].group.visible = true;
        colGroups[1].group.visible = true;
        colGroups[2].group.visible = false;
        colGroups[0].group.position.x = -1.95;
        colGroups[1].group.position.x = 1.95;
      } else {
        colGroups.forEach((col, i) => {
          col.group.visible = true;
          col.group.position.x = (i - 1) * 2.95;
        });
      }
    };

    layoutColumns();
    window.addEventListener('resize', layoutColumns);

    let lastScrollY = window.scrollY;
    let velocityBoost = 1;
    let rafId = 0;
    const clock = new THREE.Clock();

    const renderFrame = () => {
      const delta = Math.min(clock.getDelta(), 0.05);
      const currScroll = window.scrollY;
      const scrollDiff = Math.abs(currScroll - lastScrollY);
      lastScrollY = currScroll;
      const targetBoost = Math.min(2.6, 1 + scrollDiff * 0.045);
      velocityBoost += (targetBoost - velocityBoost) * 0.08;

      if (!reduced) {
        const span = 2.65 * 6;
        colGroups.forEach((col) => {
          if (!col.group.visible) return;
          col.meshes.forEach((mesh) => {
            mesh.position.y += col.speed * velocityBoost * delta;
            if (mesh.position.y > span * 0.52) {
              mesh.position.y -= span;
            }
          });
        });
      }

      renderer?.render(scene, camera);
      if (!reduced) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    renderFrame();

    return () => {
      window.removeEventListener('resize', layoutColumns);
      if (rafId) window.cancelAnimationFrame(rafId);
      cardGeom.dispose();
      textures.forEach((t) => t.dispose());
      materials.forEach((m) => m.dispose());
      renderer?.dispose();
      if (renderer?.domElement.parentNode === host) {
        host.removeChild(renderer.domElement);
      }
    };
  }, []);

  return <div ref={hostRef} className="aura-hero__canvas" aria-hidden="true" />;
};
