# Troubleshooting

## Find your case

Start with the **Link health** sensor on the device page.

| Link health | What you see | Go to |
| --- | --- | --- |
| Not in range | A Crafty, Venty or Veazy you haven't touched for a while | [A portable is asleep](#a-portable-is-asleep) |
| Not in range | A Volcano, or a portable that is awake | [Out of range or unplugged](#out-of-range-or-unplugged) |
| Connection refused | The vaporizer is nearby but won't let Home Assistant in | [The app holds the connection](#the-app-holds-the-connection) |
| Connected but not responding, or Incomplete service table | It accepts the connection, then doesn't answer | [Connected but not responding](#connected-but-not-responding) |
| Auto-connect off | Home Assistant is leaving the vaporizer alone on purpose | Turn on the **Auto-connect** switch |
| Command failed | A command didn't reach the vaporizer | Try again, then [report it](#report-a-connection-problem) |
| Connected | The link is up | [Report it](#report-a-connection-problem) if something else is wrong |

If the device was never added, see [The device is never discovered](#the-device-is-never-discovered).

### A portable is asleep

A Crafty, Venty or Veazy turns Bluetooth off when idle. Its entities are
unavailable until it wakes. This is normal, so there is no repair. Turn the
device on and Home Assistant connects when it hears it.

To keep Bluetooth on, turn off **Automatic Bluetooth shutdown** (Crafty) or turn
on **Permanent Bluetooth** (Veazy). Both use more battery. You can only change
them while the device is connected.

### The app holds the connection

The vaporizer accepts one Bluetooth connection at a time. Close the Storz &
Bickel app, or turn off Bluetooth on that phone or tablet. Then open the repair
and select **Submit** to retry.

To use the app on purpose, turn off **Auto-connect**. Turn it back on when you
are done.

### Out of range or unplugged

No adapter or proxy can hear the vaporizer. Plug it in and turn it on. If it is
far from the Home Assistant host, add an ESPHome Bluetooth proxy in the same
room. The proxy must support active connections.

Home Assistant reconnects when it hears the vaporizer again. You don't need to
press anything. The integration also loads normally after a restart while the
vaporizer is out of range, and **Link health** shows **Not in range**.

### Connected but not responding

This is not the app: the vaporizer let Home Assistant in. Home Assistant drops
and rebuilds the link by itself. If that keeps failing, switch the vaporizer off
at the plug, wait a few seconds, switch it on, and select **Submit** in the
repair. A portable gets no repair. Turn it off and on.

### The device is never discovered

Power on the vaporizer and disconnect the phone app. Open **Settings → Devices &
services → Bluetooth → ⋯ → Advertisement monitor**. A Volcano shows as
`S&B VOLCANO H`. If it isn't listed, the problem is Bluetooth reception, not
this integration.

## Where to look

Open **Settings → Devices & services → Storz & Bickel BLE**, then the device.

| What | Where | Enabled by default |
| --- | --- | --- |
| **Link health** | Device page, diagnostic sensors | Yes |
| **Connection** | Device page, diagnostic sensors | Yes |
| **Auto-connect** | Device page, configuration | Yes |
| **Connected via**: the adapter or proxy in use | Device page | No |
| **Signal strength**: from the last advertisement heard | Device page | No |
| **Reconnect** and **Reconnect after delay** buttons | Device page | No |
| Repairs | **Settings → System → Repairs** | Shown only when there is a problem |
| Diagnostics download | The integration's three-dot menu → **Download diagnostics** | Always there once loaded |

To enable an entity, open the device page, show the disabled entities, select
the one you want and turn on **Enabled**.

**Connected via** has a value only while connected. **Signal strength** is
unavailable when the vaporizer is out of range. The **Link health** attributes
show the last failure, the last recovery and how often the link was reset.

The two connection repairs appear only after several failures in a row:

- *… is refusing connections*: the vaporizer is in range but turns Home
  Assistant away.
- *… is connected but not responding*: it accepted the connection and answered
  nothing.

Neither appears for a portable, or while **Auto-connect** is off.

## When the reconnect buttons help

Home Assistant retries by itself, so you rarely need them.

- **Reconnect** drops the link and connects again at once. Use it after you close
  the app, or when the link seems stuck.
- **Reconnect after delay** drops the link, waits (11 seconds unless you changed
  **Delayed reconnect wait**), then connects. Use it after you move the
  vaporizer or add a proxy, so the best adapter or proxy can be picked.

Neither helps while the vaporizer is asleep, unplugged or out of range. With
**Auto-connect** off, a button connects for about a minute, and the next check
after that lets go.

## Report a connection problem

**Download diagnostics.** Settings → Devices & services → Storz & Bickel BLE → the
three-dot menu → *Download diagnostics*. This includes the raw bytes read from each
characteristic, which is what actually identifies a decoding problem — every bug
fixed in v2.0.0 was diagnosed from those rather than from entity states. The MAC,
serial number and scanner source are redacted, so it is safe to attach to an issue.
It also holds the link health and the signal strength. Download it while the
problem is happening.

**Enable debug logging:**

```yaml
logger:
  logs:
    custom_components.storzandbickel_ble: debug
```

If these checks do not solve the problem, [open an issue](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new/choose)
with:

- the diagnostics download
- debug logs that cover the failure
- the **Link health** state and its attributes
- the repair title, if there is one
- the device model and firmware version
- the Home Assistant and integration versions
- the **Signal strength** reading, and roughly how far away the vaporizer is
- whether the Storz & Bickel app was open

For a **local adapter**, add the adapter model and the kind of Home Assistant
install. For an **ESPHome proxy**, add the board, the ESPHome version, the proxy's
`bluetooth_proxy` settings and its logs from the same time. Diagnostics hide
which adapter or proxy was used, so say which one it was.

Please search [open and closed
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
