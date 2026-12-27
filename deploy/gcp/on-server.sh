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
k=""
for try in 1 2 3 4 5; do
  read -rsp "Paste your new Claude key, then press Enter (it stays hidden): " k || exit 1; echo; k="$(tr -cd 'A-Za-z0-9_-' <<<"$k")"
  [[ "$k" =~ ^sk-ant-[A-Za-z0-9_-]{20,}$ ]] && break
  echo "Got ${#k} characters, but a key starts with sk-ant- and is much longer. Nothing changed. Try again."; k=""
done
[ -n "$k" ] || exit 0
old="$(sed -n 's/^ANTHROPIC_API_KEY=//p' /opt/lineready/.env)"
use() {
  for f in /opt/lineready/.env /opt/lineready/app/.env; do K="$1" perl -i -pe 's/^ANTHROPIC_API_KEY=.*/ANTHROPIC_API_KEY=$ENV{K}/' "$f"; done
  cd /opt/lineready/app && docker compose --profile airflow up -d web >/dev/null 2>&1
}
use "$k" || { echo "Saved, but the site did not restart."; exit 1; }
echo "Saved. Checking it with Anthropic..."
# listing models is free
docker compose --profile airflow exec -T web python -c "import anthropic; anthropic.Anthropic(timeout=15).models.list(limit=1)" >/dev/null 2>&1 \
  && { echo "The key works. Bo can use Claude now."; exit 0; }
use "$old"
echo "Anthropic did not accept this key, so nothing was changed. Check it in the Claude Console and run this again."
K
chmod 755 /usr/local/bin/lineready-key
cd $D/app
docker compose --profile airflow build -q
docker compose --profile airflow up -d --remove-orphans --wait --wait-timeout 420 || { docker compose --profile airflow ps -a; docker compose --profile airflow logs --tail 25; exit 1; }
docker image prune -f >/dev/null; rm -f /tmp/app.tgz /tmp/on-server.sh
docker compose --profile airflow ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'; free -m | sed -n 2p; df -h / | tail -1
