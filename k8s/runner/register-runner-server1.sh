#!/usr/bin/env bash
# =================================================================
# k8s/runner/register-runner-server1.sh
#
# Alternativa a ARC: registra un runner de GitHub Actions directamente
# en server1, que ya tiene kubectl y acceso al cluster en la LAN.
#
# USO
# ---
# En server1, obtén el token en:
#   GitHub → Scalextric repo → Settings → Actions → Runners → New self-hosted runner
#
#   chmod +x k8s/runner/register-runner-server1.sh
#   ./k8s/runner/register-runner-server1.sh TOKEN_DE_REGISTRO
# =================================================================

set -euo pipefail

RUNNER_VERSION="2.322.0"
REPO_URL="https://github.com/jpgarralda-sudo/Scalextric"
RUNNER_DIR="${HOME}/actions-runner-scalextric"
RUNNER_NAME="server1-scalextric"

RUNNER_TOKEN="${1:-}"
if [ -z "$RUNNER_TOKEN" ]; then
  echo "Uso: $0 <TOKEN_DE_REGISTRO>"
  echo "Obtén el token en: GitHub → Settings → Actions → Runners → New self-hosted runner"
  exit 1
fi

mkdir -p "$RUNNER_DIR"
cd "$RUNNER_DIR"

curl -fsSL -o runner.tar.gz \
  "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"
tar xzf runner.tar.gz && rm runner.tar.gz

./config.sh \
  --url "$REPO_URL" \
  --token "$RUNNER_TOKEN" \
  --name "$RUNNER_NAME" \
  --labels "self-hosted,scalextric" \
  --unattended \
  --replace

sudo ./svc.sh install
sudo ./svc.sh start
echo "Runner '${RUNNER_NAME}' registrado y activo como servicio systemd."
