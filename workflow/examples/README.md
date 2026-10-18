# NEEL examples: how MENTOR (or a person) drives NEEL

NEEL is driven through two tables and a handful of verbs (`docs/NEEL_CONTRACT.md` in the MENTOR repo).
`run_example.sh` exercises the laptop-side half without VASP:

1. `neel prepare examples/request_example.csv` turns three request rows (an f-in-core relax and a locked
   Gd fm/ferri pair) into run directories under `runs/example/` and a manifest `batch/example_runs.txt`.
2. `neel status batch/example_runs.txt` reports them as `not_started`.
3. `neel parse` on an already-finished run shows the results table NEEL hands back; MENTOR turns those numbers
   into h, Ms and the exchange gap (see `mentor/examples/mentor_to_neel.py` in the MENTOR repo).

On Perlmutter the same manifest goes through `neel submit batch/example_runs.txt --nodes 1 --walltime 02:00:00`
and, after the job, `neel parse batch/example_runs.txt`. Transfer is `push_new_runs.sh runs/example batch/example_runs.txt`
(laptop -> NERSC, inputs only) and `neel pull --mirror` (NERSC -> laptop, outputs).
```
VASP_PP_PATH=/path/to/potpaw_PBE.64 bash examples/run_example.sh
```
