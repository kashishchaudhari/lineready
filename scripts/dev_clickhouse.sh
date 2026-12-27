#!/usr/bin/env bash
# Start a small local ClickHouse for development (WSL or Linux). Listens on this computer only.
set -euo pipefail
D="$HOME/.lineready/ch"; mkdir -p "$D/conf"
cat > "$D/conf/config.xml" <<X
<clickhouse><logger><level>warning</level><log>$D/ch.log</log><errorlog>$D/ch.err.log</errorlog><size>10M</size><count>1</count></logger>
<http_port>8123</http_port><listen_host>127.0.0.1</listen_host><path>$D/data/</path><tmp_path>$D/tmp/</tmp_path>
<max_server_memory_usage>1500000000</max_server_memory_usage><mark_cache_size>67108864</mark_cache_size><uncompressed_cache_size>0</uncompressed_cache_size>
<user_directories><users_xml><path>$D/conf/users.xml</path></users_xml></user_directories></clickhouse>
X
cat > "$D/conf/users.xml" <<X
<clickhouse><profiles><default><max_memory_usage>500000000</max_memory_usage><max_threads>2</max_threads></default></profiles>
<users><default><password></password><networks><ip>127.0.0.1</ip><ip>::1</ip></networks><profile>default</profile><quota>default</quota></default></users>
<quotas><default></default></quotas></clickhouse>
X
exec "$HOME/.lineready/bin/clickhouse" server --config-file="$D/conf/config.xml"
