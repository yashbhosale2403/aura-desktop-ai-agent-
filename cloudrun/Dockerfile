FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    AURA_ENV=production

WORKDIR /app

# Install Linux-only runtime dependencies (no desktop Qt/GPU/Win32 libraries)
COPY cloudrun/requirements.txt /app/cloudrun/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/cloudrun/requirements.txt

# Copy only the Cloud Run web workspace package
COPY cloudrun /app/cloudrun

# Create dedicated non-root runtime user
RUN useradd --create-home --shell /bin/bash aurauser && chown -R aurauser:aurauser /app
USER aurauser

EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn cloudrun.app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --timeout-keep-alive 30"]
