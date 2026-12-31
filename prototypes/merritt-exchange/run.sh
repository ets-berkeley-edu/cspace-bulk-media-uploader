#!/usr/bin/env bash
# The Merritt exchange prototype, on this machine only (README.md).
#   ./run.sh                    run every case, print the ledger, stop
#   ./run.sh --keep             the same, then keep the ledger page open at http://localhost:5780
#   ./run.sh --tiffs FOLDER     send your own TIFFs to the fake Merritt instead
#   ./run.sh test [options]     the tests (pytest)
# The first run makes .venv here from the BMU's own pinned test requirements, which takes a minute or so.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
requirements="$here/../../backend/requirements-dev.txt"
stamp="$here/.venv/requirements-dev.txt"
if ! cmp -s "$requirements" "$stamp"; then
  echo "Setting up .venv…" >&2
  python3.11 -m venv --clear "$here/.venv"
  "$here/.venv/bin/pip" install --quiet --disable-pip-version-check --require-hashes -r "$requirements"
  cp "$requirements" "$stamp"
fi
export PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}"
if [ "${1:-}" = test ]; then
  shift
  cd "$here"
  exec "$here/.venv/bin/python" -m pytest -q -n auto "$@"
fi
exec "$here/.venv/bin/python" -m merritt_poc.demo "$@"
