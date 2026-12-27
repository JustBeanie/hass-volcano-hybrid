[![Storz & Bickel Bluetooth LE for Home Assistant](assets/onyx.webp)](https://justbeanie.github.io/hass-volcano-hybrid/)

**[Installation](https://justbeanie.github.io/hass-volcano-hybrid/install/) | [Try the dashboard](https://justbeanie.github.io/hass-volcano-hybrid/#demo) | [Documentation](https://justbeanie.github.io/hass-volcano-hybrid/)**

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz/)
[![Quality scale](https://img.shields.io/badge/quality%20scale-platinum-E5E4E2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
[![Latest release](https://img.shields.io/github/v/release/JustBeanie/hass-volcano-hybrid?display_name=tag&sort=semver)](https://github.com/JustBeanie/hass-volcano-hybrid/releases/latest)
[![HACS validation](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/hacs.yaml/badge.svg)](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/hacs.yaml)
[![Hassfest](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/hassfest.yaml)
[![Tests and lint](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/lint.yaml/badge.svg)](https://github.com/JustBeanie/hass-volcano-hybrid/actions/workflows/lint.yaml)
[![cortisol: low](https://img.shields.io/badge/cortisol-low-6B8F71?style=flat&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0iI2ZmZiIgZD0iTTQgMjFjLS42LTYgMi4yLTExLjYgOS0xNC41IDMtMS4zIDUuOC0xLjYgNy0xLjUuNCA0LjgtMS4yIDkuNi01IDEyLjQtMi43IDItNiAyLjYtOC42IDIuMUw0IDIxem0yLjItMi4zYzIuNi0zLjggNi02LjcgMTAuMy04LjgtNC42IDEuMy04LjQgNC4zLTEwLjMgOC44eiIvPjwvc3ZnPg%3D%3D)](CHILL.md)

<p align="center">
  <a href="https://www.buymeacoffee.com/JustBeanie"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" width="180" align="middle"></a>
  <a href="https://github.com/JustBeanie/chill-foss/blob/main/CHILL.md"><img src="docs/chill-button.svg" alt="Keep it chill: the Low-Cortisol Project Standard" width="180" align="middle"></a>
</p>

Control a **Storz & Bickel Volcano Hybrid** vaporizer from Home Assistant over
Bluetooth LE, with experimental support for the **Crafty**, **Venty** and **Veazy**.

The Volcano Hybrid is a desktop convection vaporizer with a Bluetooth radio
built into the base. This integration talks to that radio directly on your own
network — there is no cloud service, no account, and no vendor app involved.
It exposes the heater, the fan, the target temperature, the screen backlight and
the device's own settings and counters as regular Home Assistant entities, so
they can be used in automations, scripts and dashboards like anything else.

## Features

- **Dashboard card** — the temperature, a bar that fills as it heats, heat and
  air buttons and one-tap presets, added from the card picker with nothing to
  install
- **Climate entity** — target temperature, heater on/off and fan on/off in one card
- **Individual switches** for the heater and the fan
- **Screen backlight** as a dimmable light
- **Auto-off delay** as a configurable number entity
- **Fault reporting** — a heater/pump fault sensor and a last-fault sensor that
  names the newest entry in the device's own error log
- **Diagnostics** — serial number, both firmware versions, hours of operation,
  service (burn-in) mode and live connection state
- **Works through ESPHome Bluetooth proxies**, so the vaporizer does not need to
  be in range of the machine running Home Assistant
- **A link that heals itself** — a connection that stops answering, or comes up
  with half its Bluetooth service table, is torn down and rebuilt without you
  doing anything, and a **Link health** sensor shows it happening
- **Repairs that name the actual problem** — "close the Storz & Bickel app" only
  when something else really holds the link, "power-cycle it" only when every
  automatic remedy has failed
- **Device triggers** — heat-up reached, fault raised, connection lost and
  connection restored, straight from the automation editor
- **Auto-connect switch** — hand the vaporizer back to the phone app without
  disabling anything; commands still connect on demand

## Supported devices

| Device | Supported | Tested on hardware | Notes |
| --- | --- | --- | --- |
| Volcano Hybrid | Yes | Yes | The device this integration is built and tested on |
| Crafty, Crafty+ | **Experimental** | Not yet | Below firmware V02.51 a Crafty can only be watched, not controlled |
| Venty | **Experimental** | Not yet | |
| Veazy | **Experimental** | Not yet | |
| Volcano Classic | No | | No Bluetooth radio — nothing to talk to |
| Mighty, Mighty+ | No | | Storz & Bickel's own app does not connect to it, and no Bluetooth protocol for it is known |

The Volcano Hybrid was developed against firmware `V01.03.00.00` with BLE firmware
`V01.00.00.00`; the protocol has been stable.

The **experimental** devices are implemented from Storz & Bickel's own web app, by
way of the protocol descriptions in
[SavageNL's integration](https://github.com/SavageNL/home-assistant-volcano-hybrid),
and **have not been run on real hardware** by this project. If you own one, please
file a [Device report](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new?template=device_report.yml)
with the diagnostics download attached, even if everything works. The
[roadmap](ROADMAP.md) tracks what is still to be confirmed for each one.

They also behave differently from the Volcano in one way that matters: they are
battery devices that switch Bluetooth off when idle. Their entities show as
unavailable while the device sleeps and come back when it wakes, without errors or
repairs. The **Permanent Bluetooth** switch keeps Bluetooth on, at the
cost of battery life.

### Entities on the portable devices

Every device gets the climate entity, the heater switch, the target-temperature
number, Ready, Link health, Auto-connect, the reconnect buttons, the
signal-strength and connected-via sensors, the (deprecated) serial number and
firmware sensors, and the device triggers. On top of that:

| | Crafty | Venty | Veazy |
| --- | --- | --- | --- |
| Battery, switch-off time | ✓ | ✓ | ✓ |
| Boost temperature | ✓ | ✓ | ✓ |
| Superboost temperature | | ✓ | ✓ |
| Boost / superboost active | ✓ | Heater mode sensor | Heater mode sensor |
| Vibration | ✓ | ✓ | ✓ |
| Brightness | LED, 0–100 % | Display, 1–9 | Display, 1–9 |
| Find device (button) | Crafty+ only | Firmware V01.12 or newer | ✓ |
| Temperature | ✓ | Not reported | Not reported |
| Error, needs factory reset | ✓ | | |
| Charge LED | ✓ | | |
| Charging | ✓ | ✓ | ✓ |
| Battery health, charge and discharge cycles | ✓ | | |
| Battery voltage and current (disabled by default) | ✓ | | |
| Bootloader mode | | ✓ | ✓ |
| Display °F, charge optimization, charge limit, boost on display, boost never times out | | ✓ | ✓ |
| Total heating and charging time | Heating (hours) | ✓ | ✓ |
| Permanent Bluetooth | ✓ | Firmware V01.12 or newer | ✓ |
| Color | | | ✓ |

On the Crafty, Charging, battery health, cycles, voltage and current come from
values the Storz & Bickel app never shows. Other projects worked them out on one
or two Crafty+, so treat them as unconfirmed until more owners report theirs.

A Venty or Veazy sitting in its **bootloader** (after an interrupted update) is
reported but never controlled. This integration does not install firmware on any
device.

## Requirements

- Home Assistant 2026.11 or newer
- A Volcano Hybrid (the Bluetooth-equipped Hybrid model — the Classic has no radio)
- Bluetooth reception where the vaporizer lives, from **either**:
  - a Bluetooth adapter on your Home Assistant host, **or**
  - an [ESPHome Bluetooth proxy](https://esphome.io/projects/?type=bluetooth)
    within range
- The [Bluetooth integration](https://www.home-assistant.io/integrations/bluetooth/)
  set up in Home Assistant (it is part of the default configuration)

The vaporizer only accepts one Bluetooth connection at a time. If the Storz &
Bickel phone app is connected, Home Assistant cannot connect, and vice versa.

## Installation

### HACS (recommended)

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=JustBeanie&repository=hass-volcano-hybrid&category=integration)

1. Open **HACS** in Home Assistant.
2. Open the three-dot menu in the top right and choose **Custom repositories**.
3. Add `https://github.com/JustBeanie/hass-volcano-hybrid` with category
   **Integration**, then select **Add**.
4. Search HACS for **Storz & Bickel BLE** and select **Download**.
5. Restart Home Assistant.

See the [release history](CHANGELOG.md) for changes between versions.

### Manual

1. Download the latest release from the
   [releases page](https://github.com/JustBeanie/hass-volcano-hybrid/releases).
2. Copy the `custom_components/storzandbickel_ble` folder into your Home Assistant
   configuration directory, so you end up with
   `<config>/custom_components/storzandbickel_ble/manifest.json`.
3. Restart Home Assistant.

## Upgrading from 3.x

> **Deprecated, removed in the 2027 readiness release.** That release will not
> import a 3.x install. If you are still on 3.x, update to a 4.x release first
> (any of them), let it move the device across, and then keep updating.

Up to 3.x this integration's domain was `volcano_hybrid`. Another integration
uses that domain too, so 4.0 renamed it to `storzandbickel_ble`. Nothing needs
redoing by hand:

1. Update in HACS as usual and restart Home Assistant.
2. HACS installs the new `custom_components/storzandbickel_ble` folder but may
   leave the old `custom_components/volcano_hybrid` one in place, and the old
   copy keeps working until it is gone. If it is still there, a repair under
   **Settings → System → Repairs** asks you to delete it. Delete it and restart.
3. The next time Home Assistant hears the vaporizer, the integration moves the
   device and every entity across. **Entity IDs stay exactly as they were**,
   along with areas, labels, aliases, voice exposure and disabled entities, so
   automations, scripts and dashboards keep working. The old entry is removed.

Do not use **Add** on the vaporizer if it shows up as a new discovery while the
old folder is still installed: from 4.0.1 it is not offered there at all.

Entries made by the *other* `volcano_hybrid` integration are never touched by
this step; see below.

## Moving from another integration

> **Deprecated, removed in the 2027 readiness release.** Move now to keep your
> entity IDs. After that release, remove the device from the other integration
> first and then add it to this one; it comes up with this integration's own
> entity IDs.

If a device is set up in **SavageNL's Volcano Hybrid** integration or
**Chuffnugget's Volcano Integration**, this integration offers to take it over.
Nothing happens unasked:

1. Install this integration and restart Home Assistant.
2. Under **Settings → System → Repairs**, open **Move *name* from *integration***
   and select **Submit**.

The other integration lets go of the Bluetooth connection, and the device moves
here with its area and name. Every entity that means the same thing here, in the
same unit, keeps its entity ID — the climate entity, temperature, target
temperature, vibration and the other settings switches, the fault and status
sensors and so on — so automations, scripts and dashboards that use them keep
working. The other integration's remaining entities for that device are removed
and this integration adds its own. Its entry is removed too, after which it can be
uninstalled from HACS if nothing else uses it.

## Setup

[![Add the Storz & Bickel BLE integration to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=storzandbickel_ble)

Switch the vaporizer on and make sure the Storz & Bickel app is not connected to it. A portable device has to be awake: switch it on or press a button so it advertises.

Home Assistant discovers the Volcano Hybrid by itself. Within a minute or so it
appears under **Settings → Devices & services** as a discovered device — select
**Configure** and confirm.

If it does not appear, you can add it manually:

1. Go to **Settings → Devices & services**.
2. Select **Add integration** and search for **Storz & Bickel BLE**.
3. Pick your vaporizer from the list of devices Home Assistant can currently see,
   or choose **Enter an address manually** and type its Bluetooth address. A
   vaporizer that is not in range yet is still added, and connects the first time
   it is switched on near an adapter or proxy.

Either route ends on an optional startup step. Both settings can be changed later —
see below.

## Configuration options

**Settings → Devices & services → Storz & Bickel BLE → Configure.** Changing any
of these reloads the integration so it takes effect immediately.

| Option | Default | Meaning |
| --- | --- | --- |
| Initial temperature | unset | A target temperature in °C, between 40 and 230, written whenever Home Assistant starts or the integration is reloaded. Leave blank to keep whatever the device already has. |
| Start the fan on startup | off | Runs the fan once on startup or reload. It is **not** re-applied when Bluetooth reconnects — that behavior caused the fan to start on its own after any signal blip. |
| Auto-connect delay | 1 s | How long to wait after hearing the vaporizer before connecting, so every adapter and proxy can report it and the strongest one is used. Keep it low. |
| Delayed reconnect wait | 11 s | How long **Reconnect after delay** stays off the link. The vaporizer advertises about every ten seconds, so this guarantees a fresh advertisement. |

### Auto-connect

The **Auto-connect** switch (on by default, remembered across restarts) controls
everything Home Assistant does on its own with the Bluetooth link. Turn it **off**
to hand the vaporizer to the Storz & Bickel app: the link is dropped straight away,
advertisements and polls no longer reconnect, and the connection repairs are
withdrawn. The controls stay usable — pressing heat, fan or a reconnect button
connects on demand, and the link is released again after a minute of inactivity.
Readings show as unavailable while nothing holds the link.

There is also a **Reconfigure** option on the same menu. A vaporizer's Bluetooth
address never changes, so there is nothing to re-point; what it does is attempt a
connection right now and tell you whether it succeeded, which is otherwise only
visible in the log.

## How data is updated

The integration holds a **persistent Bluetooth connection** rather than connecting
for each read. Over that connection:

- **Every 10 seconds while the heater or fan is running** it polls the current
  temperature, target temperature and status registers 1 and 2. The heat
  block moves fast enough that a longer interval makes the climate card feel broken.
- **Every 60 seconds once both are off.** There is no ramp left to watch, and a
  cooling vaporizer does not need six polls a minute. Pressing a button in Home
  Assistant restores the fast interval immediately.
- **On change**, the device pushes its status register — heater and fan state — as a
  BLE notification, so those update without waiting for the next poll whichever
  interval is in force. The register is still polled as well, so a dropped
  notification cannot leave the heater reading the wrong way round.
- **Every 10 minutes** it re-reads the things that barely change: hours of operation,
  auto-off delay, screen brightness, status registers 3–5 and the error history.
  A new connection reads them all on its first poll. The history is also
  re-read the moment a fault bit appears, so the last-fault sensor does not lag a
  fault by ten minutes. Serial number and firmware are read once per
  connection, since they cannot change while one is open.
- **After a command**, the new state is published optimistically and a refresh is
  requested, so the UI does not snap back while waiting for the next poll.

Connections are established through Home Assistant's Bluetooth manager, so they
follow whichever adapter or ESPHome proxy most recently heard the device. If the
device stops responding the entities go unavailable and the integration keeps
retrying; it does not need a restart to recover.

Because the vaporizer is normally unplugged between sessions, coming back is
treated as the expected case rather than an error. When no adapter or proxy can
hear it, polls fail immediately instead of working through a connection ladder —
so a command pressed during an outage fails straight away rather than hanging —
and drop to the 60-second interval. Going out of sight logs one INFO line, not
an error.
The moment it advertises again, Home Assistant reconnects, including when the
device was off while Home Assistant started.

## Blueprints

Ready-made scripts and an automation. Select **Import**, choose your device,
and they are ready to run; nothing has to be edited. These and the
[examples](examples/) are based on what I use with my own Volcano Hybrid.

| Blueprint | Kind | What it does | |
| --- | --- | --- | --- |
| **Fill a bag** | Script | Heats to a temperature, waits until the Volcano says it is there, runs the air long enough for one bag, then turns the heat off. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Ffill_bag.yaml) |
| **Bag session** | Script | Several bags in a row at one temperature, with a pause to swap between them. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Fbag_session.yaml) |
| **Temperature steps** | Script | A bag at each of a rising series of temperatures, for example 175, 185, 195 and 205. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Ftemperature_steps.yaml) |
| **When it is ready** | Automation | Runs the actions you choose when the device reports it has reached its target: a notification, a light, an announcement. Works with every supported device. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fstorzandbickel_ble%2Fwhen_ready.yaml) |

The three scripts are for the Volcano Hybrid, the only device with an air
pump. Temperatures are entered in whichever unit Home Assistant is set to.
They need version 4.4.4 or newer of the integration.

Each script gives up safely. If the temperature is not reached within the
limit you set, the connection is lost, or someone turns the heater off at the
device, it switches the air and the heat off and stops with an error, so a
bag is never filled from a cold Volcano and the heater is not left on.

## Use cases

**Step through session temperatures.** Vaporizing the same load repeatedly works
better at a rising temperature. Watch the fan switch, and each time a bag finishes,
bump the target to the next value in a list:

```yaml
triggers:
  - trigger: state
    entity_id: switch.volcano_hybrid_fan
    from: "on"
    to: "off"
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.volcano_hybrid
    data:
      temperature: >-
        {{ [180, 190, 200, 210, 220]
           | select('>', state_attr('climate.volcano_hybrid', 'temperature') | float)
           | list | first
           | default(220) }}
```

**Tell me when it is ready.** The vaporizer takes a couple of minutes to reach
temperature and it is easy to wander off. Pulse the screen as a visual cue, and
notify as well so it reaches you in another room:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.volcano_hybrid_temperature
    above: 179
actions:
  - repeat:
      count: 3
      sequence:
        - action: light.turn_on
          target:
            entity_id: light.volcano_hybrid_screen
          data:
            brightness_pct: 100
        - delay:
            seconds: 1
        - action: light.turn_on
          target:
            entity_id: light.volcano_hybrid_screen
          data:
            brightness_pct: 10
        - delay:
            seconds: 1
  - action: notify.persistent_notification
    data:
      message: Volcano is up to temperature.
```

**Fill a bag without standing over it.** Run the fan for a measured time, then shut
everything down:

```yaml
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.volcano_hybrid_fan
  - delay:
      seconds: 36
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_fan
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_heater
```

A `delay` does not survive a Home Assistant restart. If Home Assistant restarts
mid-bag the fan keeps running until you stop it, so pair this with the auto-off
number entity if that matters to you.

**Never leave it heating.** The device has its own auto-off, but it is capped at
180 minutes and does not know whether you are home:

```yaml
triggers:
  - trigger: state
    entity_id: person.you
    to: not_home
conditions:
  - condition: state
    entity_id: switch.volcano_hybrid_heater
    state: "on"
actions:
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_heater
```

More, including the full session script this was originally built around, are in
[`examples/`](examples/).

## Safety

**Do not leave the device heating unattended.** This integration can switch a
heating element on from an automation, and Bluetooth is not a link to trust
with that on its own.

**Always keep an auto-off set.** It is the one safeguard that runs on the
device itself, so it still works when Home Assistant, Bluetooth or an
automation does not. Set the Volcano's **Auto-off time** to the shortest delay
that suits how you use it (20 to 180 minutes here). Don't raise it to cover a
long session; switch the heater on again instead. A portable uses its own
auto-off, and its **Switches off at** sensor shows when.

What it does to fail safe, and what it does not:

- **An "off" is checked and re-sent.** After heat off or air off on a Volcano,
  the integration reads the device back a second later and sends the command
  once more if it is still running.
- **An "on" is never repeated.** If a heat-on or air-on command fails, it
  fails; it will not arrive later, after you have walked away.
- **A failed command is an error**, in the dashboard and in a script, so a
  script stops instead of carrying on as if it had worked.
- **If the connection drops, Home Assistant cannot switch anything off.** The
  device's own auto-off timer, above, is what protects you then.

## Known limitations

These are design constraints, not bugs:

- **One Bluetooth connection at a time.** The vaporizer accepts a single BLE link, so
  Home Assistant and the Storz & Bickel phone app are mutually exclusive. If the app
  is connected, Home Assistant cannot be, and the integration will raise a repair
  issue telling you so. That issue is raised only when the vaporizer turns Home
  Assistant away at the connect stage, which is the only thing another app holding
  the link can cause — a device that accepts the connection and then stops answering
  is a separate fault, and gets a separate repair that does not blame the app.
- **No temperature while idle.** With the heater off the device reports a −18 °C
  placeholder rather than an ambient reading, so the temperature sensor is `unknown`
  until it starts heating. Reporting the placeholder as a real temperature would
  poison your history.
- **Status registers 4 and 5 are not decoded.** Nothing is known about their bits
  yet; they are exposed as raw hex for diagnosis and stay unknown on a device that
  does not report them.
- **Error-log order is not confirmed.** The firmware design puts the newest fault
  first, history 1 before history 2, and the last-fault sensor follows that. It has
  not been checked against a device with several faults logged.
- **Status register 1 is never written.** It does not accept the set/clear word the
  settings registers use, and a write there can stop the pump and corrupt the
  register until the vaporizer is unplugged.
- **Hours of operation only counts hours.** The device exposes minutes separately and
  the sensor reports whole hours, so it steps rather than climbs smoothly.
- **No control the device itself does not expose.** There is no bag-volume sensor, no
  remaining-auto-off countdown and no way to read the physical dial position — the
  vaporizer does not publish them.

## Dashboard card

<p align="center">
  <img src="assets/dashboard-card.png" alt="The Storz &amp; Bickel dashboard card, heating and then ready: the current temperature, the target with plus and minus, a bar that fills as it heats, Heat and Fan buttons, Flavor and Clouds preset tabs, and the time until auto-off" width="640">
</p>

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

## Entities

<p align="center">
  <img src="assets/device-page.png" alt="The Volcano Hybrid's device page in Home Assistant: climate control, fan, heater and screen switches, target temperature, fault and ready sensors, auto-connect and auto-off time" width="340">
</p>

| Entity | Notes |
| --- | --- |
| `climate.<name>` | Target temperature, heater mode and fan mode |
| `switch.<name>_heater` | Heater on/off |
| `switch.<name>_fan` | Fan on/off |
| `light.<name>_screen` | Screen backlight, dimmable |
| `number.<name>_target_temperature` | 40–230 °C in 1° steps |
| `number.<name>_auto_off_time` | 20–180 minutes. A shorter delay set on the device itself is still shown |
| `sensor.<name>_temperature` | Current heat-block temperature |
| `binary_sensor.<name>_connection` | Whether Home Assistant holds a Bluetooth link |
| `binary_sensor.<name>_ready` | On once the device reports it has reached the target, while heating. This is the device's own signal — the one behind its vibration alert |
| `sensor.<name>_link_health` | `connected`, `auto_connect_off`, or why the link is down (`not_visible`, `connect_failed`, `no_reads`, `stale_gatt`). Attributes count recoveries, link resets and adapter-cache resets since the integration was loaded, and the length of the last outage |
| `switch.<name>_auto_connect` | See [Auto-connect](#auto-connect) |
| `button.<name>_reconnect` | Rebuild the link now (disabled by default) |
| `button.<name>_reconnect_after_delay` | Drop the link and reconnect once a fresh advertisement is due, so the best proxy is picked (disabled by default) |
| `update.<name>_firmware` | Whether the vaporizer runs the newest firmware this release knows of, with a link to the Storz & Bickel web app that installs it. Report-only. **Disabled by default**: it has not yet been checked against a device that was actually behind |
| `binary_sensor.<name>_heater_pump_fault` | The heater timing fault that stops both the heater and the pump. Attributes carry the heater-only fault, the pump interlock fault and any regulation faults |
| `binary_sensor.<name>_service_mode` | The service / burn-in mode: the device heats itself to 230 °C for ten minutes |
| `sensor.<name>_last_fault` | The newest fault in the device's error log, by name (`none` for an empty log). Attributes carry the whole log, decoded and raw |
| `switch.<name>_register_3` | Vibration (disabled by default; entity ID kept from before it was decoded) |
| `switch.<name>_register_2` | Display stays on while cooling (disabled by default; entity ID kept likewise) |
| `switch.<name>_display_fahrenheit` | Device display in °F instead of °C (disabled by default) |

Plus diagnostic sensors for hours of operation and brightness. Debug entities ship disabled by default
and can be enabled from the device page: status registers 1–5 and error history
1–2 as raw hex, signal strength, the adapter or proxy the link goes through, and
the mains voltage the unit was built for. A fresh install names
the settings switches `vibration` and `display_while_cooling`; an upgrade keeps the
existing `register_3` / `register_2` entity IDs.

The temperature sensor reports **unknown** while the heater is idle. That is not
a fault: the device reports a −18 °C placeholder when the probe has no live
reading, and surfacing that as a real temperature would poison your history.

With **Auto-connect** off and no link, sensors go unavailable rather than show
the last value read, since the Storz & Bickel app may be changing it. Only
fixed facts (the mains voltage, a Veazy's color) and signal strength, which
comes from advertisements, stay available.

### Deprecated sensors

These eight duplicate something else and are **deprecated, removed in the 2027
readiness release**. If an automation or script still uses one, a repair under
**Settings → System → Repairs** names its replacement and what uses it. It
clears by itself once nothing does, or when the sensor is disabled or deleted.
A sensor nothing uses raises no repair, but Home Assistant can't see
dashboards, so check those yourself, then disable the sensor. A new install
creates all eight disabled.

| Sensor | Use instead |
| --- | --- |
| `sensor.<name>_connection_status` | `binary_sensor.<name>_connection`, or `sensor.<name>_link_health` |
| `sensor.<name>_heater_status` | `switch.<name>_heater` |
| `sensor.<name>_fan_status` | `switch.<name>_fan` |
| `sensor.<name>_auto_off_time` | `number.<name>_auto_off_time` |
| `sensor.<name>_serial_number` (every device) | **Serial number** on the device page |
| `sensor.<name>_firmware_version` (every device) | **Firmware** on the device page, or the firmware update entity's installed version |
| `sensor.<name>_ble_firmware_version` | **Hardware** on the device page |
| `sensor.<name>_auto_off_countdown` (portables) | `sensor.<name>_switches_off_at`, a time instead of the seconds left |

The climate entity's action is **Heating** until the device reports the target
reached and **Idle** while it holds, from the same device signal as Ready.

### Device triggers

Under the device in the automation editor:

| Trigger | Fires when | Event data |
| --- | --- | --- |
| Reached the target temperature | The device reports the target reached while heating | `temperature` |
| Reported a fault | A fault bit appears in the status registers | `last_fault`, the newest code in the error log |
| Lost its Bluetooth connection | A link that was up stops answering | `kind`, the failure shape |
| Bluetooth connection restored | It comes back | `outage_seconds` |

Each fires once per change, never for the state found at startup. *Reached* fires
once per heat-up: the device dipping a little and recovering doesn't fire it
again. A Volcano follows its own rule on top of that: lowering the target never
clears it, so it fires again only after the target is raised by 3 °C or more or
the heater is switched off and on.

## Actions

For scripts. Each stops the script with an error rather than carrying on past a
step that did not happen. `heat_to` targets the climate entity; the others take
an optional **device**, needed only when more than one vaporizer is set up.

| Action | What it does |
| --- | --- |
| `storzandbickel_ble.set_temperature` | Sets the target. With `wait_until_reached: true` it returns only once the device reports the target reached on a reading taken after the change, and fails if the heater goes off, someone else changes the target, the connection is lost or `timeout` (default 600 s) runs out. The heater must already be on. |
| `storzandbickel_ble.heat_to` | Sets `temperature` (in Home Assistant's unit; optional), turns the heater on (unless `turn_on: false`) and returns once the device reports it is ready. `tolerance` finishes that many degrees early, except on a Venty or Veazy, which don't report a temperature. `timeout` is 600 s by default. |
| `storzandbickel_ble.connect` | Turns auto-connect on and, unless `wait: false`, waits up to `timeout` (default 60 s) for the link. |
| `storzandbickel_ble.disconnect` | Switches heat and air off, confirms on the device that they are off, then turns auto-connect off and releases the link for the phone app. If the device still reports either on, the link is kept and the action fails. |

```yaml
- action: storzandbickel_ble.heat_to
  target:
    entity_id: climate.volcano_hybrid
  data:
    temperature: 185
- action: switch.turn_on
  target:
    entity_id: switch.volcano_hybrid_fan
```

During a heat-up the heater can read off for a second or two, and the link can
drop for a few seconds. Both waits ride that out: they give up only after the
heater has been off for 15 seconds or the link gone for 30. Switching the heater
off in Home Assistant, turning auto-connect off or changing the target ends them
at once.

To decide for yourself what happens next, ask for a response. A target that is
not reached is then an answer instead of an error. `reason` is `reached`,
`timeout`, `heater_off`, `target_changed` or `disconnected`.

```yaml
- action: storzandbickel_ble.heat_to
  target:
    entity_id: climate.volcano_hybrid
  data:
    temperature: 185
    timeout: 900
  response_variable: heat_up
- if: "{{ not heat_up['climate.volcano_hybrid'].reached }}"
  then:
    - action: climate.turn_off
      target:
        entity_id: climate.volcano_hybrid
    - stop: "{{ heat_up['climate.volcano_hybrid'].reason }}"
      error: true
```

Home Assistant skips an entity that is unavailable, so without a response
`heat_to` does nothing, and raises no error, while the vaporizer is out of
range. With a response it fails.

## Removal

1. Go to **Settings → Devices & services → Storz & Bickel BLE**.
2. Open the three-dot menu next to the integration entry and select **Delete**.
   This removes the device and all of its entities.
3. If you installed via HACS, open HACS → **Storz & Bickel BLE** → three-dot menu →
   **Remove**. For a manual install, delete
   `<config>/custom_components/storzandbickel_ble`.
4. Restart Home Assistant.

## Troubleshooting

The [Bluetooth troubleshooting guide](https://justbeanie.github.io/hass-volcano-hybrid/troubleshooting/)
covers a sleeping portable, the phone app holding the connection, range, and a
vaporizer that stops responding.

**The device is never discovered.** Confirm the vaporizer is powered on and that
the phone app is disconnected. Check
**Settings → Devices & services → Bluetooth → ⋯ → Advertisement monitor** and
look for a device named `S&B VOLCANO H`. If nothing shows there, the problem is
Bluetooth reception, not this integration.

**The entry keeps retrying setup.** The vaporizer is in range but the connection
fails. Check the log for `Could not connect`. A vaporizer that is out of range
does not hold setup back: the entry loads and **Link health** shows
**Not in range**.

**Connection drops when you walk away.** If the only adapter is on the Home
Assistant host, range is whatever that host can hear. Adding an ESPHome
Bluetooth proxy in the same room fixes this; the integration automatically
reconnects through whichever adapter or proxy last heard the device.

**Download diagnostics.** Settings → Devices & services → Storz & Bickel BLE → the
three-dot menu → *Download diagnostics*. This includes the raw bytes read from each
characteristic, which is what actually identifies a decoding problem — every bug
fixed in v2.0.0 was diagnosed from those rather than from entity states. The MAC,
serial number and scanner source are redacted, so it is safe to attach to an issue.

**Enable debug logging:**

```yaml
logger:
  logs:
    custom_components.storzandbickel_ble: debug
```

If these checks do not solve the problem, [open an issue](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new/choose)
with the diagnostics download, relevant debug logs, Home Assistant version,
integration version, firmware version, and whether the device is reached through
the host adapter or an ESPHome Bluetooth proxy. Please search [open and closed
issues](https://github.com/JustBeanie/hass-volcano-hybrid/issues?q=is%3Aissue)
first.

## Dependencies

The integration pulls in one PyPI package,
[`bleak-retry-connector`](https://pypi.org/project/bleak-retry-connector/), which
is the same connection helper Home Assistant's own Bluetooth integrations use.
`bleak` itself comes from Home Assistant.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for
the development workflow and run the checks before opening one:

```bash
python -m pytest tests/ && python -m ruff check . && python -m ruff format --check . && python -m mypy
```

## Disclaimer

Not affiliated with or endorsed by Storz & Bickel. The Bluetooth protocol was
determined by observation; use at your own risk.

## License

MIT — see [LICENSE](LICENSE).
