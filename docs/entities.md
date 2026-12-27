# Entities and triggers

![The Volcano Hybrid's device page in Home Assistant: climate control, fan, heater and screen switches, target temperature, fault and ready sensors, auto-connect and auto-off time](images/device-page.png){ width="340" }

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
| `switch.<name>_auto_connect` | See [Auto-connect](install.md#auto-connect) |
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

## Deprecated sensors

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

## Device triggers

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
