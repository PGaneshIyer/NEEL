#!/bin/bash
# NEEL contract walk-through on the laptop side (no VASP needed). See examples/README.md.
set -eo pipefail
cd "$(dirname "$0")/.."
: "${VASP_PP_PATH:?set VASP_PP_PATH to the PAW directory (POTCARs are assembled locally, never committed)}"
echo "== 1. prepare: request table -> run dirs + manifest"
python3 neel.py prepare examples/request_example.csv --out batch/example_runs.txt --force
echo "== 2. status"
python3 neel.py status batch/example_runs.txt
echo "== 3. parse a finished run (results.csv columns)"
echo runs/light/Nd/new-Cm/CoFe6NdY_lre/relax > /tmp/neel_finished.txt
python3 neel.py parse /tmp/neel_finished.txt --out examples/results_example.csv
echo "== done: batch/example_runs.txt, batch/example_runs_request.csv, examples/results_example.csv"
