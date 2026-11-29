# ---------- Etapa 1: builder ----------
# Instala las dependencias en un venv aislado que se copia completo a la imagen final.
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

# Copiamos solo los requirements primero para aprovechar la caché de capas.
COPY requirements.txt .

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# ---------- Etapa 2: imagen final ----------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Usuario sin privilegios para ejecutar la API.
RUN useradd --create-home appuser

WORKDIR /app

# Copiamos el venv ya construido (no las cachés de pip ni las tools de compilación).
COPY --from=builder /opt/venv /opt/venv

COPY app ./app

USER appuser

EXPOSE 8000

# `fastapi run` es el comando de producción recomendado por FastAPI
# (fastapi[standard] lo incluye; activa los workers de producción con FastAPI-CLI).
CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0", "--port", "8000"]
