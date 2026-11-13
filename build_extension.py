"""Bundle blender_addon + solver into dist/gaudi_chains.zip. Install it via Edit > Preferences > Get Extensions > Install from Disk."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist" / "gaudi_chains.zip"


def build():
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in (ROOT / "blender_addon").rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(ROOT / "blender_addon"))
        for f in (ROOT / "solver").rglob("*.py"):
            z.write(f, f.relative_to(ROOT))
    return OUT


if __name__ == "__main__":
    print(build())
