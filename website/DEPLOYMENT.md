# AURA Website — Build & Deployment Guide

This standalone editorial showcase website lives inside `website/` on branch `aura-website-redesign`, completely separate from the Windows PySide6 desktop runtime (`main.py`, `ai/`, `ui/`) and the FastAPI Cloud Companion (`cloudrun/`).

## Local Development & Production Verification

```powershell
cd website
npm install
npm run dev      # Local dev server (Vite)
npm run build    # Type-checks with tsc -b and outputs static bundle to website/dist/
npm run preview  # Serves website/dist/ locally on http://127.0.0.1:4173
```

## Deploying the Static Bundle (`website/dist/`)

Because `vite.config.ts` sets `base: './'`, `website/dist/` is portable to any static host without server configuration:

### 1. Cloudflare Pages / Vercel / Netlify
- **Root directory:** `website`
- **Build command:** `npm run build`
- **Output directory:** `dist`
- **Node version:** 20+ (verified on Node v24.14.1)

### 2. GitHub Pages
Upload or publish the built contents of `website/dist/` via a GitHub Actions workflow (`actions/upload-pages-artifact` pointing at `website/dist`) targeting branch `aura-website-redesign` or `main`.

> **Note:** Do not deploy this frontend to the retired Render backend or expose any Gemini API key in frontend environment variables—the showcase site is 100% client-side static assets.
