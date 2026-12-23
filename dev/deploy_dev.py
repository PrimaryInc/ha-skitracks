"""Copy the integration to Home Assistant as a separate "skitracks_dev" integration.

The dev copy has its own domain, card (custom:skitracks-card-dev), websocket commands, storage,
entities and event, so it runs beside the released one without touching it.

    python3 dev/deploy_dev.py [/Volumes/config]

Python changes need a Home Assistant restart. Card-only changes only need a browser refresh.
"""
import json, pathlib, sys

SRC = pathlib.Path(__file__).resolve().parent.parent / "custom_components/skitracks"
CONFIG = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/Volumes/config")
DST = CONFIG / "custom_components/skitracks_dev"

# (file name pattern, old, new). Every "old" must be found, so a rename cannot be silently missed.
RENAMES = [
    ("const.py", 'DOMAIN = "skitracks"', 'DOMAIN = "skitracks_dev"'),
    ("const.py", '"skitracks_preparing"', '"skitracks_dev_preparing"'),
    ("__init__.py", '"skitracks/', '"skitracks_dev/'),
    ("__init__.py", "/skitracks-card.js", "/skitracks-card-dev.js"),
    ("__init__.py", '"frontend" / "skitracks-card.js"', '"frontend" / "skitracks-card-dev.js"'),
    # Storage keys first, or this would also rename the new tag.
    ("skitracks-card.js", '"skitracks-card-', '"skitracks-dev-card-'),
    ("skitracks-card.js", 'const TAG = "skitracks-card"', 'const TAG = "skitracks-card-dev"'),
    ("skitracks-card.js", '"skitracks/', '"skitracks_dev/'),
    ("skitracks-card.js", 'name: "Skitracks"', 'name: "Skitracks (DEV)"'),
    ("config_flow.py", 'f"Ski tracks near {place}"', 'f"DEV ski tracks near {place}"'),
    ("binary_sensor.py", '"Ski track favourites"', '"DEV ski track favourites"'),
]

if not (CONFIG / "custom_components").is_dir():
    sys.exit(f"SHARE NOT MOUNTED: {CONFIG}")

files = {}
for f in SRC.rglob("*"):
    if f.is_file() and "__pycache__" not in f.parts and not f.name.startswith("."):
        files[f.relative_to(SRC)] = f.read_bytes()

for name, old, new in RENAMES:
    path = next(p for p in files if p.name == name)
    if old.encode() not in files[path]:
        sys.exit(f"Rename not found in {name}: {old}")
    files[path] = files[path].replace(old.encode(), new.encode())

manifest = json.loads(files[pathlib.Path("manifest.json")])
manifest.update(domain="skitracks_dev", name="Skitracks (DEV)", version=manifest["version"] + "-dev")
files[pathlib.Path("manifest.json")] = (json.dumps(manifest, indent=2) + "\n").encode()

card = next(data for path, data in files.items() if path.name == "skitracks-card.js")
if b'const TAG = "skitracks-card-dev";' not in card:
    sys.exit("The dev card has the wrong tag")

for relative, data in files.items():
    if relative.name == "skitracks-card.js":
        relative = relative.with_name("skitracks-card-dev.js")
    target = DST / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)  # plain writes: rsync fails on the SMB share
    if target.read_bytes() != data:
        sys.exit(f"Copy did not verify: {relative}")
print(f"Deployed {len(files)} files to {DST} ({manifest['version']})")
