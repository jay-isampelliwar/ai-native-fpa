#!/usr/bin/env bash
# Run by the finmate-deploy timer every 2 minutes on the EC2 machine.
# When main has a new commit and CI has pushed its image to GHCR, check it out and run deploy.sh.
# A commit whose deploy failed is not tried again. Delete ~/.finmate/failed to retry it.

set -euo pipefail

REPO="$HOME/ai-native-fpa"
STATE="$HOME/.finmate"
IMAGE="ghcr.io/jay-isampelliwar/ai-native-fpa-backend"

mkdir -p "$STATE"
exec 9>"$STATE/lock"
flock -n 9 || exit 0

cd "$REPO"
git fetch --quiet origin main

target="$(git rev-parse origin/main)"
deployed="$(cat "$STATE/deployed" 2>/dev/null || true)"
failed="$(cat "$STATE/failed" 2>/dev/null || true)"

if [ "$target" = "$deployed" ] || [ "$target" = "$failed" ]; then
  exit 0
fi

if ! docker manifest inspect "$IMAGE:$target" >/dev/null 2>&1; then
  exit 0
fi

echo "New image for $target, deploying"

git checkout --quiet --force -B main "$target"

if bash backend/deploy/deploy.sh "$target"; then
  echo "$target" > "$STATE/deployed"
  rm -f "$STATE/failed"
  echo "Deployed $target"
else
  echo "$target" > "$STATE/failed"
  echo "Deploy of $target failed. It will not be tried again until ~/.finmate/failed is deleted." >&2
  exit 1
fi
