#!/usr/bin/env bash
# Send the committed code to the server and (re)start everything. Safe to run again for updates.
# Passwords are made on the server the first time and never leave it.
set -euo pipefail
P="${PROJECT:?set PROJECT}"; Z="${ZONE:-us-central1-a}"; G="${GCLOUD:-gcloud}"; SITE="${SITE:?set SITE, for example 34-1-2-3.sslip.io}"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1 CLOUDSDK_CORE_PROJECT="$P"
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
git archive --format=tar.gz -o "$T/app.tgz" HEAD
cp deploy/gcp/on-server.sh "$T/on-server.sh"
W() { command -v cygpath >/dev/null && cygpath -w "$1" || echo "$1"; }
"$G" compute scp --zone "$Z" --tunnel-through-iap "$(W "$T/app.tgz")" "$(W "$T/on-server.sh")" lineready:/tmp/
"$G" compute ssh lineready --zone "$Z" --tunnel-through-iap --command "sudo bash /tmp/on-server.sh '$SITE'"
