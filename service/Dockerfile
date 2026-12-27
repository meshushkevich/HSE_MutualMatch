FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1
WORKDIR /service

RUN useradd --create-home --uid 10001 api && install -d -o api -g api /data
COPY pyproject.toml README.md ./
COPY scripts/ scripts/
COPY service/mutualmatch.py service/
COPY service/app/ service/app/
RUN python -m pip install --no-cache-dir .
ENV PYTHONPATH=/service
WORKDIR /service/service

COPY service/migrations/ migrations/
COPY service/alembic.ini service/seed.py ./
COPY service/ui.py ./
COPY service/examples/pair.json examples/
COPY service/.streamlit/ .streamlit/
USER api
EXPOSE 8000 8501
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
