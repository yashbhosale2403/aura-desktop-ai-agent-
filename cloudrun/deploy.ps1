<#
.SYNOPSIS
Deploy AURA Cloud Workspace to Google Cloud Run (asia-south1 / Mumbai) using Cloud Build & Secret Manager.
Run from repository root after installing Google Cloud CLI and setting your billing-enabled project.
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "asia-south1",
    [string]$ServiceName = "aura-cloud-workspace",
    [string]$RepoName = "aura-cloud",
    [string]$GeminiSecretName = "aura-gemini-api-key",
    [string]$AccessTokenSecretName = "aura-access-token"
)

$ErrorActionPreference = "Stop"

Write-Host "1. Enabling required Google Cloud APIs..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project $ProjectId

Write-Host "2. Ensuring Artifact Registry repository '$RepoName' in '$Region'..."
gcloud artifacts repositories describe $RepoName --location $Region --project $ProjectId 2>$null
if ($LASTEXITCODE -ne 0) {
    gcloud artifacts repositories create $RepoName --repository-format=docker --location=$Region --description="AURA Cloud Workspace containers" --project $ProjectId
}

Write-Host "3. Building & pushing container via Cloud Build..."
$ImageUri = "$Region-docker.pkg.dev/$ProjectId/${RepoName}/${ServiceName}:latest"
gcloud builds submit --tag $ImageUri --file cloudrun/Dockerfile --project $ProjectId .

Write-Host "4. Deploying to Cloud Run ($Region)..."
gcloud run deploy $ServiceName `
    --image $ImageUri `
    --region $Region `
    --platform managed `
    --port 8080 `
    --memory 512Mi `
    --cpu 1 `
    --min-instances 0 `
    --max-instances 3 `
    --timeout 60 `
    --set-env-vars "AURA_ENV=production,GEMINI_MODEL=gemini-3.5-flash-lite,RATE_LIMIT_PER_MINUTE=20,DAILY_AI_REQUEST_CAP=400" `
    --set-secrets "GEMINI_API_KEY=${GeminiSecretName}:latest,AURA_ACCESS_TOKEN=${AccessTokenSecretName}:latest" `
    --allow-unauthenticated `
    --project $ProjectId

Write-Host "5. Retrieving live Cloud Run HTTPS URL..."
gcloud run services describe $ServiceName --region $Region --project $ProjectId --format "value(status.url)"
