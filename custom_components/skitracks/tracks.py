"""Pure helpers that turn API data into what the card and sensors need."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any

KM_PER_DEG = 111.32


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def bounding_box(lat: float, lon: float, radius_km: float) -> dict[str, float]:
    dlat = radius_km / KM_PER_DEG
    dlon = radius_km / (KM_PER_DEG * max(math.cos(math.radians(lat)), 0.01))
    return {"MinLat": lat - dlat, "MaxLat": lat + dlat, "MinLon": lon - dlon, "MaxLon": lon + dlon}


def parse_time(value: str | None) -> datetime | None:
    """The API sends UTC without a zone suffix, sometimes with fractions."""
    if not value:
        return None
    try:
        return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def simplify(points: list[list[float]], tolerance_m: float = 6.0) -> list[list[float]]:
    """Douglas-Peucker, so the card gets far fewer points than the API sends."""
    if len(points) < 3:
        return points
    scale_y = KM_PER_DEG * 1000
    scale_x = scale_y * math.cos(math.radians(points[0][0]))
    xy = [(p[1] * scale_x, p[0] * scale_y) for p in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        ax, ay = xy[first]
        dx, dy = xy[last][0] - ax, xy[last][1] - ay
        length = dx * dx + dy * dy
        worst, index = 0.0, 0
        for i in range(first + 1, last):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = max(0.0, min(1.0, (px * dx + py * dy) / length)) if length else 0.0
            d = math.hypot(px - t * dx, py - t * dy)
            if d > worst:
                worst, index = d, i
        if worst > tolerance_m:
            keep.add(index)
            stack += [(first, index), (index, last)]
    return [points[i] for i in sorted(keep)]


def build_network(raw: dict[str, Any], lat: float, lon: float, now: datetime) -> dict[str, Any]:
    """Summarise one track network.

    Lines are split into runs that were groomed within the same hour, which is
    all the resolution the age colours need. Distance is to the nearest point.
    """
    day_ago = now - timedelta(hours=24)
    total = fresh = 0.0
    nearest: float | None = None
    latest = parse_time(raw.get("LastMaintainedTimeUTC"))
    runs: list[dict[str, Any]] = []
    for segment in raw.get("RouteSegments") or []:
        points = sorted(segment.get("Lines") or [], key=lambda p: p.get("SequenceNo", 0))
        points = [p for p in points if p.get("Latitude") and p.get("Longitude")]
        run: dict[str, Any] | None = None
        for a, b in zip(points, points[1:]):
            groomed = parse_time(a.get("LastMaintainedTimeUTC"))
            km = distance_km(a["Latitude"], a["Longitude"], b["Latitude"], b["Longitude"])
            total += km
            if groomed and groomed >= day_ago:
                fresh += km
            if groomed and (latest is None or groomed > latest):
                latest = groomed
            hour = groomed.strftime("%Y-%m-%dT%H:00:00Z") if groomed else None
            if run is None or run["t"] != hour:
                run = {"t": hour, "p": [[a["Latitude"], a["Longitude"]]]}
                runs.append(run)
            run["p"].append([b["Latitude"], b["Longitude"]])
        for p in points:
            d = distance_km(lat, lon, p["Latitude"], p["Longitude"])
            nearest = d if nearest is None else min(nearest, d)
    for run in runs:
        run["p"] = [[round(y, 5), round(x, 5)] for y, x in simplify(run["p"])]
    if nearest is None:
        nearest = distance_km(lat, lon, raw["Latitude"], raw["Longitude"])
    return {
        "id": raw["RouteNetworkID"],
        "name": (raw.get("Name") or "").strip(),
        "customer": raw.get("CustomerID"),
        "club": raw.get("Association") or "",
        "lat": raw["Latitude"],
        "lon": raw["Longitude"],
        "distance_km": round(nearest, 1),
        "last_groomed": latest.isoformat() if latest else None,
        "total_km": round(total, 1),
        "groomed_24h_km": round(fresh, 1),
        "runs": runs,
    }


def search_hit(raw: dict[str, Any], lat: float, lon: float) -> dict[str, Any]:
    """One line in the search results."""
    groomed = parse_time(raw.get("LastMaintainedTimeUTC"))
    return {
        "id": raw["RouteNetworkID"],
        "name": (raw.get("Name") or "").strip(),
        "place": ", ".join(x for x in (raw.get("Association"), raw.get("CountyName")) if x),
        "lat": raw["Latitude"],
        "lon": raw["Longitude"],
        "distance_km": round(distance_km(lat, lon, raw["Latitude"], raw["Longitude"])),
        "last_groomed": groomed.isoformat() if groomed else None,
    }


# Kinds of place worth jumping to, most likely first.
PLACE_TYPES = (
    "By", "Tettsted", "Bygd", "Tettbebyggelse", "Skisenter", "Alpinanlegg", "Idrettsanlegg",
    "Utmarksnavn", "Fjellområde", "Fjell", "Ås", "Heiområde", "Kommune",
)


def place_hits(raw: list[dict[str, Any]], lat: float, lon: float, limit: int = 5) -> list[dict[str, Any]]:
    """The most useful place matches: towns first, road objects and the like left out."""
    wanted = [p for p in raw if p.get("navneobjekttype") in PLACE_TYPES]
    wanted.sort(key=lambda p: PLACE_TYPES.index(p["navneobjekttype"]))
    out, seen = [], set()
    for p in wanted:
        point = p.get("representasjonspunkt") or {}
        y, x = point.get("nord"), point.get("øst")
        municipality = ", ".join(k["kommunenavn"] for k in p.get("kommuner") or [])
        key = (p.get("skrivemåte"), municipality)
        if y is None or x is None or key in seen:
            continue
        seen.add(key)
        out.append({
            "kind": "place", "name": p.get("skrivemåte") or "",
            "place": ", ".join(v for v in (p["navneobjekttype"], municipality) if v),
            "lat": y, "lon": x, "distance_km": round(distance_km(lat, lon, y, x)),
        })
    return out[:limit]


def clamp_box(box: dict[str, float], max_lat: float = 0.6, max_lon: float = 1.2) -> dict[str, float]:
    """Keep a browsed area small enough that the answer stays manageable."""
    out = {}
    for axis, limit in (("Lat", max_lat), ("Lon", max_lon)):
        low, high = sorted((box[f"Min{axis}"], box[f"Max{axis}"]))
        mid, half = (low + high) / 2, min(high - low, limit) / 2
        out[f"Min{axis}"], out[f"Max{axis}"] = mid - half, mid + half
    return out


def active_groomers(
    raw: list[dict[str, Any]], lat: float, lon: float, radius_km: float, now: datetime
) -> list[dict[str, Any]]:
    """Grooming machines in the area that reported a position in the last hour."""
    out = []
    for item in raw:
        seen = parse_time(item.get("LastPositionTimeUTC"))
        y, x = item.get("LastGPSLat"), item.get("LastGPSLon")
        if not seen or not y or not x or now - seen > timedelta(hours=1):
            continue
        if distance_km(lat, lon, y, x) > radius_km:
            continue
        out.append({
            "name": item.get("Description") or "", "lat": y, "lon": x, "seen": seen.isoformat(),
            "customer": item.get("CustomerID"),
            # 1 snow groomer, 2 snowmobile, 3 ATV
            "type": item.get("RouteNetworkMaintainerTypeID"),
            "course": item.get("LastCourse"),
            # Same split as Skiappen: reporting in the last 15 minutes means it is working.
            "state": "active" if now - seen <= timedelta(minutes=15) else "standby",
        })
    return out


def with_machines(networks: list[dict[str, Any]], machines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark the networks a grooming machine is at.

    A club owns several networks, so the machine must also be within 1 km of the track.
    """
    out = []
    for net in networks:
        here = [
            m for m in machines
            if m["customer"] == net["customer"] and any(
                distance_km(m["lat"], m["lon"], y, x) <= 1 for run in net["runs"] for y, x in run["p"]
            )
        ]
        best = min(here, key=lambda m: m["state"] != "active", default=None)
        out.append({**net, "machine": {k: best[k] for k in ("name", "state", "seen")} if best else None})
    return out


def newly_active(
    last_active: dict[int, datetime | None], networks: list[dict[str, Any]], now: datetime
) -> list[dict[str, Any]]:
    """Networks where a machine has just started, updating last_active in place.

    Nothing is reported the first time a network is seen (just added, or after a
    restart), nor when a machine was also there within the last hour.
    """
    started = []
    for net in networks:
        active = bool(net["machine"] and net["machine"]["state"] == "active")
        if net["id"] not in last_active:
            last_active[net["id"]] = now if active else None
            continue
        if active:
            last = last_active[net["id"]]
            if last is None or now - last > timedelta(hours=1):
                started.append(net)
            last_active[net["id"]] = now
    for gone in set(last_active) - {n["id"] for n in networks}:
        del last_active[gone]
    return started


def live_list(networks: list[dict[str, Any]], machines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Networks with a machine working on them right now, nearest first, without geometry."""
    out = [
        {k: v for k, v in net.items() if k != "runs"}
        for net in with_machines(networks, machines)
        if net["machine"] and net["machine"]["state"] == "active"
    ]
    return sorted(out, key=lambda n: n["distance_km"])
