# Google Cloud Run Deployment Guide

Recommended region: **`asia-south1` (Mumbai)**

---

## 1. Prerequisites Verification

Before deploying, verify on your workstation:

1. **Google Cloud CLI (`gcloud`):** Install from <https://cloud.google.com/sdk/docs/install>
2. **Docker Desktop** *(optional for local container run; Cloud Build builds remotely without local Docker)*
3. **Google Cloud Project** with **Billing enabled**
4. **Gemini API Key** ready to store inside Google Secret Manager

Run:

```powershell
gcloud --version
gcloud auth login
gcloud config set project YOUR_GCP_PROJECT_ID
```

---

## 2. Create Secrets in Google Secret Manager

Never embed secrets in `Dockerfile`, `cloudbuild.yaml`, `.env`, or Git commits.

```powershell
# 1. Store your Gemini API key cleanly in Secret Manager
"YOUR_GEMINI_API_KEY" | gcloud secrets create aura-gemini-api-key --data-file=- --replication-policy="automatic"

# 2. Store a strong workspace access token (recommended to prevent anonymous quota abuse)
$Token = [Convert]::ToBase64String((1..24 | ForEach-Object { Get-Random -Maximum 256 }))
$Token | gcloud secrets create aura-access-token --data-file=- --replication-policy="automatic"
Write-Host "Save this access token securely for logging into your web workspace: $Token"
```

Grant Cloud Run's runtime service account permission to read the secrets:

```powershell
$ProjectNumber = (gcloud projects describe YOUR_GCP_PROJECT_ID --format="value(projectNumber)")
$RuntimeSA = "$ProjectNumber-compute@developer.gserviceaccount.com"

gcloud secrets add-iam-policy-binding aura-gemini-api-key `
  --member="serviceAccount:$RuntimeSA" `
  --role="roles/secretmanager.secretAccessor"

gcloud secrets add-iam-policy-binding aura-access-token `
  --member="serviceAccount:$RuntimeSA" `
  --role="roles/secretmanager.secretAccessor"
```

---

## 3. Deploy Using One Script or Cloud Build

### Option A: PowerShell One-Command Deploy

```powershell
.\cloudrun\deploy.ps1 -ProjectId YOUR_GCP_PROJECT_ID -Region asia-south1
```

### Option B: Cloud Build Trigger / Manual Submit

```powershell
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create aura-cloud --repository-format=docker --location=asia-south1
gcloud builds submit --config cloudrun/cloudbuild.yaml .
```

Retrieve the live HTTPS URL:

```powershell
gcloud run services describe aura-cloud-workspace --region asia-south1 --format "value(status.url)"
```

---

## 4. Local Docker Verification Commands

Once Docker Desktop is installed:

```powershell
docker build -f cloudrun/Dockerfile -t aura-cloud:local .
docker run --rm -p 8080:8080 -e PORT=8080 -e AURA_ENV=development -e ALLOW_UNAUTHENTICATED_DEMO=true -e GEMINI_API_KEY=YOUR_KEY aura-cloud:local
```

Then verify <http://localhost:8080/healthz> and <http://localhost:8080/>.

---

## 5. Environment Variable Reference

| Variable | Default | Required | Description |
| :--- | :--- | :--- | :--- |
| `PORT` | `8080` | Yes (Cloud Run injects) | HTTP port bound on `0.0.0.0` |
| `AURA_ENV` | `production` | Recommended | `production` enforces strict access checks & hides Swagger docs |
| `GEMINI_API_KEY` | `""` | Yes | Injected from Secret Manager (`aura-gemini-api-key:latest`) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | No | Primary Gemini model (`404` auto-fallback included) |
| `GEMINI_MAX_OUTPUT_TOKENS` | `1400` | No | Output token cap to prevent runaway billing |
| `AURA_ACCESS_TOKEN` | `""` | Recommended | Workspace passphrase (`X-AURA-Token` / Bearer) |
| `ALLOW_UNAUTHENTICATED_DEMO` | `false` | Only if public | Allows unauthenticated demo when no access token set |
| `RATE_LIMIT_PER_MINUTE` | `20` | No | Per-IP sliding-window cap on AI routes |
| `TRUSTED_PROXY_HOPS` | `1` | No | How many proxies append the client IP to `X-Forwarded-For` (Cloud Run alone = 1, behind an extra load balancer = 2). The IP is read that many entries from the right, so callers can't fake it |
| `DAILY_AI_REQUEST_CAP` | `400` | No | Instance-wide daily cap against abuse |
| `MAX_IMAGE_BYTES` | `5242880` | No | Max screenshot upload size (5 MB) |
| `MAX_DOCUMENT_BYTES` | `10485760` | No | Max document upload size (10 MB) |
| `ALLOWED_ORIGINS` | `""` | No | Comma-separated CORS origins |
