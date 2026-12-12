FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PDP_PREDICTOR=neural \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

COPY backend/requirements.txt backend/requirements-neural.txt ./backend/
COPY modeling/neural_network/requirement_neural_network.txt ./modeling/neural_network/
# Install the CPU wheel first; the remaining requirements accept this version.
RUN pip install --no-cache-dir torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r backend/requirements-neural.txt \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /app/.cache/huggingface \
    && chown -R app:app /app/.cache

COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY modeling/neural_network/network.py modeling/neural_network/predecir.py ./modeling/neural_network/
COPY modeling/neural_network/resultados_red/results/n6000/modelo.pt modeling/neural_network/resultados_red/results/n6000/scaler.joblib modeling/neural_network/resultados_red/results/n6000/caracteristicas.json ./modeling/neural_network/resultados_red/results/n6000/

ARG PDP_SOURCE_REVISION=unknown
LABEL org.pdp.source-revision=$PDP_SOURCE_REVISION

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)" || exit 1
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
