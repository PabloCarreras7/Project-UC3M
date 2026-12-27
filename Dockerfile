FROM node:23-slim AS web
WORKDIR /web
COPY app/package.json app/package-lock.json ./
RUN npm ci
COPY app/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /proyecto
# torch solo para CPU: la versión normal trae varios GB de CUDA que aquí no se usan.
RUN pip install --no-cache-dir torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
COPY data_clean/ data_clean/
COPY 1_3_clustering/datos/ 1_3_clustering/datos/
COPY 2_1_rag/ 2_1_rag/
COPY 2_2_triage/ 2_2_triage/
COPY app/servidor/ app/servidor/
COPY --from=web /web/dist app/dist
WORKDIR /proyecto/app
CMD ["sh", "-c", "exec python -m uvicorn servidor.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
