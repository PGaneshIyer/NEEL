#!/usr/bin/env python3
"""p-bridge part of DFT wave 3.  HELD until the user says push.

R3Fe3Sb7 (P6_3/m, 26 atoms) for every rare earth that passed the MACE hull:
  runs/sb3/R3Fe3Sb7/<R>/relax        R = Sm, Gd, Tb, Dy, Er   f-in-core ISIF=3 relax from the MACE cell
                                     (Nd and Ho exist in runs/sb): volume, Fe moment, energy for the DFT hull,
                                     TM-tied 5d label
  runs/sb3/R3Fe3Sb7/Gd@Ho/{fm,ferri} Gd pair in the VASP-relaxed Ho cell (606 A^3): the gap at the heavy-RE volume
  runs/sb3/R3Fe3Sb7/Gd@Gd/{fm,ferri} Gd pair in the MACE Gd cell (614 A^3); with the existing pair at 648 A^3 this
                                     gives the volume dependence used to scale to Tb, Dy, Ho, Er
  runs/sb3/R3Fe3Sb7/Gd/afm_c         Fe layers z=1/4 and 3/4 antiparallel, Gd parallel (MP cell of the first pair)
  runs/sb3/R3Fe3Sb7/Gd/afm_tri       two Fe up, one down in each Fe triangle
                                     -> is the ferromagnetic Fe sublattice assumed so far the ground state?
Sn in the RE shell of an Fe-rich cell (compose_search p-ligand track, near the MACE hull):
  runs/sb3/Nd2Fe16SnC3/Nd/relax, runs/sb3/NdScFe15SiSnC3/Nd/relax   f-in-core label
13 runs -> batch/pbridge_wave3_runs.txt.   The nine NUPDOWN releases of batch/release_pbridge.txt stay a separate step.
Needs VASP_PP_PATH.
"""
import csv, os, re, shutil
from pymatgen.core import Structure
import generate_sb_batch as SB, build_campaign as BC
HERE = os.path.dirname(os.path.abspath(__file__))
MENTOR = os.environ.get("MENTOR_DIR", os.path.join(os.path.dirname(os.path.dirname(HERE)), "mentor", "mentor"))
base = os.path.join(HERE, "runs", "sb3")
made = []
ho = Structure.from_file(os.path.join(HERE, "runs", "sb", "R3Fe3Sb7", "Ho", "relax", "CONTCAR"))
for r in ("Sm", "Gd", "Tb", "Dy", "Er"):
    s = Structure.from_file(os.path.join(MENTOR, "runs-light", "R3Fe3Sb7", r, "CONTCAR_mace"))
    old = BC.POTCAR_MAP["Gd"]
    if r == "Gd":
        BC.POTCAR_MAP["Gd"] = "Gd_3"                      # f-in-core here, like every other relax of the series
    made.append(SB.write_run(s, os.path.join(base, "R3Fe3Sb7", r, "relax"), "fc", r))
    BC.POTCAR_MAP["Gd"] = old
gd_mace = Structure.from_file(os.path.join(MENTOR, "runs-light", "R3Fe3Sb7", "Gd", "CONTCAR_mace"))
for tag, s in (("Gd@Ho", SB.swap(ho, "Ho", "Gd")), ("Gd@Gd", gd_mace)):
    for c in ("fm", "ferri"):
        made.append(SB.write_run(s, os.path.join(base, "R3Fe3Sb7", tag, c), "pair", "Gd", c))
# antiferromagnetic Fe arrangements on the cell of the first pair
src = os.path.join(HERE, "runs", "sb", "R3Fe3Sb7", "Gd", "fm")
s0 = Structure.from_file(os.path.join(src, "POSCAR"))
fe = [i for i, sp in enumerate(s0.species) if sp.symbol == "Fe"]
z = [s0[i].frac_coords[2] % 1 for i in fe]
layer = [0 if abs(v - min(z)) < 0.1 else 1 for v in z]
pat = {"afm_c": [2.5 if l == 0 else -2.5 for l in layer], "afm_tri": []}
cnt = {0: 0, 1: 0}
for l in layer:
    pat["afm_tri"].append(-2.5 if cnt[l] == 0 else 2.5); cnt[l] += 1
for name, mfe in pat.items():
    d = os.path.join(base, "R3Fe3Sb7", "Gd", name); os.makedirs(d, exist_ok=True)
    for f in ("POSCAR", "KPOINTS", "POTCAR", "POTCAR.spec"):
        if os.path.isfile(os.path.join(src, f)):
            shutil.copy(os.path.join(src, f), os.path.join(d, f))
    nup = round(6 * 7.0 + sum(2.2 if m > 0 else -2.2 for m in mfe))
    out = []
    for line in open(os.path.join(src, "INCAR")):
        if line.startswith("MAGMOM"):
            line = "MAGMOM = 6*7.00  " + " ".join(f"{m:.2f}" for m in mfe) + "  14*0.00\n"
        elif line.startswith("NUPDOWN"):
            line = f"NUPDOWN = {nup}\n"
        elif line.startswith("SYSTEM"):
            line = f"SYSTEM = R3Fe3Sb7 Gd {name} Fe arrangement test (locked)\n"
        out.append(line)
    open(os.path.join(d, "INCAR"), "w").writelines(out)
    print(f"  {os.path.relpath(d, HERE):<40} {len(s0):2d} atoms  Fe pattern {mfe}  NUPDOWN={nup}")
    made.append(os.path.relpath(d, HERE))
pool = {(r["formula"], r["spacegroup"]): r for r in csv.DictReader(open(os.path.join(MENTOR, "analysis", "pool", "pool.csv"))) if r["source"] == "compose"}
for (form, sg), tag in ((("Nd2Fe16SnC3", "2"), "Nd2Fe16SnC3"), (("NdScFe15SiSnC3", "8"), "NdScFe15SiSnC3")):
    s = Structure.from_file(os.path.join(MENTOR, pool[(form, sg)]["poscar"]))
    made.append(SB.write_run(s, os.path.join(base, tag, "Nd", "relax"), "fc", "Nd"))
open(os.path.join(HERE, "batch", "pbridge_wave3_runs.txt"), "w").write("\n".join(made) + "\n")
print(f"{len(made)} runs -> batch/pbridge_wave3_runs.txt  (HOLD: do not push until told)")
