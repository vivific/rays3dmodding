"""Build the installable add-on ZIP from the current source."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import ast
root = Path(__file__).resolve().parent
src = root / "rays_bridge"
with (src / "__init__.py").open(encoding="utf-8") as f:
    tree = ast.parse(f.read())
info = ast.literal_eval(tree.body[0].value)
version = "_".join(map(str, info["version"]))
out = root / f"Rays_Bridge_Addon_v{version}.zip"
with ZipFile(out, "w", ZIP_DEFLATED) as archive:
    for file in sorted(src.glob("*.py")):
        archive.write(file, file.relative_to(root).as_posix())
print(out.name)
