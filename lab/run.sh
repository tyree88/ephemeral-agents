#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
image=$(docker build -q - < lab/Dockerfile)
exec docker run --rm --init --network none --read-only --tmpfs /tmp:mode=1777,size=128m \
  -v "$PWD/lab:/app/lab:ro" -v "$PWD/tests:/app/tests:ro" \
  -v "$PWD/authorization.py:/app/authorization.py:ro" "$image" "$@"
