# Supported devices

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
[roadmap](https://github.com/JustBeanie/hass-volcano-hybrid/blob/master/ROADMAP.md) tracks what is still to be confirmed for each one.

They also behave differently from the Volcano in one way that matters: they are
battery devices that switch Bluetooth off when idle. Their entities show as
unavailable while the device sleeps and come back when it wakes, without errors or
repairs. The **Permanent Bluetooth** switch keeps Bluetooth on, at the
cost of battery life.

## Entities on the portable devices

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
