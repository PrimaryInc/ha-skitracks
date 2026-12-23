import datetime
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location(
    "tracks", pathlib.Path(__file__).parent.parent / "custom_components/skitracks/tracks.py"
)
tracks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tracks)

NOW = datetime.datetime(2026, 12, 23, 12, tzinfo=datetime.timezone.utc)


def _point(seq, lat, when):
    return {"SequenceNo": seq, "Latitude": lat, "Longitude": 10.0, "LastMaintainedTimeUTC": when}


def test_parse_time():
    assert tracks.parse_time("2026-12-23T08:02:14.123").hour == 8
    assert tracks.parse_time(None) is None
    assert tracks.parse_time("garbage") is None


def test_simplify_drops_points_on_a_straight_line():
    assert tracks.simplify([[63.0, 10.0], [63.001, 10.0], [63.002, 10.0]]) == [[63.0, 10.0], [63.002, 10.0]]


def test_build_network():
    raw = {
        "RouteNetworkID": 1, "Name": " Test ", "Latitude": 63.0, "Longitude": 10.0,
        "RouteSegments": [{"Lines": [
            _point(2, 63.01, "2026-12-20T10:00:00"),
            _point(1, 63.00, "2026-12-23T10:00:00"),
            _point(3, 63.02, None),
        ]}],
    }
    net = tracks.build_network(raw, 63.0, 10.0, NOW)
    assert net["name"] == "Test"
    assert net["distance_km"] == 0
    assert net["last_groomed"] == "2026-12-23T10:00:00+00:00"
    assert net["total_km"] == 2.2
    assert net["groomed_24h_km"] == 1.1
    assert [r["t"] for r in net["runs"]] == ["2026-12-23T10:00:00Z", "2026-12-20T10:00:00Z"]


def test_build_network_without_segments():
    net = tracks.build_network({"RouteNetworkID": 1, "Latitude": 63.0, "Longitude": 10.0}, 63.0, 10.0, NOW)
    assert net["last_groomed"] is None and net["runs"] == []


def test_active_groomers_filters_old_and_far():
    def machine(lat, when):
        return {"LastGPSLat": lat, "LastGPSLon": 10.0, "LastPositionTimeUTC": when}
    raw = [machine(63.0, "2026-12-23T11:30:00"), machine(63.0, "2026-12-23T09:00:00"), machine(65.0, "2026-12-23T11:30:00")]
    assert len(tracks.active_groomers(raw, 63.0, 10.0, 10, NOW)) == 1


def test_search_hit():
    hit = tracks.search_hit(
        {"RouteNetworkID": 2, "Name": "X ", "Latitude": 63.0, "Longitude": 10.0, "CountyName": "T",
         "LastMaintainedTimeUTC": None}, 63.0, 10.0)
    assert hit["name"] == "X" and hit["place"] == "T" and hit["distance_km"] == 0 and hit["last_groomed"] is None


def test_clamp_box_limits_size_around_the_middle():
    box = tracks.clamp_box({"MinLat": 58.0, "MaxLat": 62.0, "MinLon": 10.0, "MaxLon": 10.5})
    assert (round(box["MinLat"], 2), round(box["MaxLat"], 2)) == (59.7, 60.3)
    assert (box["MinLon"], box["MaxLon"]) == (10.0, 10.5)


def test_place_hits_prefers_towns_and_skips_road_objects():
    def place(name, kind):
        return {"skrivemåte": name, "navneobjekttype": kind, "kommuner": [{"kommunenavn": "K"}],
                "representasjonspunkt": {"nord": 63.0, "øst": 10.0}}
    hits = tracks.place_hits([place("A kommune", "Kommune"), place("Akrysset", "Vegkryss"), place("A", "By")], 63.0, 10.0)
    assert [h["name"] for h in hits] == ["A", "A kommune"]


def test_machine_is_matched_by_club_and_distance():
    def net(customer):
        return {"customer": customer, "runs": [{"p": [[63.0, 10.0]]}]}
    machines = tracks.active_groomers(
        [{"LastGPSLat": 63.0, "LastGPSLon": 10.0, "LastPositionTimeUTC": "2026-12-23T11:55:00", "CustomerID": 1}],
        63.0, 10.0, 10, NOW)
    assert machines[0]["state"] == "active"
    near, other = tracks.with_machines([net(1), net(2)], machines)
    assert near["machine"]["state"] == "active" and other["machine"] is None


def test_newly_active():
    def net(state):
        return {"id": 1, "machine": {"state": state} if state else None}

    seen: dict = {}
    later = lambda minutes: NOW + datetime.timedelta(minutes=minutes)
    assert tracks.newly_active(seen, [net("active")], NOW) == []  # already working when added
    assert tracks.newly_active(seen, [net(None)], later(30)) == []
    assert tracks.newly_active(seen, [net("active")], later(45)) == []  # short break
    assert tracks.newly_active(seen, [net(None)], later(150)) == []
    assert len(tracks.newly_active(seen, [net("active")], later(160))) == 1
    assert tracks.newly_active(seen, [net("active")], later(165)) == []
    tracks.newly_active(seen, [], later(170))
    assert seen == {}


def test_live_list_keeps_only_tracks_with_a_working_machine():
    def net(i, distance):
        return {"id": i, "customer": i, "distance_km": distance, "runs": [{"p": [[60.0 + i, 10.0]]}]}

    def machine(i, state):
        return {"customer": i, "lat": 60.0 + i, "lon": 10.0, "state": state, "name": "m", "seen": "x"}

    out = tracks.live_list([net(1, 9), net(2, 5), net(3, 1)], [machine(1, "active"), machine(2, "active"), machine(3, "standby")])
    assert [n["id"] for n in out] == [2, 1]
    assert "runs" not in out[0]
