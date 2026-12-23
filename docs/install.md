# Install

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

See the [release history](https://github.com/JustBeanie/hass-volcano-hybrid/blob/master/CHANGELOG.md) for changes between versions.

### Manual

1. Download the latest release from the
   [releases page](https://github.com/JustBeanie/hass-volcano-hybrid/releases).
2. Copy the `custom_components/storzandbickel_ble` folder into your Home Assistant
   configuration directory, so you end up with
   `<config>/custom_components/storzandbickel_ble/manifest.json`.
3. Restart Home Assistant.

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

## Removal

1. Go to **Settings → Devices & services → Storz & Bickel BLE**.
2. Open the three-dot menu next to the integration entry and select **Delete**.
   This removes the device and all of its entities.
3. If you installed via HACS, open HACS → **Storz & Bickel BLE** → three-dot menu →
   **Remove**. For a manual install, delete
   `<config>/custom_components/storzandbickel_ble`.
4. Restart Home Assistant.
