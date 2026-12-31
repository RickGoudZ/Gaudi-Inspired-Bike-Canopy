"""Keep the roof-a-rebuild skill in step with the design, and trial a new form.

    python roof.py check                      what changed since the record was accepted (exit 1 if anything)
    python roof.py accept "what and why"      store the current state in design.json, after SKILL.md is updated
    python roof.py hook                       check for the Stop hook in .claude/settings.json
    python roof.py form  <skeleton.json>      which hard-coded assumptions a new form breaks
    python roof.py trial <skeleton.json> <empty work folder>    run form -> flat panels on a copy, stop at first failure

check, accept, hook and form need only standard Python. trial needs solidworks/R01/.venv.
Nothing here writes inside solidworks/.
"""
import csv, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SW = HERE.parents[2] / "solidworks"
RECORD = HERE / "design.json"
TEXT = {".py", ".json", ".cs", ".ps1", ".md", ".csv", ".inc"}
MODEL = {".blend", ".sldprt", ".sldasm", ".step"}
SKIP = {".venv", "__pycache__"}
MADE = {"step", "lib", "parts", "panels", "log", "make", "pictures", "place"}      # written by the scripts of the revision, thousands of files


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def digest(p):
    try:
        data = p.read_bytes()
    except OSError as e:                      # e.g. open in SolidWorks, or not downloaded from OneDrive
        return "unreadable: " + type(e).__name__
    if p.suffix.lower() in TEXT:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:16]


def files():
    out = {}
    for folder, dirs, names in os.walk(SW):
        dirs[:] = [d for d in dirs if d not in SKIP | MADE]
        for n in names:
            p = Path(folder) / n
            if p.suffix.lower() in TEXT | MODEL and not n.startswith("~"):
                out[p.relative_to(SW).as_posix()] = digest(p)
    return dict(sorted(out.items()))


def area(q):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))) / 2e6


def arches(skeleton):
    P = load(skeleton)
    key = lambda p: tuple(round(c, 2) for c in p)
    n = Counter(map(key, P))
    brk = [i for i, p in enumerate(P) if abs(p[2]) < 1e-4 or n[key(p)] > 1]
    return [P[a:b + 1] for a, b in zip(brk, brk[1:]) if b > a]


def shape(skeleton):
    """The parts of a form that the scripts assume, in metres."""
    segs = arches(skeleton)
    r = lambda v: round(v, 2) + 0.0
    ends = [p for s in segs for p in (s[0], s[-1])]
    kinds = Counter()
    for s in segs:
        half = max(s[0][2], s[-1][2]) > 1e-3
        kinds["%s, span %.2f, top %.2f" % ("half arch" if half else "arch",
              ((s[0][0] - s[-1][0]) ** 2 + (s[0][1] - s[-1][1]) ** 2) ** .5, max(p[2] for p in s))] += 1
    return dict(arches=len(segs),
                feet=sorted({(r(p[0]), r(p[1])) for p in ends if abs(p[2]) < 1e-3}),
                hubs=sorted({(r(p[0]), r(p[1])) for p in ends if abs(p[2]) >= 1e-3}),
                kinds=dict(sorted(kinds.items())))


def facts(rev):
    """Numbers read from the design files, never typed by hand. rev maps each stage to its folder."""
    panels = load(SW / rev["panels"])
    links = load(SW / rev["clamps"])
    with open(SW / rev["collars"], newline="", encoding="utf-8") as f:
        kinds = Counter(r["Kind"] for r in csv.DictReader(f))
    kinds.pop("Seam", None)
    f = shape(SW / rev["form"])
    frame = load(SW / rev["frame"])
    f.update(panels=len(panels), panel_families=dict(sorted(Counter(k[0] for k in panels).items())),
             panel_area_m2=round(sum(area(p["outline"]) for p in panels.values()), 1),
             tubes=dict(sorted(Counter(a["size"] for a in frame).items())),
             seam_clamps=len(links), clamp_bolts=dict(sorted(Counter(l[4] for l in links).items())),
             clamped_seams=len({(l[1], l[2]) for l in links}),
             collars=sum(kinds.values()), collar_kinds=dict(sorted(kinds.items())),
             revisions=sorted(d.name for d in SW.iterdir() if d.is_dir() and re.fullmatch(r"R\d+", d.name)))
    return json.loads(json.dumps(f))


def choices(rec):
    return hashlib.sha256(json.dumps([rec["decisions"], rec["sources"]], sort_keys=True).encode()).hexdigest()[:16]


def differences(rec):
    out = []
    try:
        new = facts(rec["sources"])
    except (OSError, KeyError, ValueError) as e:
        return ["FACT cannot read the design: %s" % e]
    for k in sorted(set(new) | set(rec["facts"])):
        if new.get(k) != rec["facts"].get(k):
            out.append("FACT %s: %s -> %s" % (k, rec["facts"].get(k), new.get(k)))
    now, old = files(), rec["files"]
    for p in sorted(set(now) | set(old)):
        if now.get(p) != old.get(p):
            word = "new" if p not in old else "gone" if p not in now else \
                "unreadable" if now[p].startswith("unreadable") else "changed"
            out.append("FILE %s: %s" % (word, p))
    h = digest(HERE / "SKILL.md")
    if h != rec.get("skill"):
        out.append("SKILL.md was edited and not accepted yet")
    if choices(rec) != rec.get("choices"):
        out.append("DECISIONS or sources in design.json were edited and not accepted yet")
    return out


def check():
    rec = load(RECORD)
    d = differences(rec)
    print("\n".join(d) if d else "Skill matches the design. Last accepted %s." % rec["log"][-1]["date"])
    if d:
        print("\n%d difference(s). Update SKILL.md and design.json, then run: accept \"what and why\"" % len(d))
    return bool(d)


def hook():
    """Silent when clean. Hands each new set of differences to Claude once per session, then only tells the user."""
    given = json.load(sys.stdin)
    if not SW.exists():                       # a checkout without the design files
        return
    session = hashlib.sha256(str(given.get("session_id")).encode()).hexdigest()[:16]
    told = Path(tempfile.gettempdir()) / ("roof-a-hook-%s.txt" % session)
    d = differences(load(RECORD))
    if not d:
        told.unlink(missing_ok=True)
        return
    now = "\n".join(d)
    if given.get("stop_hook_active") or (told.exists() and told.read_text(encoding="utf-8") == now):
        print(json.dumps(dict(systemMessage="Roof A skill is behind the design: %d difference(s)." % len(d))))
        return
    told.write_text(now, encoding="utf-8")
    more = "\n... and %d more" % (len(d) - 20) if len(d) > 20 else ""
    print(json.dumps(dict(decision="block", reason="The Roof A design and the roof-a-rebuild skill differ:\n"
          + "\n".join(d[:20]) + more + "\nIf this design change is finished, follow 'Every task' step 3 in SKILL.md. "
          "If work is still going on, or you did not make the change, do not accept it: tell the user in one line and stop.")))


def accept(note):
    if len(note.split()) < 4:
        sys.exit("Say what changed and why, in at least four words.")
    rec = load(RECORD)
    d = differences(rec)
    if not d:
        sys.exit("Nothing to accept.")
    now = files()
    locked = [p for p, h in now.items() if h.startswith("unreadable")]
    if locked:
        sys.exit("Close these files first, they cannot be read: " + ", ".join(locked))
    rec["facts"], rec["files"], rec["skill"] = facts(rec["sources"]), now, digest(HERE / "SKILL.md")
    rec["choices"] = choices(rec)
    rec["log"].append(dict(date=datetime.date.today().isoformat(), note=note, facts=[x for x in d if x.startswith("FACT")]))
    RECORD.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Accepted %d difference(s)." % len(d))


def form(skeleton):
    new, old = json.loads(json.dumps(shape(skeleton))), load(RECORD)["facts"]
    diff = [k for k in ("arches", "feet", "hubs", "kinds") if new[k] != old[k]]
    for k in diff:
        print("%s\n  was %s\n  now %s" % (k, old[k], new[k]))
    if not diff:
        print("Class 0: same feet, hubs, spans and tops. The scripts' fixed values still hold.")
    elif diff == ["kinds"]:
        print("Class 1: heights changed, plan is the same.")
    elif new["arches"] == old["arches"] and len(new["feet"]) == len(old["feet"]) and len(new["hubs"]) == len(old["hubs"]):
        print("Class 2: plan changed, same number of arches, feet and hubs.")
    else:
        print("Class 3: different arch network.")
    return 0


FIT = """import json,sys,types,numpy as np
P=[types.SimpleNamespace(co=[*p,1.]) for p in json.load(open(sys.argv[1]))]
o=types.SimpleNamespace(matrix_world=np.eye(4),data=types.SimpleNamespace(splines=[types.SimpleNamespace(points=P)]))
sys.modules['bpy']=types.SimpleNamespace(data=types.SimpleNamespace(objects={'Gaudi_Inverted':o}))
s=sys.argv[2];sys.argv=[s,'--',sys.argv[3]];exec(compile(open(s).read(),s,'exec'),{'__name__':'__main__'})
"""


def trial(skeleton, work):
    work = Path(work).resolve()
    if work.is_relative_to(SW.resolve()):
        sys.exit("Use a work folder outside solidworks/.")
    if work.exists() and any(work.iterdir()):
        sys.exit("The work folder must be empty, so no old result can be mistaken for a new one.")
    py = SW / "R01/.venv/Scripts/python.exe"
    if not py.exists():
        sys.exit("Missing %s" % py)
    for d in ("", "R01", "R04", "R05"):       # code only: every result must be made by this run
        (work / d).mkdir(parents=True, exist_ok=True)
        for p in (SW / d).glob("*.py"):
            shutil.copy(p, work / d)
    shutil.copy(SW / "R01/faces.json", work / "R01")
    for d in ("R04", "R05"):
        shutil.copy(skeleton, work / d / "skeleton.json")
    (work / "fit_stub.py").write_text(FIT)
    steps = [("fit arcs", "", ["fit_stub.py", "R04/skeleton.json", "fit_arches.py", "arches.json"], "arches.json"),
             ("lift secondary arches", "", ["fit_declustered_arches.py", "arches.json", "arches_declustered.json", "critical_points.json"], "critical_points.json"),
             ("straighten crossings", "R04", ["straight.py"], "R04/arches_declustered.json"),
             ("panel network", "R05", ["net.py"], None),
             ("snap panels to arches", "R05", ["layout.py"], None),
             ("cut panels", "R05", ["panels.py"], "R05/fit.json")]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for name, d, cmd, made in steps:
        if name == "panel network":
            shutil.copy(work / "R04/arches_declustered.json", work / "R05")
        r = subprocess.run([str(py), *cmd], cwd=work / d, env=env, capture_output=True, text=True)
        if r.returncode or (made and not (work / made).exists()):
            print("STOP at '%s' (%s):\n%s" % (name, cmd[0], (r.stderr or r.stdout)[-900:]))
            return 1
        print("ok  ", name)
    n, want = len(load(work / "R05/fit.json")), load(RECORD)["facts"]["panels"]
    print("%d of %d panels cut. These are raw cuts: collar seats, clamps and slide-in order are not checked." % (n, want))
    return n != want


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        run = {"check": check, "accept": accept, "hook": hook, "form": form, "trial": trial}[a[0]]
        code = run(*a[1:])
    except (IndexError, KeyError, TypeError) as e:
        if a and a[0] in ("check", "form", "trial") and not isinstance(e, TypeError):
            raise
        sys.exit(__doc__)
    sys.exit(int(code or 0))
