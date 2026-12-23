"""Serve the repo and fake the card's websocket commands with live data (no Home Assistant).

Mirrors ws_data / ws_search / ws_area closely enough to work on the card.
"""
import datetime, functools, http.server, importlib.util, json, pathlib, subprocess, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("tracks", ROOT / "custom_components/skitracks/tracks.py")
tracks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tracks)
HOME, RADIUS = (63.43, 10.39), 15
FAVORITES = {}


def call(path, body=None):
    cmd = ["curl", "-sf", f"https://api.viatracks.com/api/{path}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def area(box):
    now = datetime.datetime.now(datetime.timezone.utc)
    raw = call("Route/NetworksInArea", {**box, "IncludeSegments": True})["RouteNetworks"]
    nets = sorted((tracks.build_network(n, *HOME, now) for n in raw), key=lambda n: n["distance_km"])
    machines = call("Route/Maintainers")["RouteNetworkMaintainers"]
    groomers = tracks.active_groomers(machines, *HOME, 2000, now)
    groomers = [g for g in groomers if g["customer"] in {n["customer"] for n in nets}]
    return {"title": "Ski tracks (dev)", "center": list(HOME),
            "networks": tracks.with_machines(nets, groomers), "groomers": groomers}


def answer(msg):
    kind = msg["type"].split("/")[1]
    if kind == "entries":
        return [{"entry_id": "dev", "title": "dev"}]
    if kind == "favorites":
        if msg["type"].endswith("/set"):
            if msg["favorite"]:
                FAVORITES[msg["network_id"]] = {
                    "id": msg["network_id"], "name": msg["name"], "lat": msg["lat"], "lon": msg["lon"]}
            else:
                FAVORITES.pop(msg["network_id"], None)
        out = []
        for item in FAVORITES.values():
            nets = area(tracks.bounding_box(item["lat"], item["lon"], 5))["networks"]
            net = next((n for n in nets if n["id"] == item["id"]), {})
            out.append({**item, "last_groomed": net.get("last_groomed"), "machine": net.get("machine")})
        return out
    if kind == "live":
        now = datetime.datetime.now(datetime.timezone.utc)
        machines = [m for m in tracks.active_groomers(
            call("Route/Maintainers")["RouteNetworkMaintainers"], *HOME, 40000, now) if m["state"] == "active"][:40]
        raw = {}
        for m in machines:
            box = tracks.bounding_box(m["lat"], m["lon"], 1.5)
            for n in call("Route/NetworksInArea", {**box, "IncludeSegments": True})["RouteNetworks"]:
                if n.get("CustomerID") == m["customer"]:
                    raw[n["RouteNetworkID"]] = n
        return tracks.live_list([tracks.build_network(n, *HOME, now) for n in raw.values()], machines)
    if kind == "data":
        return area(tracks.bounding_box(*HOME, RADIUS))
    if kind == "search":
        query = urllib.parse.quote(msg["query"], safe="")
        hits = call(f"Route/Web/SearchNetworks?excludeSegments=true&query={query}")["data"]
        places = subprocess.run(
            ["curl", "-sf", "-G", "https://ws.geonorge.no/stedsnavn/v1/navn", "-d", "fuzzy=false",
             "-d", "treffPerSide=30", "-d", "utkoordsys=4258", "--data-urlencode", f"sok={msg['query']}*"],
            capture_output=True, check=True).stdout
        return [tracks.search_hit(n, *HOME) for n in hits[:20]] + tracks.place_hits(json.loads(places)["navn"], *HOME)
    box = {f"{a.title()}{b.title()}": msg[f"{a}_{b}"] for a in ("min", "max") for b in ("lat", "lon")}
    return area(tracks.clamp_box(box))


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps(answer(msg)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


http.server.ThreadingHTTPServer(("127.0.0.1", 8765), functools.partial(Handler, directory=str(ROOT))).serve_forever()
