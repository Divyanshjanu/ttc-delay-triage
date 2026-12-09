# Python version is set by lock_requirements.py to match the machine the model was trained on.
ARG PY_VERSION=3.14
FROM python:${PY_VERSION}-slim
# Version shown by /health, so you can see which image is running (and that a rollback worked).
# Build with:  docker build --build-arg APP_VERSION=v1.1 -t ttc-triage:v1.1 .
ARG APP_VERSION=dev
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_DIR=/app/artifacts APP_VERSION=${APP_VERSION}
LABEL org.opencontainers.image.version=${APP_VERSION}
WORKDIR /app
COPY requirements*.txt ./
RUN if [ -f requirements-lock.txt ]; then pip install --no-cache-dir -r requirements-lock.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi
# Code, page, route names, the replay snapshot (if saved) and the trained model (if present). See .dockerignore.
COPY . .
# Fresh clone from GitHub = no trained model (artifacts/ is not in git). Train the small demo model so the
# container still runs in 3 commands. The real model is used whenever artifacts/model.joblib is in the build folder.
RUN if [ ! -f artifacts/model.joblib ]; then python train.py --demo && echo "built with the DEMO model"; fi
RUN useradd --create-home appuser
USER appuser
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8080\")}/health',timeout=4)"
# Cloud Run / Azure / Render / ECS tell us the port in $PORT
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
