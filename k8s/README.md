# Despliegue en Kubernetes — Guía completa

Scalextric se despliega en Kubernetes usando dos Pods (backend FastAPI + frontend
nginx), un Ingress nginx como punto de entrada, y certificados TLS automáticos
gestionados por cert-manager con Let's Encrypt.

## Arquitectura

```
Internet
   │  HTTPS
   ▼
┌──────────────────────────────────────────┐
│          Ingress nginx (LoadBalancer)     │
│  /api/*  →  scalextric-backend:8001      │
│  /       →  scalextric-frontend:80       │
└──────────────────────────────────────────┘
         │                     │
         ▼                     ▼
  ┌─────────────┐       ┌──────────────┐
  │   Backend   │       │   Frontend   │
  │   FastAPI   │       │  nginx+React │
  │  Python 3.12│       │  (SPA)       │
  └─────────────┘       └──────────────┘
         │
         ▼
  ┌─────────────┐
  │  Supabase   │  ← opcional (DATA_SOURCE=db)
  │ PostgreSQL  │
  └─────────────┘
```

## Prerrequisitos del clúster

### nginx Ingress Controller

Ya está instalado. Verifica que el `ingressClassName` coincide con el nombre que
usa tu controlador antes de aplicar el Ingress:

```bash
kubectl get ingressclass
# NAME    CONTROLLER             PARAMETERS   AGE
# nginx   k8s.io/ingress-nginx   <none>       10d
```

Si el nombre es distinto de `nginx`, actualízalo en dos sitios:
- `k8s/ingress/ingress.yaml` → `spec.ingressClassName`
- `k8s/cert-manager/cluster-issuer.yaml` → `solvers[0].http01.ingress.ingressClassName`

Obtén la IP del LoadBalancer para configurar el DNS:
```bash
kubectl get svc -n ingress-nginx ingress-nginx-controller \
  -o jsonpath='{.status.loadBalancer.ingress[0].ip}'
```

### cert-manager

```bash
helm repo add jetstack https://charts.jetstack.io
helm repo update
helm install cert-manager jetstack/cert-manager \
  --namespace cert-manager \
  --create-namespace \
  --set crds.enabled=true
```

### ClusterIssuers de Let's Encrypt

Edita `k8s/cert-manager/cluster-issuer.yaml` y sustituye `admin@example.com`
por tu email real, luego aplica:

```bash
kubectl apply -f k8s/cert-manager/cluster-issuer.yaml
kubectl get clusterissuer  # debe mostrar READY=True en ambos
```

---

## Configuración de DNS

Obtén la IP pública del Ingress:
```bash
kubectl get svc -n ingress-nginx ingress-nginx-controller \
  -o jsonpath='{.status.loadBalancer.ingress[0].ip}'
```

En tu proveedor DNS crea un registro A:
```
scalextric.example.com  →  <IP del LoadBalancer>
```

> Si tu proveedor no tiene IP estática y usas un nombre DNS, usa un registro CNAME.

---

## Primer despliegue (manual)

Ejecuta estos pasos **una sola vez** para preparar el clúster:

### Paso 1 — Namespace

```bash
kubectl apply -f k8s/namespace.yaml
```

### Paso 2 — Secret de Harbor (para descargar las imágenes)

```bash
kubectl create secret docker-registry harbor-credentials \
  --docker-server=TU_HARBOR_URL \
  --docker-username=TU_USUARIO \
  --docker-password=TU_CONTRASEÑA \
  -n scalextric
```

### Paso 3 — Secretos de la aplicación

```bash
kubectl create secret generic scalextric-backend-secret \
  --from-literal=DATABASE_URL="postgresql://postgres.[ref]:[pass]@[host]:5432/postgres" \
  --from-literal=ANTHROPIC_API_KEY="sk-ant-..." \
  -n scalextric
```

> Si vas a usar `DATA_SOURCE=csv` (modo simulación sin BD), `DATABASE_URL` puede
> quedar vacío pero el Secret debe existir para que el Deployment arranque.

### Paso 4 — ConfigMap

Edita `k8s/backend/configmap.yaml` y ajusta `CORS_ORIGINS` con tu dominio real.
```bash
kubectl apply -f k8s/backend/configmap.yaml
```

### Paso 5 — Manifiestos de backend y frontend

Sustituye `YOUR_HARBOR_URL/YOUR_HARBOR_PROJECT` en:
- `k8s/backend/deployment.yaml`
- `k8s/frontend/deployment.yaml`

```bash
kubectl apply -f k8s/backend/deployment.yaml
kubectl apply -f k8s/backend/service.yaml
kubectl apply -f k8s/frontend/deployment.yaml
kubectl apply -f k8s/frontend/service.yaml
```

### Paso 6 — Ingress con TLS

Sustituye `scalextric.example.com` (dos apariciones) en `k8s/ingress/ingress.yaml`:

```bash
kubectl apply -f k8s/ingress/ingress.yaml
```

cert-manager solicitará el certificado automáticamente. Sigue el progreso:
```bash
kubectl describe certificate scalextric-tls -n scalextric
```

---

## Despliegues posteriores (CI/CD)

Una vez configurado el primer despliegue, los workflows de GitHub Actions
se encargan de todo:

| Workflow | Cuándo se usa |
|----------|--------------|
| `build-push.yml` | Build y push a Harbor (manual o en push a main) |
| `deploy.yml` | Deploy a Kubernetes (manual) |
| `ci-cd.yml` | Pipeline completo: build → push → deploy |

### Variables de repositorio (Settings → Variables)

| Variable | Ejemplo |
|----------|---------|
| `HARBOR_URL` | `registry.midominio.com` |
| `HARBOR_PROJECT` | `scalextric` |
| `K8S_NAMESPACE` | `scalextric` |
| `K8S_BACKEND_DEPLOYMENT` | `scalextric-backend` |
| `K8S_FRONTEND_DEPLOYMENT` | `scalextric-frontend` |

### Secretos de repositorio (Settings → Secrets and variables → Actions)

| Secreto | Descripción |
|---------|-------------|
| `HARBOR_USERNAME` | Usuario del registro Harbor |
| `HARBOR_PASSWORD` | Contraseña del registro Harbor |
| `K8S_API_SERVER` | Hostname o IP del API server de Kubernetes |
| `K8S_API_PORT` | Puerto del API server (normalmente `6443`) |
| `K8S_TOKEN` | Token del ServiceAccount deployer (ver abajo) |

### Crear el ServiceAccount deployer y obtener el token

```bash
# ServiceAccount con permisos mínimos (solo actualizar deployments)
kubectl create serviceaccount scalextric-deployer -n scalextric

kubectl create rolebinding scalextric-deployer-binding \
  --clusterrole=edit \
  --serviceaccount=scalextric:scalextric-deployer \
  -n scalextric

# Generar token (copia el resultado como secreto K8S_TOKEN en GitHub)
kubectl create token scalextric-deployer -n scalextric --duration=8760h
```

> `--duration=8760h` = 1 año. Rota el token anualmente o usa un binding más
> restrictivo con un ClusterRole personalizado.

---

## Verificación

```bash
# Estado general del namespace
kubectl get all -n scalextric

# Logs del backend
kubectl logs -l app=scalextric-backend -n scalextric --tail=50

# Logs del frontend
kubectl logs -l app=scalextric-frontend -n scalextric --tail=20

# Estado del certificado TLS
kubectl describe certificate scalextric-tls -n scalextric

# Reiniciar manualmente un deployment
kubectl rollout restart deployment/scalextric-backend -n scalextric
kubectl rollout status deployment/scalextric-backend -n scalextric
```

---

## Estructura de ficheros

```
k8s/
├── README.md                        # Esta guía
├── namespace.yaml                   # Namespace scalextric
├── cert-manager/
│   └── cluster-issuer.yaml         # Issuers de Let's Encrypt (staging + prod)
├── backend/
│   ├── deployment.yaml              # Deployment FastAPI
│   ├── service.yaml                 # Service ClusterIP :8001
│   ├── configmap.yaml               # Vars no sensibles (DATA_SOURCE, CORS_ORIGINS)
│   └── secret.example.yaml         # Plantilla de Secret (nunca commitear con valores)
├── frontend/
│   ├── deployment.yaml              # Deployment nginx+React
│   └── service.yaml                 # Service ClusterIP :80
└── ingress/
    └── ingress.yaml                 # Ingress con TLS (Let's Encrypt)
```
