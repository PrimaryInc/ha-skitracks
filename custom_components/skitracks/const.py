"""Constants."""

from datetime import timedelta

DOMAIN = "skitracks"
API_URL = "https://api.viatracks.com/api"
PLACES_URL = "https://ws.geonorge.no/stedsnavn/v1/navn"  # Kartverket, open data

CONF_MODE = "mode"
MODE_NEARBY = "nearby"
MODE_SELECTED = "selected"
CONF_LOCATION = "location_entity"
CONF_RADIUS = "radius_km"
CONF_NETWORKS = "networks"  # [{"id", "name", "lat", "lon"}]

DEFAULT_RADIUS = 15
MAX_RADIUS = 50
DEFAULT_LOCATION = "zone.home"
SCAN_INTERVAL = timedelta(minutes=10)
FAVORITES_INTERVAL = timedelta(minutes=5)
MAX_FAVORITES = 12
EVENT_PREPARING = "skitracks_preparing"  # a machine started on a favourite
MOVE_THRESHOLD_KM = 1.0  # refetch when the followed entity has moved this far
