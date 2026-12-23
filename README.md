# Skitracks

Home Assistant integration showing when cross-country ski tracks were last groomed,
using the public ViaTracks data behind [skiappen.no](https://skiappen.no). Unofficial; the API is
undocumented and may change.

## Setup

Copy `custom_components/skitracks` to `config/custom_components/`, restart, then add **Skitracks**
under Settings → Devices & services. Choose one of:

- **Tracks near a location**: your home zone, or a person or device tracker to follow.
- **Specific tracks**: search around a place and tick the networks. Each gets its own sensor.

The card has a search field (track, club or place name; places come from Kartverket) and a **Søk i dette området** button that\nappears when you move the map. Looking around does not change the entry or its sensors.\n\nCard:\n
```yaml
type: custom:skitracks-card
# entry_id: ...   optional, otherwise a picker appears when there are several
# height: 420
# show_list: true
# language: en   # or no; default follows your Home Assistant profile
```

The EN / NO pill in the card header switches between English and Norwegian; the choice is kept per browser.

Map tiles © Kartverket.

## Development

```bash
python -m pytest tests
python dev/server.py   # live data, open http://localhost:8765/dev/index.html
```
