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
npm ci
npm run build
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
