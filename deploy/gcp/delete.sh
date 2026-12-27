#!/usr/bin/env bash
# Delete the server, its data and its address, so nothing is billed any more. This cannot be undone.
set -uo pipefail
P="${PROJECT:?set PROJECT}"; R="${REGION:-us-central1}"; Z="${ZONE:-us-central1-a}"; G="${GCLOUD:-gcloud}"; export CLOUDSDK_CORE_PROJECT="$P"
"$G" compute instances delete lineready --zone "$Z"
"$G" compute addresses delete lineready --region "$R"
"$G" compute firewall-rules delete lineready-web lineready-ssh
"$G" compute networks subnets delete lineready --region "$R"
"$G" compute networks delete lineready
