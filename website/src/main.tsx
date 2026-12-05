import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './styles/tokens.css';
import './styles/global.css';
import { prefersReducedMotion } from './utils/motion';
import App from './App';

if (!prefersReducedMotion()) document.documentElement.classList.add('motion-ok');

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
