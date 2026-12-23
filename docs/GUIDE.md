# Skitracks user guide

## Before you start

- Home Assistant 2025.1 or newer, with the Marketplace (called HACS before 2026.11).
- Only **cross-country ski tracks in Norway** whose clubs report grooming through ViaTracks. If your
  club is not on [skiappen.no](https://skiappen.no), it will not show up here either.
- No account or API key.

## 1. Install

1. Open **Settings → Marketplace** (or **HACS**).
2. Open the menu (⋮), choose **Custom repositories**, paste
   `https://github.com/PrimaryInc/ha-skitracks`, pick type **Integration** and add it.
3. Find **Skitracks** in the list, open it and choose **Download**.
4. Restart Home Assistant.

## 2. Add the integration

1. Go to **Settings → Devices & services → Add integration** and search for **Skitracks**.
2. Pick one:
   - **Show tracks near a location.** Choose your home zone, or a person or phone to follow, and a
     radius from 2 to 50 km.
   - **Pick specific tracks.** Choose where to search and a radius, then tick the tracks you want. If you tick more than one, each also gets its own
     "Last groomed" sensor.

To change this later, open the integration and choose **Configure**.

## 3. Add the card

1. Open a dashboard, choose **Edit → Add card**, and pick **Skitracks** (or use **Manual**):

   ```yaml
   type: custom:skitracks-card
   height: 560
   ```

2. If the card is unknown, refresh the browser once. No dashboard resource is needed.

The map is easiest to use on a wide view, for example a view of type **Panel**.

## 4. Using the card

| To | Do this |
|---|---|
| Find a track, club or place anywhere in Norway | Type in the search box |
| Look around the map | Drag, then press **Search this area** |
| Zoom | **+** / **−**, pinch, double-click, or Ctrl/⌘ + scroll |
| Highlight a track | Tap it in the list; tap again to clear |
| Go back to your own tracks | **⌂** |
| Show your position | **◎** |
| Switch English / Norwegian | **EN** / **NO** |

**Colours** show how long ago a stretch was groomed: bright green under 3 hours, then dark green
(12 h), yellow (24 h), orange (48 h), blue (7 days), purple (15 days) and grey (older or unknown).

**Machine icons** show grooming machines that reported a position in the last hour. "Being prepared
now" means within the last 15 minutes. Positions can be a few minutes behind.

### Being prepared now

Below your own tracks, switch **Being prepared now in Norway** to **ON** to see every track with a machine that
reported in the last 15 minutes, nearest first. Tap a row to show it on the map. The list is only
looked up while it is on, and is refreshed at most every 3 minutes.

## 5. Favourites

Tap **☆** next to a track. It appears as a chip under the search box; tap the chip to jump there.
The **★** button beside the search box hides or shows the chips. Favourites are shared by everyone on
your Home Assistant, at most 12.

## 6. Phone alerts

Each favourite gets a "being prepared" sensor, checked every 5 minutes. To be notified when a machine
starts, create an automation (**Settings → Automations → Create → ⋮ → Edit in YAML**) and put your
own phone in the action:

```yaml
alias: "Ski tracks: favourite being prepared"
triggers:
  - trigger: event
    event_type: skitracks_preparing
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Ski track being prepared
      message: "{{ trigger.event.data.name }} is being prepared now."
mode: queued
```

No alert is sent for a track that is already being prepared when you add it or restart.

## Troubleshooting

| Problem | Try |
|---|---|
| No tracks near you | Use a larger radius, or search for a place |
| Card looks old after an update | Restart Home Assistant, then hard-refresh the browser |
| "Could not load tracks" | ViaTracks can be slow or down; wait a few minutes |

## Data and privacy

Grooming data comes from ViaTracks (the service behind skiappen.no). This integration is unofficial
and uses an undocumented API that may change. Place search and map tiles come from Kartverket. Your
searches go to those two services, and so does the area around the location you follow.
