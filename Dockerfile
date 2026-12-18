# Calssist: uma só imagem com o site (React/Vite) e a API (FastAPI).
# Build no PC:  docker build --platform linux/amd64 -t ghcr.io/<user>/calssist:0.5 .

# ---- 1) site ----
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ .
RUN npm run build

# ---- 2) API ----
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CALSSIST_DATA_DIR=/data CALSSIST_STATIC_DIR=/app/static CALSSIST_PRODUCTION=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./static
# corre sem root; a pasta /data é o volume com a base de dados
RUN useradd --system --uid 10001 calssist && mkdir -p /data && chown calssist /data
USER calssist
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# --no-proxy-headers: o IP real vem do X-Forwarded-For, lido pela app (CALSSIST_TRUST_PROXY) pelo lado direito,
# que é o que o proxy da VM acrescenta. Assim um cliente não consegue mentir sobre o IP para fugir aos limites de login.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "30", "--no-proxy-headers", "--no-server-header"]
