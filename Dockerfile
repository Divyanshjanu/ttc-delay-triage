# Python version is set by lock_requirements.py to match the machine the model was trained on.
ARG PY_VERSION=3.14
FROM python:${PY_VERSION}-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_DIR=/app/artifacts
WORKDIR /app
COPY requirements*.txt ./
RUN if [ -f requirements-lock.txt ]; then pip install --no-cache-dir -r requirements-lock.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi
COPY *.py ./
COPY static ./static
COPY data/route_names.csv ./data/route_names.csv
COPY artifacts ./artifacts
RUN useradd --create-home appuser
USER appuser
EXPOSE 8080
# Cloud Run / Azure / Render tell us the port in $PORT
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
