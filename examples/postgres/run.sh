#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD:$PWD/examples/postgres"
exec python3 examples/postgres/test_postgres.py
