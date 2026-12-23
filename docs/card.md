# Dashboard card

![The Storz &amp; Bickel dashboard card, heating and then ready: the current temperature, the target with plus and minus, a bar that fills as it heats, Heat and Fan buttons, Flavor and Clouds preset tabs, and the time until auto-off](images/dashboard-card.png){ width="640" }

The integration comes with a card made for a vaporizer rather than a
thermostat. **Edit dashboard → Add card → Storz & Bickel**, pick the device,
and that is the whole setup. There is no resource to add; the integration
serves the card itself.

- **The temperature it is at**, large, with the target beside it and plus and
  minus to nudge it a degree at a time.
- **A heat-up bar** that fills as the block climbs to the target, in the heat
  color while heating and green once the device reports it is ready.
- **Heat** and, on a Volcano, **Fan** as one button each.
- **Presets** for the temperatures you actually use, one tap each, in as
  many named lists as you like, with a tab for each.
- **Auto-off countdown** while it heats: how long until the device switches
  its heater off by itself. A Crafty, Venty or Veazy reports this directly.
  The Volcano reports only the delay it is set to, so the card works it out
  from when the heater was turned on and marks it with a `~`. The device's own
  timer may restart when you use it, so the real switch-off comes at or after
  the estimate, not before. Restarting Home Assistant while it heats restarts
  the estimate too. Tap it to change the delay.
- **Status** in the corner: *Heating*, *Ready*, or why it is not connected. On
  a Crafty, Venty or Veazy the battery and a *Find device* button are added
  underneath.

It uses your theme's colors and Home Assistant's own control sizes, so it
sits on a dashboard like any built-in card.

In YAML:

```yaml
type: custom:storzandbickel-card
device_id: <the device's ID>
name: Volcano # optional
presets: [175, 185, 195, 205] # optional, in Home Assistant's temperature unit
hide_presets: false # optional; true shows no presets at all
```

Without `presets` the card offers 175, 185, 195 and 205 °C, or 350, 365, 380
and 400 °F. To show no presets at all, turn on **Hide presets** in the card
editor, or set `hide_presets: true` (`presets: false` works too).

For more than one set, name them under `preset_lists`, or use **Preset lists**
in the card editor. With two or more, the card shows a tab for each and
remembers the one you picked in that browser; until you pick one, it shows the
list that holds the current target. Named lists replace `presets`.

```yaml
type: custom:storzandbickel-card
device_id: <the device's ID>
preset_lists:
  - name: Flavor
    presets: [175, 180, 185]
  - name: Clouds
    presets: [200, 205, 210]
```

The status is also available as a card feature of its own. On any tile or
thermostat card for the device's climate entity, choose **Add feature → Storz
& Bickel status**.
