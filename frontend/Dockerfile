# =================================================================
# frontend/Dockerfile — imagen de producción del frontend React
#
# Se construye SIEMPRE desde la raíz del repositorio como contexto:
#   docker build -t scalextric-frontend:latest -f frontend/Dockerfile .
#
# ETAPAS (multi-stage build)
# --------------------------
# 1. builder  — Node 22 Alpine: instala dependencias y compila la SPA con Vite.
# 2. producción — nginx Alpine: sirve solo los ficheros estáticos del dist/.
#    La imagen final NO contiene Node.js ni node_modules: es mucho más pequeña.
#
# VARIABLES DE ENTORNO EN TIEMPO DE BUILD
# ----------------------------------------
# React/Vite incrusta las variables VITE_* en el bundle durante "npm run build".
# Si la aplicación necesita variables en tiempo de build (ej. VITE_API_URL),
# añádelas como --build-arg en este fichero y declara los ARG correspondientes.
# En esta versión NO se necesita VITE_API_URL porque todas las llamadas a la API
# se hacen a rutas relativas (/api/...) que gestiona el Ingress de Kubernetes.
#
# CÓMO ACTUALIZAR NODE
# ---------------------
# 1. Cambia "node:22-alpine" por la versión deseada (ej. node:24-alpine).
# 2. Reconstruye: docker build -t scalextric-frontend:latest -f frontend/Dockerfile .
# 3. Verifica que la aplicación arranca correctamente.
#
# CÓMO ACTUALIZAR DEPENDENCIAS
# ----------------------------
# 1. En local: cd frontend && npm update (o npm install <paquete>)
# 2. Haz commit de package.json y package-lock.json.
# 3. Reconstruye la imagen (la capa de npm ci se invalida automáticamente).
#
# NGINX
# -----
# La configuración de nginx está en frontend/nginx.conf.
# Si necesitas añadir cabeceras, proxies o reglas de caché, edita ese fichero.
# =================================================================

# ---- ETAPA 1: build ----
FROM node:22-alpine AS builder

WORKDIR /build

# Copiar manifiestos de dependencias primero para aprovechar la caché de Docker:
# si package-lock.json no cambia, npm ci no se vuelve a ejecutar
COPY frontend/package.json frontend/package-lock.json ./

# npm ci es reproducible: usa exactamente las versiones del lock file
RUN npm ci

# Copiar el resto del código fuente del frontend
# (node_modules ya está instalado en la capa anterior)
COPY frontend/ ./

# Road geometry imported by the map (src/data/roads.ts reads ../../../data from /build/src/data)
COPY data/roads.geojson /data/roads.geojson

# Compilar la SPA para producción:
# "tsc -b" comprueba los tipos antes de empaquetar (falla si hay errores TS)
# "vite build" genera los assets con hash en dist/
RUN npm run build


# ---- ETAPA 2: servir con nginx ----
FROM nginx:alpine

LABEL org.opencontainers.image.title="Scalextric Frontend" \
      org.opencontainers.image.description="SPA React del centro de emergencias del Jiloca (simulación)" \
      org.opencontainers.image.source="https://github.com/jpgarralda/Scalextric"

# Eliminar la configuración por defecto de nginx
RUN rm -rf /etc/nginx/conf.d/* /usr/share/nginx/html/*

# Copiar la configuración personalizada de nginx (desde el contexto de build)
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf

# Copiar solo el bundle generado por Vite desde la etapa builder
# La imagen final no contiene código fuente, node_modules ni herramientas de build
COPY --from=builder /build/dist /usr/share/nginx/html

EXPOSE 80

# nginx -g "daemon off;" mantiene el proceso en primer plano para que Docker
# pueda gestionar el ciclo de vida del contenedor
CMD ["nginx", "-g", "daemon off;"]
