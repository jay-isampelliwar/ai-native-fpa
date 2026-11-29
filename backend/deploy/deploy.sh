#!/usr/bin/env bash
# Deploy one image tag on the EC2 machine: pull it, migrate, restart, clean up old images.
# CI runs it through AWS SSM after checking out the commit. By hand:  bash deploy/deploy.sh <git sha or latest>

set -euo pipefail

export IMAGE_TAG="${1:-latest}"

cd "$(dirname "$0")/.."

compose() {
  docker compose --env-file .env.prod "$@"
}

echo "Deploying image tag $IMAGE_TAG"

compose pull --quiet
compose run --rm api alembic upgrade head
compose up -d --remove-orphans --wait --wait-timeout 180
docker image prune -af >/dev/null

compose ps --format "{{.Name}} {{.Status}}"
