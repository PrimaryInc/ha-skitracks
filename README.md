# Skitracks

**See which cross-country ski tracks in Norway have been groomed, and get told when a machine is out.**

A Home Assistant integration with its own map card, using the public ViaTracks data behind
[skiappen.no](https://skiappen.no). Unofficial; the API is undocumented and may change.

- 🗺️ Map of tracks, coloured by how long ago they were groomed
- 🚜 Grooming machines shown on the map while they are working
- 🔍 Search any track, club or place
- ❄️ List of every track being prepared right now
- ⭐ Favourite tracks, with a "being prepared" sensor each
- 🔔 Event for phone alerts when a machine starts on a favourite
- 🇬🇧 🇳🇴 English and Norwegian

Only tracks from clubs that use ViaTracks are shown.

**[Read the user guide →](docs/GUIDE.md)**

*På norsk: Viser når langrennsløyper i Norge sist ble preparert, og varsler når tråkkemaskinen er ute
i en favorittløype.*

## Install

1. In Home Assistant open **Settings → Marketplace** (HACS before 2026.11), choose **Custom repositories**,
   and add `https://github.com/PrimaryInc/ha-skitracks` with type **Integration**.
2. Download **Skitracks** and restart Home Assistant.
3. Add **Skitracks** under **Settings → Devices & services**.

## Setup

When adding the integration, choose one of:

- **Tracks near a location**: your home zone, or a person or device tracker to follow.
- **Specific tracks**: search around a place and tick the networks. If you tick more than one, each gets its own sensor.

Then add the card to a dashboard. It is registered by the integration, so no dashboard resource is needed.

The card has a search field (track, club or place name; places come from Kartverket) and a **Search this area** button that
appears when you move the map. Looking around does not change the entry or its sensors.

Card:

```yaml
type: custom:skitracks-card
# entry_id: ...   optional, otherwise a picker appears when there are several
# height: 420
# show_list: true
# language: en   # or no; default follows your Home Assistant profile
```

The EN / NO pill in the card header switches between English and Norwegian; the choice is kept per browser.

## Favourites and alerts

Tap ☆ on a track to make it a favourite. Favourites show as chips under the search field (★ hides or
shows them) and are shared by everyone using this Home Assistant, at most 12.

Each favourite gets a `binary_sensor` that is on while a machine works on it, checked every 5 minutes.
When one starts, the event `skitracks_preparing` is fired with `name`, `club`, `machine` and
`network_id`. It is not fired for a track that is already being prepared when you add it or restart.

```yaml
triggers:
  - trigger: event
    event_type: skitracks_preparing
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Ski track being prepared
      message: "{{ trigger.event.data.name }}"
```

Map tiles © Kartverket.

## Development

```bash
python -m pytest tests
python dev/server.py   # live data, open http://localhost:8765/dev/index.html
```
