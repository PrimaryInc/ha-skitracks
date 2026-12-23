# Skitracks

Home Assistant integration showing when cross-country ski tracks were last groomed,
using the public ViaTracks data behind [skiappen.no](https://skiappen.no). Unofficial; the API is
undocumented and may change.

## Setup

Copy `custom_components/skitracks` to `config/custom_components/`, restart, then add **Skitracks**
under Settings → Devices & services. Choose one of:

- **Tracks near a location**: your home zone, or a person or device tracker to follow.
- **Specific tracks**: search around a place and tick the networks. Each gets its own sensor.

Card:

```yaml
type: custom:skitracks-card
# entry_id: ...   optional, otherwise a picker appears when there are several
# height: 420
# show_list: true
```

Map tiles © Kartverket.

## Development

```bash
python -m pytest tests
python dev/harness.py 63.43 10.39 15   # live data, then serve the repo and open dev/index.html
```
