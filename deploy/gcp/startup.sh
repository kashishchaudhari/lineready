#!/usr/bin/env bash
# Runs once when the server is first created: Docker from its official source, and some spare memory on disk.
set -euo pipefail
[ -f /var/lib/lineready-ready ] && exit 0
if [ ! -f /swapfile ]; then fallocate -l 3G /swapfile; chmod 600 /swapfile; mkswap /swapfile; swapon /swapfile; echo '/swapfile none swap sw 0 0' >> /etc/fstab; sysctl -w vm.swappiness=10; echo 'vm.swappiness=10' > /etc/sysctl.d/90-lineready.conf; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update -q; apt-get install -yq ca-certificates curl unattended-upgrades
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $VERSION_CODENAME stable" > /etc/apt/sources.list.d/docker.list
apt-get update -q; apt-get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
install -d -m 0750 /opt/lineready
touch /var/lib/lineready-ready
