#!/usr/bin/env bash
# Create the Google Cloud server. Costs about $56 a month until you run deploy/gcp/delete.sh.
set -uo pipefail
P="${PROJECT:?set PROJECT}"; R="${REGION:-us-central1}"; Z="${ZONE:-us-central1-a}"; HERE="$(cd "$(dirname "$0")" && pwd)"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1 CLOUDSDK_CORE_PROJECT="$P"
G="${GCLOUD:-gcloud}"; have() { "$G" compute "$@" --format="value(name)" >/dev/null 2>&1; }
"$G" services enable compute.googleapis.com iap.googleapis.com || exit 1
for _ in $(seq 30); do "$G" compute networks list >/dev/null 2>&1 && break; echo "waiting for Google to switch the service on"; sleep 10; done
have networks describe lineready || "$G" compute networks create lineready --subnet-mode=custom || exit 1
have networks subnets describe lineready --region "$R" || "$G" compute networks subnets create lineready --network lineready --region "$R" --range 10.10.0.0/24 || exit 1
have firewall-rules describe lineready-web || "$G" compute firewall-rules create lineready-web --network lineready --allow tcp:80,tcp:443,udp:443 --source-ranges 0.0.0.0/0 --target-tags lineready || exit 1
# server login only through Google's identity check (IAP), never straight from the internet
have firewall-rules describe lineready-ssh || "$G" compute firewall-rules create lineready-ssh --network lineready --allow tcp:22 --source-ranges 35.235.240.0/20 --target-tags lineready || exit 1
have addresses describe lineready --region "$R" || "$G" compute addresses create lineready --region "$R" || exit 1
IP="$("$G" compute addresses describe lineready --region "$R" --format='value(address)' | tr -d '\r')"
F="$HERE/startup.sh"; command -v cygpath >/dev/null && F="$(cygpath -w "$F")"
have instances describe lineready --zone "$Z" || "$G" compute instances create lineready --zone "$Z" --machine-type e2-standard-2 --subnet lineready --address "$IP" --tags lineready \
  --image-family ubuntu-2404-lts-amd64 --image-project ubuntu-os-cloud --boot-disk-size 30GB --boot-disk-type pd-balanced --no-service-account --no-scopes \
  --shielded-secure-boot --shielded-vtpm --shielded-integrity-monitoring --metadata-from-file "startup-script=$F" || exit 1
echo "READY ip=$IP zone=$Z"
