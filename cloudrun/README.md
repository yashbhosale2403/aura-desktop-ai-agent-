# AURA Web Workspace — Cloud Run prototype

This is a lightweight web companion for the existing Windows PySide6 desktop application. The desktop application is not itself hosted on Cloud Run.

## Features in this prototype

- Responsive web interface
- Text task input
- Optional screenshot and PDF/TXT/Markdown context upload
- Gemini multimodal/text analysis through the Google Gen AI SDK
- Health endpoint at `/healthz`
- API key read only from the server environment

This is an analysis prototype. It does not remotely control the user's Windows desktop or claim to execute desktop actions.

## Deploy to Google Cloud Run

Run these commands from the repository root after installing and authenticating the Google Cloud CLI:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
gcloud run deploy aura-web \
  --source cloudrun \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-secrets GEMINI_API_KEY=GEMINI_API_KEY:latest \
  --set-env-vars GEMINI_MODEL=gemini-2.5-flash
```

Before deployment, create a Secret Manager secret named `GEMINI_API_KEY` and add your Gemini API key:

```bash
printf '%s' 'YOUR_GEMINI_API_KEY' | gcloud secrets create GEMINI_API_KEY --data-file=-
```

If the secret already exists, add a new version instead:

```bash
printf '%s' 'YOUR_GEMINI_API_KEY' | gcloud secrets versions add GEMINI_API_KEY --data-file=-
```

Grant the Cloud Run service identity permission to access the secret:

```bash
PROJECT_NUMBER=$(gcloud projects describe YOUR_PROJECT_ID --format='value(projectNumber)')
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

The deployment command prints the HTTPS service URL. Open it and test a text prompt plus an image or PDF.

## Important

- Keep the Gemini key in Secret Manager. Never commit it to Git or put it in browser JavaScript.
- The public prototype has no user authentication or persistent user storage. Do not upload confidential or sensitive documents.
- For a production release, add authentication, request quotas, abuse protection, structured logging, and a privacy/retention policy.
- The existing desktop application and its Windows-specific dependencies remain separate.
