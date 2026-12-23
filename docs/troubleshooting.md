# Troubleshooting

**The device is never discovered.** Confirm the vaporizer is powered on and that
the phone app is disconnected. Check
**Settings → Devices & services → Bluetooth → ⋯ → Advertisement monitor** and
look for a device named `S&B VOLCANO H`. If nothing shows there, the problem is
Bluetooth reception, not this integration.

**The entry keeps retrying setup.** Home Assistant will not set the integration
up until it can actually reach the device, by design. Check the log for
`is not visible to any Bluetooth adapter or proxy` (reception) versus
`Could not connect` (something else holds the connection).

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
