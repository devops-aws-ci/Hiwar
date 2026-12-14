#! /bin/bash
## Redéploiement complet de Hiwar (frontend + backend FastAPI) sur l'EC2.
## À lancer en root (session SSM). Idempotent.
## NE JAMAIS lancer depuis un poste de développement.
set -e

exec 9>/var/lock/hiwar-deploy.lock
if ! flock -n 9; then
  echo "ERREUR : un déploiement Hiwar est déjà en cours. Abandon."
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
export NVM_DIR="${NVM_DIR:-/root/.nvm}"
[ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh"

######## Premier déploiement (one-shot)
# git clone https://{github_token}@github.com/devops-aws-ci/Hiwar.git /root/projects/hiwar
# mkdir -p /var/www/hiwar

######## Code source
cd /root/projects/hiwar
git fetch origin
git reset --hard origin/main

######## Frontend
cd /root/projects/hiwar/frontend
mkdir -p /var/www/hiwar
if [ -n "${FRONTEND_DIST_URL_B64:-}" ]; then
  # Build fait par la CI GitHub (artefact publié sur S3, URL présignée) :
  # aucun `npm run build` sur la petite instance (OOM killer).
  echo "Récupération du build frontend produit par la CI"
  FRONTEND_DIST_URL="$(printf '%s' "$FRONTEND_DIST_URL_B64" | base64 -d)"
  curl -fsSL "$FRONTEND_DIST_URL" -o /tmp/hiwar-frontend-dist.tar.gz
  rm -rf dist && mkdir -p dist
  tar -xzf /tmp/hiwar-frontend-dist.tar.gz -C dist
  rm -f /tmp/hiwar-frontend-dist.tar.gz
else
  echo "FRONTEND_DIST_URL_B64 non défini → build local du frontend"
  npm ci
  npm run build
fi
cp -r dist/* /var/www/hiwar/

cp /root/projects/hiwar/ops/conf/hiwar.nginx.conf /etc/nginx/sites-available/hiwar
ln -sf /etc/nginx/sites-available/hiwar /etc/nginx/sites-enabled/hiwar
nginx -t
systemctl reload nginx

######## Backend
cd /root/projects/hiwar/backend
apt-get install -y python3-venv
[ -d hiwar-env ] || python3 -m venv hiwar-env
source hiwar-env/bin/activate
pip3 install -r requirements.txt

# Sauvegarde AVANT migration
if [ -f hiwar.db ]; then
  cp hiwar.db "hiwar.db.bak-$(date +%Y%m%d-%H%M%S)"
fi
python3 -m alembic upgrade head
python3 seed.py

cp /root/projects/hiwar/ops/conf/hiwar-server.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable hiwar-server
systemctl restart hiwar-server
sleep 2
systemctl status hiwar-server --no-pager
curl -s http://127.0.0.1:8010/api/health || true
echo "Déploiement Hiwar terminé."

######## Diagnostic
# journalctl -u hiwar-server -n 50 --no-pager
# tail -20 /var/log/nginx/hiwar_error.log
