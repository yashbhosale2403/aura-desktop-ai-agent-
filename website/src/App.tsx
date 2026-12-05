import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import Lenis from 'lenis';
import { gsap, ScrollTrigger, prefersReducedMotion } from './utils/motion';
import { Preloader } from './components/Preloader';
import { Header } from './components/Header';
import { MenuOverlay } from './components/MenuOverlay';
import { CommandSearchOverlay } from './components/CommandSearchOverlay';
import { CustomCursor } from './components/fx/CustomCursor';
import { HeroSection } from './components/sections/HeroSection';
import { MarqueeBand } from './components/sections/MarqueeBand';
import { CockpitSection } from './components/sections/CockpitSection';
import { StatsBand } from './components/sections/StatsBand';
import { PipelineSection } from './components/sections/PipelineSection';
import { SpotlightDemo } from './components/sections/SpotlightDemo';
import { EnginesSection } from './components/sections/EnginesSection';
import { FeatureCatalog } from './components/sections/FeatureCatalog';
import { VoiceLab } from './components/sections/VoiceLab';
import { HotkeysSection } from './components/sections/HotkeysSection';
import { ScreensStack } from './components/sections/ScreensStack';
import { SecuritySection } from './components/sections/SecuritySection';
import { CloudCompanion } from './components/sections/CloudCompanion';
import { FinalCta } from './components/sections/FinalCta';

export function App() {
  const [ready, setReady] = useState(() => prefersReducedMotion());
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const lenisRef = useRef<Lenis | null>(null);
  const progressRef = useRef<HTMLDivElement>(null);

  // Safety net: never leave the page locked behind the intro
  useEffect(() => {
    const t = window.setTimeout(() => setReady(true), 7000);
    return () => window.clearTimeout(t);
  }, []);

  // Smooth scrolling synced to GSAP's ticker
  useEffect(() => {
    if (prefersReducedMotion()) return;
    const lenis = new Lenis({ duration: 1.2, smoothWheel: true, touchMultiplier: 1.3 });
    lenisRef.current = lenis;
    lenis.on('scroll', ScrollTrigger.update);
    const tick = (time: number) => lenis.raf(time * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
      lenisRef.current = null;
    };
  }, []);

  // Lock scrolling behind the intro and full-screen overlays
  useEffect(() => {
    const locked = !ready || menuOpen || searchOpen;
    if (locked) {
      lenisRef.current?.stop();
      document.documentElement.style.overflow = 'hidden';
    } else {
      lenisRef.current?.start();
      document.documentElement.style.overflow = '';
    }
  }, [ready, menuOpen, searchOpen]);

  // Ctrl/Cmd + K opens the command index
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setMenuOpen(false);
        setSearchOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // Scroll progress bar + ambient colour that follows the active chapter
  useLayoutEffect(() => {
    if (prefersReducedMotion()) return;
    const ctx = gsap.context(() => {
      gsap.to(progressRef.current, {
        scaleX: 1,
        ease: 'none',
        scrollTrigger: { start: 0, end: 'max', scrub: 0.3 },
      });
      gsap.utils.toArray<HTMLElement>('[data-glow]').forEach((section) => {
        const [a, b] = (section.dataset.glow || '').split(',');
        ScrollTrigger.create({
          trigger: section,
          start: 'top 55%',
          end: 'bottom 55%',
          onToggle: (self) => {
            if (!self.isActive) return;
            document.documentElement.style.setProperty('--glow-a', a);
            document.documentElement.style.setProperty('--glow-b', b);
          },
        });
      });
    });
    // Fonts and images shift layout; recalc pinned sections once everything has loaded
    const refresh = () => ScrollTrigger.refresh();
    window.addEventListener('load', refresh);
    document.fonts?.ready.then(refresh).catch(() => undefined);
    // Content that grows or shrinks (feature filters, demo output) moves every trigger below it.
    // Re-measure when the page height changes on its own, but not for the change refresh itself makes.
    let knownHeight = document.body.scrollHeight;
    let timer = 0;
    const onRefresh = () => {
      knownHeight = document.body.scrollHeight;
    };
    ScrollTrigger.addEventListener('refresh', onRefresh);
    const ro = new ResizeObserver(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (Math.abs(document.body.scrollHeight - knownHeight) > 2) ScrollTrigger.refresh();
      }, 250);
    });
    ro.observe(document.body);
    return () => {
      window.removeEventListener('load', refresh);
      ScrollTrigger.removeEventListener('refresh', onRefresh);
      ro.disconnect();
      window.clearTimeout(timer);
      ctx.revert();
    };
  }, []);

  const handleNavigate = useCallback((target: string) => {
    setMenuOpen(false);
    setSearchOpen(false);
    document.documentElement.style.overflow = '';
    const node = document.getElementById(target.replace('#', ''));
    if (!node) return;
    requestAnimationFrame(() => {
      if (lenisRef.current) {
        lenisRef.current.start();
        lenisRef.current.scrollTo(node, { offset: target === '#hero' ? 0 : -10, duration: 1.6 });
      } else {
        node.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
      }
    });
  }, []);

  return (
    <>
      <Preloader onReveal={() => setReady(true)} />
      <CustomCursor />

      <div className="ambient" aria-hidden="true">
        <div className="ambient__blob ambient__blob--a" />
        <div className="ambient__blob ambient__blob--b" />
        <div className="ambient__grid" />
      </div>
      <div className="grain" aria-hidden="true" />
      <div ref={progressRef} className="scroll-progress" aria-hidden="true" />

      <Header
        menuOpen={menuOpen}
        onToggleMenu={() => {
          setSearchOpen(false);
          setMenuOpen((v) => !v);
        }}
        onOpenSearch={() => {
          setMenuOpen(false);
          setSearchOpen(true);
        }}
        onNavigate={handleNavigate}
      />
      <MenuOverlay open={menuOpen} onClose={() => setMenuOpen(false)} onNavigate={handleNavigate} />
      <CommandSearchOverlay open={searchOpen} onClose={() => setSearchOpen(false)} onNavigate={handleNavigate} />

      <main>
        <HeroSection ready={ready} onNavigate={handleNavigate} />
        <MarqueeBand />
        <CockpitSection />
        <StatsBand />
        <PipelineSection />
        <SpotlightDemo />
        <EnginesSection />
        <FeatureCatalog />
        <VoiceLab />
        <HotkeysSection />
        <ScreensStack />
        <SecuritySection />
        <CloudCompanion />
        <FinalCta onNavigate={handleNavigate} />
      </main>
    </>
  );
}

export default App;
