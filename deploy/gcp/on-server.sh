#!/usr/bin/env bash
# Runs on the server: unpack, make passwords once, build, start.
set -euo pipefail
SITE="${1:?site address}"; [[ "$SITE" =~ ^[A-Za-z0-9.:-]+$ ]] || { echo "bad address"; exit 1; }
for _ in $(seq 90); do [ -f /var/lib/lineready-ready ] && break; sleep 4; done; [ -f /var/lib/lineready-ready ] || { echo "server setup did not finish"; exit 1; }
D=/opt/lineready; mkdir -p $D/new; tar xzf /tmp/app.tgz -C $D/new
if [ ! -f $D/.env ]; then
  umask 077
  { echo "CLICKHOUSE_PASSWORD=$(openssl rand -hex 24)"; echo "AIRFLOW_DB_PASSWORD=$(openssl rand -hex 24)"; echo "AIRFLOW_JWT_SECRET=$(openssl rand -hex 48)"
    echo "PIPELINE_SECONDS=0"; echo "ASK_DAILY_LIMIT=200"; echo "ANTHROPIC_API_KEY="; echo "ALERT_WEBHOOK="; } > $D/.env
fi
sed -i '/^SITE_ADDRESS=/d' $D/.env; echo "SITE_ADDRESS=$SITE" >> $D/.env; chmod 600 $D/.env
rm -rf $D/app; mv $D/new $D/app; cp -p $D/.env $D/app/.env; chmod -R go-w $D/app; chmod 755 $D/app; chmod 644 $D/app/deploy/clickhouse-small.xml $D/app/deploy/Caddyfile
# a small command for adding the Anthropic key without it ever showing on screen
cat > /usr/local/bin/lineready-key <<'K'
#!/usr/bin/env bash
[ "$(id -u)" = 0 ] || exec sudo "$0"
read -rsp "Paste your new Anthropic key and press Enter (it stays hidden): " k; echo; k="$(tr -d '[:space:]' <<<"$k")"
[[ "$k" =~ ^sk-ant-[A-Za-z0-9_-]+$ ]] || { echo "That does not look like a key. Nothing changed."; exit 1; }
for f in /opt/lineready/.env /opt/lineready/app/.env; do K="$k" perl -i -pe 's/^ANTHROPIC_API_KEY=.*/ANTHROPIC_API_KEY=$ENV{K}/' "$f"; done
cd /opt/lineready/app && docker compose --profile airflow up -d web >/dev/null 2>&1 && echo "Done. Bo can use Claude now."
K
chmod 755 /usr/local/bin/lineready-key
cd $D/app
docker compose --profile airflow build -q
docker compose --profile airflow up -d --remove-orphans --wait --wait-timeout 420 || { docker compose --profile airflow ps -a; docker compose --profile airflow logs --tail 25; exit 1; }
docker image prune -f >/dev/null; rm -f /tmp/app.tgz /tmp/on-server.sh
docker compose --profile airflow ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'; free -m | sed -n 2p; df -h / | tail -1
