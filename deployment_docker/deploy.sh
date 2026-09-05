#!/usr/bin/env bash
# deploy.sh — Build image on Mac, push to GitLab Registry, deploy to VPS
# Usage: ./deploy.sh

set -euo pipefail

IMAGE="registry.iteragit.iteratec.de/ofl/garmin-running-analysis:latest"
VPS="ht2"
APP_DIR="~/apps/garmin-running-analysis"

echo "[1/3] Building image..."
cd "$(dirname "$0")"
docker build --platform linux/amd64 -t "$IMAGE" -f Dockerfile ..

echo "[2/3] Pushing to GitLab Container Registry..."
docker push "$IMAGE"

echo "[3/3] Deploying on VPS..."
ssh -t "$VPS" "docker pull $IMAGE && cd $APP_DIR && docker compose up -d"

echo "Done! App is live."
