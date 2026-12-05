import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import type { IslandState } from '../../data/auraContent';
import { prefersReducedMotion } from '../../utils/motion';

/* Ashima Arts 3D simplex noise (MIT) */
const NOISE = /* glsl */ `
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0);
  const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy));
  vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);
  vec3 l=1.0-g;
  vec3 i1=min(g.xyz,l.zxy);
  vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;
  vec3 x2=x0-i2+C.yyy;
  vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857;
  vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z);
  vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy;
  vec4 y=y_*ns.x+ns.yyyy;
  vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);
  vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0;
  vec4 s1=floor(b1)*2.0+1.0;
  vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;
  vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);
  vec3 p1=vec3(a0.zw,h.y);
  vec3 p2=vec3(a1.xy,h.z);
  vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);
  m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`;

const ORB_VERT = /* glsl */ `
uniform float uTime;
uniform float uAmp;
uniform float uFreq;
varying vec3 vNormal;
varying vec3 vView;
varying vec3 vPos;
varying float vNoise;
${NOISE}
void main(){
  float t = uTime;
  float n = snoise(normal * uFreq + vec3(t * 0.55, t * 0.35, t * 0.45));
  float n2 = snoise(normal * uFreq * 2.4 - vec3(t * 0.3)) * 0.35;
  vec3 p = position + normal * (n + n2) * uAmp;
  vNoise = n;
  vPos = p;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vView = normalize(-mv.xyz);
  vNormal = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * mv;
}`;

const ORB_FRAG = /* glsl */ `
uniform vec3 uC1;
uniform vec3 uC2;
uniform vec3 uC3;
uniform float uTime;
uniform float uGlow;
varying vec3 vNormal;
varying vec3 vView;
varying vec3 vPos;
varying float vNoise;
void main(){
  float fres = pow(1.0 - clamp(dot(vNormal, vView), 0.0, 1.0), 2.1);
  float band = 0.5 + 0.5 * sin(vNoise * 6.0 + vPos.y * 2.6 + uTime * 0.9);
  vec3 col = mix(uC1, uC2, smoothstep(-0.9, 0.9, vPos.y + vNoise * 0.7));
  col = mix(col, uC3, band * 0.38);
  vec3 color = col * 0.2 + col * band * 0.14;
  color += col * fres * 1.35 * uGlow;
  color += vec3(1.0) * pow(fres, 7.0) * 0.4;
  gl_FragColor = vec4(color, 1.0);
}`;

const HALO_VERT = /* glsl */ `
varying vec3 vNormal;
void main(){
  vNormal = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}`;

const HALO_FRAG = /* glsl */ `
uniform vec3 uColor;
uniform float uIntensity;
varying vec3 vNormal;
void main(){
  float i = pow(max(0.0, 0.66 - dot(vNormal, vec3(0.0, 0.0, 1.0))), 3.0) * uIntensity;
  gl_FragColor = vec4(uColor * i, i);
}`;

const POINTS_VERT = /* glsl */ `
uniform float uTime;
uniform float uPixel;
uniform float uSpread;
attribute vec3 aRand;
varying float vAlpha;
varying float vMix;
void main(){
  vec3 dir = normalize(position);
  float r = aRand.x * uSpread;
  float ang = uTime * (0.04 + aRand.z * 0.1) + aRand.y;
  float c = cos(ang);
  float s = sin(ang);
  vec3 p = vec3(dir.x * c - dir.z * s, dir.y, dir.x * s + dir.z * c) * r;
  p.y += sin(uTime * 0.6 + aRand.y * 6.0) * 0.08;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_PointSize = uPixel * (5.0 + aRand.z * 11.0) / -mv.z;
  vAlpha = 0.2 + 0.8 * fract(aRand.y * 7.13);
  vMix = dir.y * 0.5 + 0.5;
  gl_Position = projectionMatrix * mv;
}`;

const POINTS_FRAG = /* glsl */ `
uniform vec3 uC1;
uniform vec3 uC2;
varying float vAlpha;
varying float vMix;
void main(){
  vec2 uv = gl_PointCoord - 0.5;
  float d = length(uv);
  if (d > 0.5) discard;
  float a = smoothstep(0.5, 0.0, d);
  gl_FragColor = vec4(mix(uC1, uC2, vMix) * a * vAlpha, a * vAlpha);
}`;

interface StateTarget {
  amp: number;
  freq: number;
  speed: number;
  glow: number;
  spread: number;
  scale: number;
  spin: number;
  colors: [string, string, string];
}

const TARGETS: Record<IslandState, StateTarget> = {
  idle: { amp: 0.12, freq: 1.05, speed: 0.38, glow: 1, spread: 1, scale: 1, spin: 0.08, colors: ['#22d3ee', '#6c38f7', '#e860ac'] },
  listening: { amp: 0.3, freq: 1.4, speed: 0.95, glow: 1.25, spread: 1.12, scale: 1.08, spin: 0.16, colors: ['#ff9575', '#e860ac', '#ffaa8a'] },
  processing: { amp: 0.2, freq: 2.0, speed: 1.9, glow: 1.15, spread: 0.92, scale: 0.96, spin: 0.9, colors: ['#e860ac', '#a259ff', '#5122e5'] },
  speaking: { amp: 0.16, freq: 1.25, speed: 0.8, glow: 1.3, spread: 1.06, scale: 1.04, spin: 0.14, colors: ['#22d3ee', '#3b82f6', '#a259ff'] },
};

interface AuraOrbProps {
  state: IslandState;
  className?: string;
  /** 'side' shifts the orb right on wide screens and up on portrait screens. */
  layout?: 'center' | 'side';
}

export const AuraOrb: React.FC<AuraOrbProps> = ({ state, className = '', layout = 'center' }) => {
  const hostRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef<IslandState>(state);
  stateRef.current = state;

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'high-performance' });
    } catch {
      host.classList.add('orb--fallback');
      return;
    }

    const reduced = prefersReducedMotion();
    const small = window.innerWidth < 760;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, small ? 1.5 : 1.75));
    renderer.setClearColor(0x000000, 0);
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
    camera.position.set(0, 0, 7.2);

    const world = new THREE.Group();
    scene.add(world);
    const rig = new THREE.Group();
    world.add(rig);

    const start = TARGETS.idle;
    const c1 = new THREE.Color(start.colors[0]);
    const c2 = new THREE.Color(start.colors[1]);
    const c3 = new THREE.Color(start.colors[2]);

    /* Orb */
    const orbGeo = new THREE.IcosahedronGeometry(1.3, small ? 28 : 56);
    const orbUniforms = {
      uTime: { value: 0 },
      uAmp: { value: start.amp },
      uFreq: { value: start.freq },
      uGlow: { value: start.glow },
      uC1: { value: c1.clone() },
      uC2: { value: c2.clone() },
      uC3: { value: c3.clone() },
    };
    const orbMat = new THREE.ShaderMaterial({ vertexShader: ORB_VERT, fragmentShader: ORB_FRAG, uniforms: orbUniforms });
    const orb = new THREE.Mesh(orbGeo, orbMat);
    rig.add(orb);

    /* Halo */
    const haloGeo = new THREE.SphereGeometry(1.3, 48, 48);
    const haloUniforms = { uColor: { value: c2.clone() }, uIntensity: { value: 0.85 } };
    const haloMat = new THREE.ShaderMaterial({
      vertexShader: HALO_VERT,
      fragmentShader: HALO_FRAG,
      uniforms: haloUniforms,
      side: THREE.BackSide,
      blending: THREE.AdditiveBlending,
      transparent: true,
      depthWrite: false,
    });
    const halo = new THREE.Mesh(haloGeo, haloMat);
    halo.scale.setScalar(1.3);
    rig.add(halo);

    /* Particle field */
    const COUNT = small ? 900 : 2400;
    const positions = new Float32Array(COUNT * 3);
    const rand = new Float32Array(COUNT * 3);
    for (let i = 0; i < COUNT; i++) {
      const u = Math.random() * 2 - 1;
      const th = Math.random() * Math.PI * 2;
      const s = Math.sqrt(1 - u * u);
      positions[i * 3] = s * Math.cos(th);
      positions[i * 3 + 1] = u * 0.75;
      positions[i * 3 + 2] = s * Math.sin(th);
      rand[i * 3] = 1.75 + Math.pow(Math.random(), 1.6) * 2.4;
      rand[i * 3 + 1] = Math.random() * Math.PI * 2;
      rand[i * 3 + 2] = Math.random();
    }
    const ptsGeo = new THREE.BufferGeometry();
    ptsGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    ptsGeo.setAttribute('aRand', new THREE.BufferAttribute(rand, 3));
    const ptsUniforms = {
      uTime: { value: 0 },
      uPixel: { value: renderer.getPixelRatio() * 6 },
      uSpread: { value: 1 },
      uC1: { value: c1.clone() },
      uC2: { value: c3.clone() },
    };
    const ptsMat = new THREE.ShaderMaterial({
      vertexShader: POINTS_VERT,
      fragmentShader: POINTS_FRAG,
      uniforms: ptsUniforms,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const points = new THREE.Points(ptsGeo, ptsMat);
    world.add(points);

    /* Orbit rings */
    const ringGeo = new THREE.TorusGeometry(2.05, 0.0045, 8, 220);
    const ringMatA = new THREE.MeshBasicMaterial({ color: c1.clone(), transparent: true, opacity: 0.5, blending: THREE.AdditiveBlending, depthWrite: false });
    const ringMatB = new THREE.MeshBasicMaterial({ color: c3.clone(), transparent: true, opacity: 0.32, blending: THREE.AdditiveBlending, depthWrite: false });
    const ringA = new THREE.Mesh(ringGeo, ringMatA);
    const ringB = new THREE.Mesh(ringGeo, ringMatB);
    ringA.rotation.set(1.2, 0.2, 0);
    ringB.rotation.set(1.9, -0.5, 0.4);
    ringB.scale.setScalar(1.14);
    rig.add(ringA, ringB);

    /* Sizing */
    const resize = () => {
      const w = host.clientWidth || 1;
      const h = host.clientHeight || 1;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      const aspect = w / h;
      // Keep the orb comfortably inside narrow portrait viewports
      camera.position.z = aspect < 0.8 ? 10.5 : layout === 'side' ? 10.4 : 8.8;
      camera.updateProjectionMatrix();
      const halfH = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.position.z;
      const halfW = halfH * aspect;
      if (layout === 'side' && aspect > 1.15) {
        world.position.set(halfW * 0.47, halfH * 0.03, 0);
      } else if (layout === 'side') {
        world.position.set(0, halfH * 0.36, 0);
      } else {
        world.position.set(0, 0, 0);
      }
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(host);

    /* Pointer parallax */
    const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
    const onPointer = (e: PointerEvent) => {
      pointer.tx = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.ty = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener('pointermove', onPointer, { passive: true });

    /* Visibility gating */
    let visible = true;
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible && !raf && !reduced) loop();
    });
    io.observe(host);

    const tmp = new THREE.Color();
    const clock = new THREE.Clock();
    let time = 0;
    let raf = 0;
    let spin = 0;
    let speed = TARGETS.idle.speed;

    const approach = (cur: number, target: number, k: number) => cur + (target - cur) * k;

    const render = (dt: number) => {
      const target = TARGETS[stateRef.current];
      const k = 1 - Math.exp(-dt * 3.2);
      speed = approach(speed, target.speed, k);
      time += dt * speed;

      let amp = target.amp;
      if (stateRef.current === 'speaking') {
        const env = (Math.sin(time * 9.5) * 0.5 + 0.5) * (Math.sin(time * 2.7) * 0.5 + 0.5);
        amp += env * 0.24;
      } else if (stateRef.current === 'listening') {
        amp += (Math.sin(time * 6.0) * 0.5 + 0.5) * 0.08;
      }

      orbUniforms.uTime.value = time;
      orbUniforms.uAmp.value = approach(orbUniforms.uAmp.value, amp, stateRef.current === 'speaking' ? 0.35 : k);
      orbUniforms.uFreq.value = approach(orbUniforms.uFreq.value, target.freq, k);
      orbUniforms.uGlow.value = approach(orbUniforms.uGlow.value, target.glow, k);
      orbUniforms.uC1.value.lerp(tmp.set(target.colors[0]), k);
      orbUniforms.uC2.value.lerp(tmp.set(target.colors[1]), k);
      orbUniforms.uC3.value.lerp(tmp.set(target.colors[2]), k);
      haloUniforms.uColor.value.lerp(tmp.set(target.colors[1]), k);
      ptsUniforms.uC1.value.lerp(tmp.set(target.colors[0]), k);
      ptsUniforms.uC2.value.lerp(tmp.set(target.colors[2]), k);
      ringMatA.color.lerp(tmp.set(target.colors[0]), k);
      ringMatB.color.lerp(tmp.set(target.colors[2]), k);

      ptsUniforms.uTime.value += dt * (0.6 + target.speed * 0.6);
      ptsUniforms.uSpread.value = approach(ptsUniforms.uSpread.value, target.spread, k);

      const s = approach(rig.scale.x, target.scale, k);
      rig.scale.setScalar(s);

      spin = approach(spin, target.spin, k);
      pointer.x = approach(pointer.x, pointer.tx, 1 - Math.exp(-dt * 2.5));
      pointer.y = approach(pointer.y, pointer.ty, 1 - Math.exp(-dt * 2.5));

      orb.rotation.y += dt * spin;
      orb.rotation.x = pointer.y * 0.35;
      rig.rotation.y = pointer.x * 0.45;
      rig.rotation.x = pointer.y * 0.2;
      ringA.rotation.z += dt * (0.18 + spin * 0.6);
      ringB.rotation.z -= dt * (0.12 + spin * 0.5);
      points.rotation.y = pointer.x * 0.2;
      points.rotation.x = pointer.y * 0.12;

      renderer.render(scene, camera);
    };

    const loop = () => {
      const dt = Math.min(clock.getDelta(), 0.05);
      if (!visible || document.hidden) {
        raf = 0;
        return;
      }
      render(dt);
      raf = requestAnimationFrame(loop);
    };

    if (reduced) {
      render(0.016);
    } else {
      loop();
    }

    const onVis = () => {
      if (!document.hidden && visible && !raf && !reduced) {
        clock.getDelta();
        loop();
      }
    };
    document.addEventListener('visibilitychange', onVis);

    return () => {
      cancelAnimationFrame(raf);
      raf = 0;
      io.disconnect();
      ro.disconnect();
      window.removeEventListener('pointermove', onPointer);
      document.removeEventListener('visibilitychange', onVis);
      [orbGeo, haloGeo, ptsGeo, ringGeo].forEach((g) => g.dispose());
      [orbMat, haloMat, ptsMat, ringMatA, ringMatB].forEach((m) => m.dispose());
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [layout]);

  return <div ref={hostRef} className={`orb ${className}`} aria-hidden="true" />;
};
