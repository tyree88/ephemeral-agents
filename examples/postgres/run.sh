#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD:$PWD/examples/postgres"
exec python3 -m unittest discover -s examples/postgres -v
