import { useCallback, useEffect, useRef, useState } from 'react';
import Lenis from 'lenis';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { PreloaderIntro } from './components/PreloaderIntro';
import { Header } from './components/Header';
import { MenuOverlay } from './components/MenuOverlay';
import { CommandSearchOverlay } from './components/CommandSearchOverlay';
import { HeroSection } from './components/HeroSection';
import { ProductExperienceSection } from './components/ProductExperienceSection';
import { FeatureShowcaseSection } from './components/FeatureShowcaseSection';
import { HowItWorksSection } from './components/HowItWorksSection';
import { TechnologySection } from './components/TechnologySection';
import { VisionSection } from './components/VisionSection';
import { CtaFooterSection } from './components/CtaFooterSection';
import { prefersReducedMotion } from './utils/motion';

export function App() {
  const [introDone, setIntroDone] = useState(() => prefersReducedMotion());
  const [heroReady, setHeroReady] = useState(() => prefersReducedMotion());
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const lenisRef = useRef<Lenis | null>(null);

  // Start Hero entrance right as PreloaderIntro begins its curtain lift (~1.25s)
  useEffect(() => {
    if (heroReady) return;
    const timer = window.setTimeout(() => setHeroReady(true), 1250);
    return () => window.clearTimeout(timer);
  }, [heroReady]);

  useEffect(() => {
    if (prefersReducedMotion()) return;

    const lenis = new Lenis({
      duration: 1.15,
      smoothWheel: true,
      touchMultiplier: 1.4,
    });
    lenisRef.current = lenis;

    lenis.on('scroll', ScrollTrigger.update);

    const tick = (time: number) => {
      lenis.raf(time * 1000);
    };
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
      lenisRef.current = null;
    };
  }, []);

  // Lock body scrolling during preloader or full-viewport overlays
  useEffect(() => {
    if (!introDone || menuOpen || searchOpen) {
      lenisRef.current?.stop();
      document.documentElement.style.overflow = 'hidden';
    } else {
      lenisRef.current?.start();
      document.documentElement.style.overflow = '';
    }
  }, [introDone, menuOpen, searchOpen]);

  // Global Ctrl+K shortcut opens Command & Shortcut Explorer
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setMenuOpen(false);
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleNavigate = useCallback((target: string) => {
    setMenuOpen(false);
    setSearchOpen(false);
    document.documentElement.style.overflow = '';
    const id = target.startsWith('#') ? target.slice(1) : target;
    const node = document.getElementById(id);
    if (!node) return;

    window.requestAnimationFrame(() => {
      if (lenisRef.current) {
        lenisRef.current.start();
        lenisRef.current.scrollTo(node, { offset: -20 });
      } else {
        node.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
      }
    });
  }, []);

  return (
    <>
      <PreloaderIntro
        onComplete={() => {
          setHeroReady(true);
          setIntroDone(true);
        }}
      />

      <Header
        menuOpen={menuOpen}
        onToggleMenu={() => {
          setSearchOpen(false);
          setMenuOpen((prev) => !prev);
        }}
        onOpenSearch={() => {
          setMenuOpen(false);
          setSearchOpen(true);
        }}
        onNavigate={handleNavigate}
      />

      <MenuOverlay
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        onNavigate={handleNavigate}
      />

      <CommandSearchOverlay
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onNavigate={handleNavigate}
      />

      <main>
        <HeroSection onNavigate={handleNavigate} ready={heroReady} />
        <ProductExperienceSection />
        <FeatureShowcaseSection />
        <HowItWorksSection />
        <TechnologySection />
        <VisionSection onNavigate={handleNavigate} />
        <CtaFooterSection onNavigate={handleNavigate} />
      </main>
    </>
  );
}

export default App;
