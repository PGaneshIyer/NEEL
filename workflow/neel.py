#!/usr/bin/env python3
"""neel - NERSC Execution Engine for Lattice calculations. The four verbs of docs/NEEL_CONTRACT.md (MENTOR repo),
wrapping the scripts that already run the campaign. MENTOR calls this; it never reads an OUTCAR itself.

  neel prepare REQUEST.csv [--out batch/<group>_runs.txt]   request table -> run dirs + manifest (fc_relax, pair_locked)
  neel submit  MANIFEST [--nodes N --walltime HH:MM:SS --qos regular]   packed job via submit_batch.sh (NERSC only)
  neel pull    [--mirror]                                    sync_results.sh (laptop side)
  neel parse   MANIFEST [--out results.csv]                  one results row per run dir (contract columns)
  neel status  MANIFEST                                      per-run state from files on disk
  neel continue MANIFEST                                     CONTCAR->POSCAR, archive outputs, write <manifest>.cont
  neel release MANIFEST                                      release_batch.py on the locked statics in the manifest
Other calc types (tc_static, hull_static, elem_ref, soc_pair, mlip_relax) still go through their dedicated scripts
(tc_mapping.py --make, dft_hull.py --make, ...) until folded in here.
"""
import argparse, csv, json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT = "# neel-contract v1"
M_INIT = {"Fe": 2.5, "Co": 1.5, "Mn": 2.5, "Ni": 0.5, "Gd": 7.0}
M_NUP = {"Fe": 2.2, "Co": 1.3, "Mn": 2.5, "Ni": 0.5, "Gd": 7.0}
TM = {"Fe", "Co", "Mn", "Ni"}

def read_table(p):
    rows = [l for l in open(p) if not l.startswith("#")]
    return list(csv.DictReader(rows))

def sh(cmd, cwd=HERE):
    print("+", cmd); return subprocess.call(cmd, shell=True, cwd=cwd)

# ---------------------------------------------------------------- prepare
def prepare(A):
    from pymatgen.core import Structure
    from pymatgen.io.vasp import Kpoints, Poscar
    import make_inputs as MI, build_campaign as BC
    reqs = read_table(A.request); made = []; echo = []
    for r in reqs:
        s = Structure.from_file(os.path.join(HERE, r["structure"]))
        calc, cfg, re_el = r["calc"], r.get("config", ""), r["re_el"]
        group = r.get("group") or "custom"
        d = os.path.join(HERE, "runs", group, r["req_id"] + ("_" + cfg if cfg else ""))
        if os.path.isfile(os.path.join(d, "OUTCAR")) and "General timing" in open(os.path.join(d, "OUTCAR"), errors="replace").read()[-5000:] and not A.force:
            print(f"  {r['req_id']:<12} cached"); echo.append({**r, "run_dir": os.path.relpath(d, HERE)}); continue
        os.makedirs(d, exist_ok=True)
        p = Poscar(s.get_sorted_structure()); p.write_file(os.path.join(d, "POSCAR"))
        Kpoints.automatic_density(s, int(r.get("kppa") or 8000)).write_file(os.path.join(d, "KPOINTS"))
        order = list(zip(p.site_symbols, p.natoms)); encut = int(r.get("encut") or 520)
        mi = dict(M_INIT); mi.update({k: float(v) for k, v in (kv.split(":") for kv in (r.get("magmom_init") or "").split(",") if kv)})
        if calc == "fc_relax":
            mm = [0.0 if el == re_el else mi.get(el, 0.0) for el, _ in order]
            inc = {"SYSTEM": f"{r['req_id']} {re_el} f-in-core relax", "PREC": "Accurate", "ENCUT": encut, "EDIFF": 1e-6, "NELM": 200, "ALGO": "Normal",
                   "ISMEAR": 1, "SIGMA": 0.2, "ISPIN": 2, "MAGMOM": "  ".join(f"{n}*{m:.2f}" for (_, n), m in zip(order, mm)), "LORBIT": 11, "LASPH": True,
                   "LMAXMIX": 4, "LREAL": False, "LWAVE": False, "LCHARG": False, "KPAR": 4, "IBRION": 2, "ISIF": 3, "NSW": 80, "EDIFFG": -0.02, "POTIM": 0.3}
            pot = {el: BC.POTCAR_MAP[el] for el, _ in order}
        elif calc == "pair_locked":
            sign = -1 if cfg == "ferri" else 1
            mm = [sign * mi["Gd"] if el == "Gd" else mi.get(el, 0.0) for el, _ in order]
            nup = float(r["nupdown"]) if r.get("nupdown") else round(sum((sign * M_NUP["Gd"] if el == "Gd" else M_NUP.get(el, 0.0)) * n for el, n in order))
            inc = {"SYSTEM": f"{r['req_id']} Gd {cfg} locked", "PREC": "Accurate", "ENCUT": encut, "EDIFF": 1e-5, "NELM": 200, "ALGO": "Normal", "ISMEAR": 1, "SIGMA": 0.2,
                   "ISPIN": 2, "MAGMOM": "  ".join(f"{n}*{m:.2f}" for (_, n), m in zip(order, mm)), "LORBIT": 11, "LASPH": True, "LMAXMIX": 6, "LDAU": True, "LDAUTYPE": 2,
                   "LDAUL": " ".join("3" if el == "Gd" else "-1" for el, _ in order), "LDAUU": " ".join("6.70" if el == "Gd" else "0.00" for el, _ in order),
                   "LDAUJ": " ".join("0.70" if el == "Gd" else "0.00" for el, _ in order), "LDAUPRINT": 1, "LREAL": False, "LWAVE": True, "LCHARG": True, "KPAR": 4,
                   "IBRION": -1, "NSW": 0, "AMIX": 0.2, "BMIX": 0.0001, "AMIX_MAG": 0.8, "BMIX_MAG": 0.0001, "ISTART": 0, "ICHARG": 2, "NUPDOWN": nup}
            pot = {el: ("Gd" if el == "Gd" else BC.POTCAR_MAP[el]) for el, _ in order}
        else:
            print(f"  {r['req_id']:<12} calc={calc} not handled by neel prepare yet - use its dedicated script"); continue
        MI.write_incar(os.path.join(d, "INCAR"), inc)
        ok = MI.assemble_potcar(order, pot, d)
        json.dump(r, open(os.path.join(d, "request.json"), "w"))
        made.append(os.path.relpath(d, HERE)); echo.append({**r, "run_dir": made[-1]})
        print(f"  {r['req_id']:<12} {calc:<12} {cfg:<6} {len(s):3d} atoms  POTCAR ok={ok}")
    out = A.out or os.path.join(HERE, "batch", f"{reqs[0].get('group') or 'custom'}_runs.txt")
    open(out, "w").write("\n".join(made) + "\n")
    with open(os.path.splitext(out)[0] + "_request.csv", "w", newline="") as f:
        f.write(CONTRACT + "\n"); w = csv.DictWriter(f, fieldnames=list(echo[0].keys())); w.writeheader(); w.writerows(echo)
    print(f"{len(made)} runs -> {os.path.relpath(out, HERE)}")

# ---------------------------------------------------------------- parse
def _outcar_numbers(d):
    oc = os.path.join(d, "OUTCAR")
    row = {"status": "not_started"}
    if not os.path.isfile(oc):
        return row
    t = open(oc, errors="replace").read()
    e = re.findall(r"energy\(sigma->0\)\s*=\s*(-?\d+\.\d+)", t)
    row["E0_eV"] = float(e[-1]) if e else None
    row["status"] = "finished" if "General timing and accounting" in t else "killed"
    row["ionic_steps"] = len(re.findall(r"free  energy\s+TOTEN", t))
    v = re.findall(r"volume of cell :\s+(\d+\.\d+)", t); row["volume_A3"] = float(v[-1]) if v else None
    p = re.findall(r"external pressure =\s+(-?\d+\.\d+) kB", t); row["pressure_kB"] = float(p[-1]) if p else None
    m = re.findall(r"number of electron\s+\S+\s+magnetization\s+(-?\d+\.\d+)", t); row["total_moment_uB"] = float(m[-1]) if m else None
    row["constrained"] = "NUPDOWN" in open(os.path.join(d, "INCAR")).read()
    row["warnings"] = ";".join(w for w, pat in (("ZBRENT", "ZBRENT"), ("NELM_REACHED", "NELM"), ("WALLTIME", "DUE TO TIME LIMIT")) if pat in t[-20000:])
    # site moments (last magnetization (x) block)
    blk = t.rfind("magnetization (x)")
    if blk > 0:
        from pymatgen.core import Structure
        s = Structure.from_file(os.path.join(d, "POSCAR")); els = [sp.symbol for sp in s.species]
        hdr = t[blk:].splitlines()[2].split()                 # "# of ion s p d [f] tot": take the l-channels, not tot
        nch = len(hdr) - 4                                      # header "# of ion s p d [f] tot" -> 3 or 4 channels
        lines = t[blk:].splitlines()[4:4 + len(els)]
        try:
            site = [[els[i]] + [float(x) for x in l.split()[1:1 + nch]] + ([0.0] if nch == 3 else []) for i, l in enumerate(lines)]
            row["site_moments"] = json.dumps(site)
            tm = [sum(x[1:]) for x in site if x[0] in TM]; re_ = [x for x in site if x[0] not in TM and x[0] not in {"B", "C", "N", "H", "Al", "Si", "Sb", "Ge", "Sn", "Ti", "V", "Zr", "Nb", "Hf", "Ta", "W", "Mo", "Cr", "Y", "Lu", "Sc"}]
            row["tm_moment_total_uB"] = round(sum(tm), 3); row["tm_moment_avg_uB"] = round(sum(tm) / len(tm), 3) if tm else None
            if re_:
                row["re_moment_avg_uB"] = round(sum(sum(x[1:]) for x in re_) / len(re_), 3); row["re_spd_avg_uB"] = round(sum(sum(x[1:4]) for x in re_) / len(re_), 4)
        except Exception:
            pass
    return row

def parse(A):
    dirs = [l.strip() for l in open(A.manifest) if l.strip()]
    rows = []
    for d in dirs:
        full = os.path.join(HERE, d); req = json.load(open(os.path.join(full, "request.json"))) if os.path.isfile(os.path.join(full, "request.json")) else {}
        row = {"req_id": req.get("req_id", os.path.basename(d)), "config": req.get("config", os.path.basename(d) if os.path.basename(d) in ("fm", "ferri") else ""), "calc": req.get("calc", ""), "run_dir": d}
        try:
            from pymatgen.core import Structure
            s = Structure.from_file(os.path.join(full, "POSCAR")); row["formula"] = s.composition.formula.replace(" ", ""); row["n_atoms"] = len(s)
        except Exception:
            pass
        row.update(_outcar_numbers(full)); rows.append(row)
    cols = ["req_id", "config", "calc", "run_dir", "formula", "n_atoms", "status", "ionic_steps", "E0_eV", "constrained", "volume_A3", "pressure_kB", "total_moment_uB", "tm_moment_total_uB", "tm_moment_avg_uB", "re_moment_avg_uB", "re_spd_avg_uB", "site_moments", "warnings"]
    out = A.out or os.path.splitext(A.manifest)[0] + "_results.csv"
    with open(out, "w", newline="") as f:
        f.write(CONTRACT + "\n"); w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(f"  {r['req_id']:<14} {r.get('config',''):<6} {r['status']:<11} E0={r.get('E0_eV')}  V={r.get('volume_A3')}  mTM={r.get('tm_moment_total_uB')}  re_spd={r.get('re_spd_avg_uB')}")
    print(f"wrote {os.path.relpath(out, HERE)}")

def status(A):
    for d in [l.strip() for l in open(A.manifest) if l.strip()]:
        print(f"  {d:<60} {_outcar_numbers(os.path.join(HERE, d))['status']}")

def cont(A):
    import shutil
    keep = []
    for d in [l.strip() for l in open(A.manifest) if l.strip()]:
        full = os.path.join(HERE, d)
        if _outcar_numbers(full)["status"] == "finished":
            continue
        if os.path.getsize(os.path.join(full, "CONTCAR")) > 0 if os.path.isfile(os.path.join(full, "CONTCAR")) else False:
            shutil.copy(os.path.join(full, "CONTCAR"), os.path.join(full, "POSCAR"))
        n = len([f for f in os.listdir(full) if f.startswith("OUTCAR_")]) + 1
        for f in ("OUTCAR", "OSZICAR", "vasp.log"):
            if os.path.isfile(os.path.join(full, f)):
                os.rename(os.path.join(full, f), os.path.join(full, f"{f}_{n:02d}"))
        keep.append(d)
    out = A.manifest + ".cont"; open(out, "w").write("\n".join(keep) + "\n"); print(f"{len(keep)} runs to continue -> {out}")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="verb", required=True)
    p = sub.add_parser("prepare"); p.add_argument("request"); p.add_argument("--out"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("submit"); p.add_argument("manifest"); p.add_argument("--nodes", type=int, default=4); p.add_argument("--walltime", default="03:00:00"); p.add_argument("--qos", default="regular"); p.add_argument("--account", default=os.environ.get("NERSC_ACCOUNT", "m2113"))
    p = sub.add_parser("pull"); p.add_argument("--mirror", action="store_true")
    p = sub.add_parser("parse"); p.add_argument("manifest"); p.add_argument("--out")
    p = sub.add_parser("status"); p.add_argument("manifest")
    p = sub.add_parser("continue"); p.add_argument("manifest")
    p = sub.add_parser("release"); p.add_argument("manifest")
    A = ap.parse_args()
    if A.verb == "prepare": prepare(A)
    elif A.verb == "submit": sys.exit(sh(f"NERSC_ACCOUNT={A.account} MANIFEST={A.manifest} PACK_NODES={A.nodes} WALLTIME={A.walltime} QOS={A.qos} ./submit_batch.sh"))
    elif A.verb == "pull": sys.exit(sh("bash sync_results.sh" + (" --mirror" if A.mirror else "")))
    elif A.verb == "parse": parse(A)
    elif A.verb == "status": status(A)
    elif A.verb == "continue": cont(A)
    elif A.verb == "release": sys.exit(sh(f"python3 release_batch.py --dirs $(cat {A.manifest})"))

if __name__ == "__main__":
    main()
