#!/usr/bin/env bash
# Despliegue / actualizacion del RGM en el servidor (Lightsail).
#
# Uso (en el servidor):
#   cd /opt/bitnami/nginx/apps/matriculas
#   ./desplegar.sh                 # actualiza solo lo que cambio
#   ./desplegar.sh --todo          # fuerza backend y frontend
#   ./desplegar.sh --solo-frontend
#   ./desplegar.sh --solo-backend
#
# Que hace:
#   1. Verifica que no haya cambios locales en el servidor (si los hay, se detiene).
#   2. git pull (solo fast-forward) desde origin main.
#   3. Backend (si cambio): pip install si cambio requirements.txt, avisa de
#      migraciones nuevas (NO las aplica: pide confirmar que ya se aplicaron),
#      reinicia el servicio y verifica que arranco.
#   4. Frontend (si cambio): npm ci y build en una carpeta aparte; solo si el
#      build termina bien reemplaza dist/. Si falla, el sitio sigue con la
#      version anterior.
set -euo pipefail

APP_DIR="/opt/bitnami/nginx/apps/matriculas"
SERVICIO="matriculas-backend"
RAMA="main"
REMOTO="origin"

rojo()  { printf '\033[31m%s\033[0m\n' "$*"; }
verde() { printf '\033[32m%s\033[0m\n' "$*"; }
info()  { printf '\033[36m==> %s\033[0m\n' "$*"; }

FORZAR_BACK=0; FORZAR_FRONT=0; OMITIR_BACK=0; OMITIR_FRONT=0
for arg in "$@"; do
  case "$arg" in
    --todo) FORZAR_BACK=1; FORZAR_FRONT=1 ;;
    --solo-frontend) FORZAR_FRONT=1; OMITIR_BACK=1 ;;
    --solo-backend) FORZAR_BACK=1; OMITIR_FRONT=1 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) rojo "Opcion desconocida: $arg"; exit 2 ;;
  esac
done

cd "$APP_DIR"

# 1. Cambios locales (por ejemplo un package-lock.json modificado por npm install)
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  rojo "Hay cambios locales en el servidor; no se despliega para no pisarlos:"
  git status --short --untracked-files=no
  echo "Si son cambios que no sirven (por ejemplo package-lock.json), descartelos con:"
  echo "  git checkout -- <archivo>"
  exit 1
fi

# 2. Traer cambios
ANTES="$(git rev-parse HEAD)"
info "Version actual: $(git log --oneline -1)"
git fetch "$REMOTO" "$RAMA"
git merge --ff-only "$REMOTO/$RAMA"
DESPUES="$(git rev-parse HEAD)"

if [ "$ANTES" = "$DESPUES" ] && [ $FORZAR_BACK -eq 0 ] && [ $FORZAR_FRONT -eq 0 ]; then
  verde "Ya estaba al dia ($(git log --oneline -1)). Nada que hacer."
  exit 0
fi
info "Nueva version: $(git log --oneline -1)"

CAMBIOS="$(git diff --name-only "$ANTES" "$DESPUES" || true)"
cambio() { printf '%s\n' "$CAMBIOS" | grep -q "$1"; }

HACER_BACK=$FORZAR_BACK; HACER_FRONT=$FORZAR_FRONT
cambio '^backend/' && HACER_BACK=1
cambio '^frontend-matriculas/' && HACER_FRONT=1
cambio '^docs/' && HACER_FRONT=1   # los manuales PDF se copian en el build
[ $OMITIR_BACK -eq 1 ] && HACER_BACK=0
[ $OMITIR_FRONT -eq 1 ] && HACER_FRONT=0

# 3. Backend
if [ $HACER_BACK -eq 1 ]; then
  info "Backend"
  cd "$APP_DIR/backend"
  if cambio '^backend/requirements.txt' || [ $FORZAR_BACK -eq 1 ]; then
    info "Instalando dependencias de Python"
    ./venv/bin/pip install -q -r requirements.txt
  fi

  MIGRACIONES="$(printf '%s\n' "$CAMBIOS" | grep -E '^backend/apply_.*migration.*\.py$' || true)"
  if [ -n "$MIGRACIONES" ]; then
    rojo "Esta version trae scripts de migracion nuevos o modificados:"
    printf '  %s\n' $MIGRACIONES
    echo "Deben estar aplicados en la BD ANTES de reiniciar el backend"
    echo "(DRY-RUN primero; luego --apply). Si ya se aplicaron desde otro equipo, continue."
    read -r -p "Ya estan aplicadas? (s/N) " RESP
    if [ "${RESP,,}" != "s" ]; then
      rojo "Detenido antes de reiniciar. El codigo ya se actualizo; aplique las migraciones y ejecute:"
      echo "  ./desplegar.sh --solo-backend"
      exit 1
    fi
  fi

  info "Reiniciando $SERVICIO"
  sudo systemctl restart "$SERVICIO"
  OK=0
  for _ in $(seq 1 20); do
    sleep 1
    if sudo journalctl -u "$SERVICIO" --since "-30s" --no-pager | grep -q "Application startup complete"; then
      OK=1; break
    fi
  done
  if [ $OK -eq 1 ] && systemctl is-active --quiet "$SERVICIO"; then
    verde "Backend arriba."
  else
    rojo "El backend NO arranco. Ultimas lineas del log:"
    sudo journalctl -u "$SERVICIO" -n 40 --no-pager
    echo "Para volver a la version anterior:"
    echo "  git checkout $ANTES && sudo systemctl restart $SERVICIO"
    exit 1
  fi
  cd "$APP_DIR"
fi

# 4. Frontend (build en carpeta aparte; dist/ solo se reemplaza si el build sale bien)
if [ $HACER_FRONT -eq 1 ]; then
  info "Frontend"
  cd "$APP_DIR/frontend-matriculas"
  npm ci --no-audit --no-fund
  node scripts/copiar-manuales.mjs
  npx tsc -b
  rm -rf dist_nuevo
  npx vite build --outDir dist_nuevo --emptyOutDir
  if [ ! -f dist_nuevo/index.html ]; then
    rojo "El build no genero index.html; se mantiene la version anterior del sitio."
    exit 1
  fi
  rm -rf dist_anterior
  [ -d dist ] && mv dist dist_anterior
  mv dist_nuevo dist
  verde "Frontend actualizado (la version anterior quedo en dist_anterior/)."
  cd "$APP_DIR"
fi

verde "Despliegue terminado: $(git log --oneline -1)"
