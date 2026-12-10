#!/usr/bin/env python3
"""Sb-mediated coupling test batch (Palazzese et al. arXiv:2610.20883): does a spin-polarised Sb 5p bridge flip the
sign of the RE-TM coupling, and does the one-calculation label see it?  HELD until the user says push.

runs/sb/R3Fe3Sb7/   the real compound, MP mp-aaacqvvv geometry (P6_3/m, 26 atoms)
    Gd/{fm,ferri}   4f-valence Gd pair, NUPDOWN-locked statics (campaign protocol; release_batch.py afterwards):
                    dE sign + magnitude on the Gd scale, compared with the 1582*h law
    Nd/relax        Nd_3 f-in-core ISIF=3 relax: sign of the TM-tied 5d polarisation h directly (the paper's method)
    Ho/relax        Ho_3 f-in-core relax: Fe moments + volume for the Ho analogue's Ms (free-ion Ho added with the
                    sign the Gd pair gives)
runs/sb/Fe11Sb/     Fe-rich antimonide from the pool (GdFe11Sb_gen_Imm2 -> 1:12 with Sb on the 8i-like site)
    Gd/{fm,ferri}, Nd/relax
runs/sb/Fe12B2Sb/   Gd3Fe12B2Sb_gen_Cmmm (pool cell 35beda370e with Nd->Gd)
    Gd/{fm,ferri}
9 runs -> batch/sb_runs.txt.  Needs VASP_PP_PATH for POTCAR assembly.

--phosphides: the 1997 precedent (Reehuis et al., J. Alloys Compd. 261, 1) in Zr2Fe12P7-type Ln2Co12P7, Nd antiparallel
and Ho parallel to Co by neutron diffraction. runs/p/<cell>/: Nd2Co12P7 (Gd pair + Nd relax), Ho2Co12P7 (Ho relax),
Nd2Fe12P7 (Gd pair + Nd relax; the Fe analogue, MP hull 0). 8 runs -> batch/p_runs.txt.
"""
import json, os
import numpy as np
from pymatgen.core import Structure
from pymatgen.io.vasp import Kpoints, Poscar
import make_inputs as MI, build_campaign as BC
HERE = os.path.dirname(os.path.abspath(__file__))
M_INIT = {"Fe": 2.5, "Co": 1.5, "Gd": 7.0}
M_NUP = {"Fe": 2.2, "Co": 1.3, "Gd": 7.0}             # for the NUPDOWN lock (Fe in antimonides ~1.5-2.6)

def write_run(s, d, mode, re_el, config=None):
    os.makedirs(d, exist_ok=True)
    p = Poscar(s.get_sorted_structure()); p.write_file(os.path.join(d, "POSCAR"))
    Kpoints.automatic_density(s, 8000).write_file(os.path.join(d, "KPOINTS"))
    order = list(zip(p.site_symbols, p.natoms))
    name = os.path.basename(os.path.dirname(os.path.dirname(d)))
    if mode == "pair":
        sign = -1 if config == "ferri" else 1
        mm = [sign * M_INIT["Gd"] if el == "Gd" else M_INIT.get(el, 0.0) for el, _ in order]
        nup = round(sum((sign * M_NUP["Gd"] if el == "Gd" else M_NUP.get(el, 0.0)) * n for (el, n), _ in zip(order, mm)))
        inc = {"SYSTEM": f"{name} Gd {config} Sb-bridge test (locked)", "PREC": "Accurate", "ENCUT": 520, "EDIFF": 1e-5, "NELM": 200,
               "ALGO": "Normal", "ISMEAR": 1, "SIGMA": 0.2, "ISPIN": 2, "MAGMOM": "  ".join(f"{n}*{m:.2f}" for (_, n), m in zip(order, mm)),
               "LORBIT": 11, "LASPH": True, "LMAXMIX": 6, "LDAU": True, "LDAUTYPE": 2,
               "LDAUL": " ".join("3" if el == "Gd" else "-1" for el, _ in order), "LDAUU": " ".join("6.70" if el == "Gd" else "0.00" for el, _ in order),
               "LDAUJ": " ".join("0.70" if el == "Gd" else "0.00" for el, _ in order), "LDAUPRINT": 1, "LREAL": False, "LWAVE": True, "LCHARG": True,
               "KPAR": 4, "IBRION": -1, "NSW": 0, "AMIX": 0.2, "BMIX": 0.0001, "AMIX_MAG": 0.8, "BMIX_MAG": 0.0001, "ISTART": 0, "ICHARG": 2, "NUPDOWN": nup}
    else:   # f-in-core relax, light-RE protocol
        mm = [0.0 if el == re_el else M_INIT.get(el, 0.0) for el, _ in order]
        inc = {"SYSTEM": f"{name} {re_el} f-in-core relax Sb-bridge test", "PREC": "Accurate", "ENCUT": 520, "EDIFF": 1e-6, "NELM": 200,
               "ALGO": "Normal", "ISMEAR": 1, "SIGMA": 0.2, "ISPIN": 2, "MAGMOM": "  ".join(f"{n}*{m:.2f}" for (_, n), m in zip(order, mm)),
               "LORBIT": 11, "LASPH": True, "LMAXMIX": 4, "LREAL": False, "LWAVE": False, "LCHARG": False, "KPAR": 4,
               "IBRION": 2, "ISIF": 3, "NSW": 80, "EDIFFG": -0.02, "POTIM": 0.3}
    MI.write_incar(os.path.join(d, "INCAR"), inc)
    ok = MI.assemble_potcar(order, {el: BC.POTCAR_MAP[el] for el, _ in order}, d)
    print(f"  {os.path.relpath(d, HERE):<40} {len(s):2d} atoms  POTCAR ok={ok}" + (f"  NUPDOWN={inc['NUPDOWN']}" if 'NUPDOWN' in inc else ""))
    return os.path.relpath(d, HERE)

def swap(s, a, b):
    t = s.copy(); t.replace_species({a: b}); return t

def phosphides():
    made = []; base = os.path.join(HERE, "runs", "p"); S = os.path.join(HERE, "structures", "phosphides")
    nd_co = Structure.from_file(os.path.join(S, "Nd2Co12P7.cif")); ho_co = Structure.from_file(os.path.join(S, "Ho2Co12P7.cif"))
    nd_fe = Structure.from_file(os.path.join(S, "Nd2Fe12P7.cif"))
    for name, s in (("Nd2Co12P7", nd_co), ("Nd2Fe12P7", nd_fe)):
        for c in ("fm", "ferri"):
            made.append(write_run(swap(s, "Nd", "Gd"), os.path.join(base, name, "Gd", c), "pair", "Gd", c))
        made.append(write_run(s, os.path.join(base, name, "Nd", "relax"), "fc", "Nd"))
    made.append(write_run(ho_co, os.path.join(base, "Ho2Co12P7", "Ho", "relax"), "fc", "Ho"))
    made.append(write_run(swap(nd_co, "Nd", "Ho"), os.path.join(base, "Nd2Co12P7", "Ho_on_Nd_cell", "relax"), "fc", "Ho"))
    out = os.path.join(HERE, "batch", "p_runs.txt"); open(out, "w").write("\n".join(made) + "\n")
    print(f"{len(made)} runs -> batch/p_runs.txt")

def main():
    import sys
    if "--phosphides" in sys.argv:
        return phosphides()
    made = []
    base = os.path.join(HERE, "runs", "sb")
    nd = Structure.from_file(os.path.join(HERE, "analysis", "omatg", "Nd3Fe3Sb7_mp.cif"))
    for cfg in (("R3Fe3Sb7", nd),):
        name, s = cfg
        for c in ("fm", "ferri"):
            made.append(write_run(swap(s, "Nd", "Gd"), os.path.join(base, name, "Gd", c), "pair", "Gd", c))
        made.append(write_run(s, os.path.join(base, name, "Nd", "relax"), "fc", "Nd"))
        made.append(write_run(swap(s, "Nd", "Ho"), os.path.join(base, name, "Ho", "relax"), "fc", "Ho"))
    s = Structure.from_file(os.path.join(HERE, "runs-pool", "f7c2453d14", "POSCAR_mace"))          # NdFe11Sb (MACE-relaxed)
    for c in ("fm", "ferri"):
        made.append(write_run(swap(s, "Nd", "Gd"), os.path.join(base, "Fe11Sb", "Gd", c), "pair", "Gd", c))
    made.append(write_run(s, os.path.join(base, "Fe11Sb", "Nd", "relax"), "fc", "Nd"))
    s = Structure.from_file(os.path.join(HERE, "runs-pool", "35beda370e", "POSCAR_mace"))          # Nd3Fe12B2Sb
    for c in ("fm", "ferri"):
        made.append(write_run(swap(s, "Nd", "Gd"), os.path.join(base, "Fe12B2Sb", "Gd", c), "pair", "Gd", c))
    out = os.path.join(HERE, "batch", "sb_runs.txt")
    open(out, "w").write("\n".join(made) + "\n")
    print(f"{len(made)} runs -> batch/sb_runs.txt  (HOLD: do not push until told)")

if __name__ == "__main__":
    main()
