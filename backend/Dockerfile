# =================================================================
# backend/Dockerfile — imagen de producción del backend FastAPI
#
# Se construye SIEMPRE desde la raíz del repositorio como contexto:
#   docker build -t scalextric-backend:latest -f backend/Dockerfile .
#
# POR QUÉ SE COPIA LA ESTRUCTURA COMPLETA (backend/ y data/)
# -----------------------------------------------------------
# El módulo data_source.py calcula la ruta a los ficheros CSV con:
#   ROOT = Path(__file__).resolve().parents[2]
# Lo que espera esta jerarquía exacta dentro del contenedor:
#   /app/            <- ROOT (parents[2] de data_source.py)
#     backend/
#       app/
#         data_source.py
#     data/
#       *.csv
# Si cambias la estructura de directorios, ajusta también ese cálculo.
#
# PUERTOS
# -------
# El backend escucha en el 8001. En Windows el 8000 está reservado por
# el sistema, pero en Linux/contenedor podrías usar cualquier puerto libre.
# Si lo cambias, actualiza también:
#   - CMD al final de este fichero
#   - k8s/backend/service.yaml (containerPort y port)
#   - k8s/ingress/ingress.yaml (servicePort)
#
# CÓMO ACTUALIZAR PYTHON
# ----------------------
# 1. Cambia "python:3.12-slim" por la versión deseada (ej. python:3.13-slim).
# 2. Reconstruye: docker build -t scalextric-backend:latest -f backend/Dockerfile .
# 3. Verifica con: docker run --rm -e DATA_SOURCE=csv scalextric-backend:latest
#    python -c "from app.main import app; print('OK')"
#
# CÓMO ACTUALIZAR DEPENDENCIAS
# ----------------------------
# 1. Edita backend/requirements.txt con la nueva versión.
# 2. Reconstruye la imagen (la capa de pip install se invalida automáticamente).
# 3. Ejecuta pytest localmente antes de hacer push.
# =================================================================

FROM python:3.12-slim

LABEL org.opencontainers.image.title="Scalextric Backend" \
      org.opencontainers.image.description="API FastAPI del centro de emergencias del Jiloca (simulación)" \
      org.opencontainers.image.source="https://github.com/jpgarralda-sudo/Scalextric"

# Evita bytecode .pyc y deshabilita el buffer de stdout/stderr
# (los logs del contenedor aparecen en tiempo real)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Directorio raíz dentro del contenedor
WORKDIR /app

# --- Dependencias del sistema ---
# gcc y libpq-dev son necesarios para compilar psycopg[binary]
# Se limpian las listas de apt en el mismo RUN para no aumentar el tamaño de la capa
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# --- Dependencias de Python ---
# Se copian primero para que Docker reutilice esta capa cuando el código
# de la aplicación cambia pero requirements.txt no lo hace
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# --- Código de la aplicación ---
# Se copia la carpeta backend/app/ manteniendo la misma jerarquía que en el
# repo para que el cálculo de parents[2] en data_source.py siga funcionando
COPY backend/app/ ./backend/app/

# --- Datos CSV ---
# Se incluyen en la imagen para el modo DATA_SOURCE=csv (simulación sin BD).
# Con DATA_SOURCE=db (Supabase) estos ficheros no se utilizan.
COPY data/ ./data/

# --- Usuario sin privilegios ---
# Nunca ejecutar como root en un contenedor de producción
RUN adduser --system --no-create-home appuser
USER appuser

# Puerto de escucha
EXPOSE 8001

# Variables con valores por defecto
# DATABASE_URL y ANTHROPIC_API_KEY se inyectan como Secret de Kubernetes;
# nunca se definen aquí con valores reales
ENV DATA_SOURCE=csv \
    CORS_ORIGINS="http://localhost:5173"

# El WORKDIR de ejecución debe ser /app/backend para que las importaciones
# relativas del tipo "from app import ..." funcionen correctamente
WORKDIR /app/backend

# --host 0.0.0.0 es obligatorio para aceptar conexiones desde fuera del contenedor
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
