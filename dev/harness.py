"""Fetch live data through tracks.py (no Home Assistant needed) for dev/index.html."""
import datetime, importlib.util, json, pathlib, subprocess, sys

root = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("tracks", root / "custom_components/skitracks/tracks.py")
tracks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tracks)

def call(path, body=None):
    cmd = ["curl", "-sf", f"https://api.viatracks.com/api/{path}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)

lat, lon, radius = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
now = datetime.datetime.now(datetime.timezone.utc)
raw = call("Route/NetworksInArea", {**tracks.bounding_box(lat, lon, radius), "IncludeSegments": True})["RouteNetworks"]
nets = [tracks.build_network(n, lat, lon, now) for n in raw]
nets = sorted((n for n in nets if n["distance_km"] <= radius), key=lambda n: n["distance_km"])
groomers = tracks.active_groomers(call("Route/Maintainers")["RouteNetworkMaintainers"], lat, lon, radius, now)
data = {"title": "Ski tracks (dev)", "center": [lat, lon], "networks": nets, "groomers": groomers}
(root / "dev/data.json").write_text(json.dumps(data))
print(len(nets), "networks,", sum(len(r["p"]) for n in nets for r in n["runs"]), "points,",
      len(groomers), "groomers,", (root / "dev/data.json").stat().st_size // 1024, "kB")
