# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [4.4.4] - 2026-12-27

### Added

- **`storzandbickel_ble.heat_to`**: sets a target, turns the heater on and waits
  until the device is ready, in one step. It can answer whether it got there
  instead of failing (#117). The three script blueprints use it, so they need
  this version; import them again to get the change.
- A [Bluetooth troubleshooting guide](docs/troubleshooting.md) that starts from
  what **Link health** shows (#67).
- **Crafty: Charging** (#52), **battery health** and **charge and discharge
  cycles**, plus **battery voltage** and **current**, which are disabled by
  default and read only while enabled (#139). Worked out by other projects on
  one or two Crafty+, so unconfirmed here.
- **Switches off at** on the portables: when the device will turn its heater off
  by itself. Unlike the countdown in seconds, it doesn't add a row to the
  database on every reading (#133).
- **Venty: Permanent Bluetooth**, from firmware V01.12 (#138).
- Diagnostics list what the device serves over Bluetooth, and a Crafty's
  battery and power values (#53).

### Fixed

- Waiting for the target no longer gives up because the heater reads off for a
  second or the link drops for a few, both normal during a heat-up (#117).
- **Venty and Veazy: the current temperature no longer reads 3276.8 °C.** They
  don't report one, so the Temperature sensor is gone from both, and waiting
  for the temperature goes by their own ready signal (#115).
- Venty: **Find device** is only offered from firmware V01.12, which added it,
  and a serial number read in bootloader mode is ignored (#138).
- The card's heat-up bar animates instead of jumping, and a click is no longer
  lost when the card updates while the button is pressed (#130).
- **After a restart with the vaporizer out of range, the integration loads**
  instead of leaving every entity unavailable until the device is seen (#121).
  Link health says *Not in range*, Auto-connect can be changed, and the device
  connects within a second of being heard. The startup options are applied
  then.
- A device that goes away while Home Assistant is connecting to it is reported
  as out of range, not as refusing the connection (#113).
- A link that drops in the middle of a poll no longer holds up commands while
  the poll tries to reconnect (#47).
- One Bluetooth subscription failing no longer stops the others (#141).
- Several commands in a row no longer poll the device once each. The first
  still refreshes straight away; the rest share one refresh when the 10 second
  cooldown ends (#124).
- Turning the heater or fan back on within a second of turning it off no
  longer switches it off again (#125).
- A heater command followed by a fan command within 3 seconds, or the other way
  around, no longer briefly shows the first one as undone (#127).
- **Volcano: the Vibration, Display while cooling and Display °F switches do
  what they say** (#136). They wrote the opposite of what was asked, so
  changing one did nothing.
- A Volcano or Crafty setting that the device accepts but does not apply now
  fails with an error, instead of the action reporting success (#137).
- A regulation fault no longer raises **Fault raised** again after one failed
  read, and service mode and the display settings no longer go unknown for a
  poll (#131).
- **Volcano: Ready no longer comes on during the heat-up.** The device sets its
  signal a little over halfway to the target, so Ready, **Target reached** and
  the card now also wait for the temperature.
- **Crafty: Ready** stays on while the device holds its temperature, instead of
  going off a couple of seconds after getting there (#116).
- **Target reached** fires once per heat-up. It fired again each time the
  device dipped a little and recovered (#116).
- Commands reach a device that only takes Bluetooth writes without an
  acknowledgment. Asking for one there makes the write fail. Nothing changes for
  the Volcano; whether any Crafty needs this isn't known.
- Crafty: **Error** also shows problems reported in the system and battery
  status, on firmware V02.51 or newer (#51).

### Deprecated

- **Auto-off countdown** on the portables, in favor of **Switches off at**. It
  is disabled on new installs and stays as it is on existing ones (#133).

### Changed

- **The Volcano's temperature follows the device within about a second while it
  heats**, instead of a reading every 10 seconds, and a target set on the device
  shows straight away. It sends both by itself; the polls stay, in case
  one is lost. This adds rows to the database: about three times as many
  temperatures for a session.
- The target temperature moves in 1° steps instead of 5°, and in °F a step
  always moves it (#123).
- Crafty: the switch called *Automatic Bluetooth shutdown* is now **Permanent
  Bluetooth**. On keeps Bluetooth on; the old name said the opposite. What the
  switch does and its entity ID are unchanged (#66).
- Crafty: values the device sends on its own are read once a minute instead of
  on every poll (#48), and one that repeats itself no longer updates every
  entity (#132).
- The card and the status row no longer search every entity in Home Assistant
  on each state change (#129).
- Turning the heater or the pump off shows straight away instead of a second
  later, and **Disconnect** sends both offs together (#126).
- **Connect** and **Set temperature** with a wait poll the device once instead
  of twice, and **Connect** not at all when it is already connected (#128).
- Less Bluetooth traffic: characteristics the device doesn't have are no
  longer asked for on every poll (#56), and a reconnect no longer adds a second
  poll to one that is already running (#46).
- Signal strength and the fixed facts (mains voltage, color) stay available
  while the device is out of range. Signal strength is unknown when nothing
  hears the device (#121).

### Development

- A [protocol table](docs/PROTOCOL.md) with the source of every characteristic,
  command and bit, which a test compares with the code (#59), and a guide to
  [how the code works](docs/architecture.md) (#100).
- Ruff also checks complexity, magic values and pylint's rules (#61).
- Tests check that the minimum Home Assistant version is the same everywhere it
  is written (#98).
- The prerelease test runs fail when Home Assistant reports a deprecation in
  this integration (#31).

## [4.4.3] - 2026-12-07

### Fixed

- Home Assistant 2026.12 no longer logs a deprecation warning for
  storzandbickel_ble at startup. The integration stopped using the `UNDEFINED`
  alias, which Home Assistant removes in 2027.12 (#118).

## [4.4.2] - 2026-11-28

### Fixed

- The setup and options forms render on Home Assistant 2026.12. Startup
  temperatures still round to the nearest whole degree when saved (#111).

### Development

- Use registered labels in the legacy migration tests for Home Assistant
  2026.12 and verify that device and entity labels survive moves from other
  integrations (#102, #108).
- Run CI on Home Assistant 2026.11.0 and 2026.12. The minimum supported
  version is 2026.11.0 (#106).

## [4.4.1] - 2026-11-22

### Changed

- **Deprecated-sensor repairs only appear when there is something to fix**
  (#86). 4.4.0 raised one for every enabled deprecated sensor, so an install
  where nothing used them got seven repairs asking for nothing. Now a repair
  appears only while an automation or script uses the sensor, and it comes
  and goes as they are added, edited or removed, with no restart.
  Dashboards can't be checked, so look at those yourself before disabling
  the sensors.

## [4.4.0] - 2026-11-22

### Fixed

- **An unplugged Volcano no longer logs an ERROR every time it goes away**
  (#39). Going out of sight is its normal state between sessions, so it
  logs one INFO line, as a sleeping portable already did. Entities still go
  unavailable, and the connection lost and restored triggers still fire.
  Refused connections and links that answer nothing still log as before.
- **Turning Auto-connect off can no longer be undone by a poll already in
  flight** (#43). A poll that was waiting for the link when Auto-connect went
  off used to reconnect and hold the vaporizer from the Storz & Bickel app
  for up to a minute. Whether a new link is wanted is now asked again right
  before connecting, and nothing reconnects once the entry is unloading.
- **Crafty+: changing a setting within 30 s of Find no longer restarts the
  buzz** (#44). The find bit is left out of every other settings write.
- **Crafty: setting the target no longer puts back an old boost** (#45). The
  boost written after the target is read off the device first, not taken
  from a poll up to 30 s old.
- **Polling drops to the idle interval when the link is lost** (#49), rather
  than trying every 10 s for a device that is not there. An advertisement
  still reconnects straight away, and a command still restores the fast
  interval.
- **Volcano: a new link reads serial, firmware, model and hours on its first
  poll** (#50), not up to ten minutes later. Screen brightness moves to the
  ten-minute read, since only our own command (shown straight away) or the
  device's menu changes it.
- **Sensors no longer show stale values while Auto-connect is off** (#83).
  Status registers, error history, last fault, hours of operation and the
  Venty and Veazy heating and charging totals go unavailable without a link,
  like every other reading, since the app may be changing them. Only fixed
  facts (mains voltage, a Veazy's color) and signal strength stay available.

### Added

- **The device page shows the Volcano's BLE firmware as its Hardware
  version** (#80), ahead of the BLE firmware sensor going away.

### Deprecated

- **Seven duplicate sensors** (#80), removed in the Home Assistant 2027
  readiness release (#79): connection status, heater status, fan status and
  auto-off time (kept only for v1 entity IDs), and serial number, firmware
  version and BLE firmware version (the device page carries them). Each one
  that is enabled raises a repair naming its replacement and any automation
  or script that still uses it; disabling or deleting the sensor clears it
  straight away. A new install creates all seven disabled.
- **Both migration paths** (#82), removed in the 2027 readiness release
  (#78): the import of a pre-4.0 (`volcano_hybrid`) install, which now logs a
  WARNING when it imports something, and the one-click move from SavageNL's
  or Chuffnugget's integration, whose repair now says to move while it is
  still there. Both keep working exactly as before in 4.4.

## [4.3.3] - 2026-11-17

### Added

- **A Hide presets switch in the card editor.** Hiding presets needed
  `presets: false` written in YAML; the switch, saved as `hide_presets: true`,
  hides every preset button, named lists included. `presets: false` still
  works.

## [4.3.2] - 2026-11-17

### Fixed

- **Boost and superboost set in °F landed a degree low**, the same way targets
  did before 4.3.1. A boost of 19 °F (10.56 °C) was stored as 10 °C; it is
  now rounded to 11 °C on the Crafty, Venty and Veazy.
- **A fractional initial temperature in the options was truncated.** It is
  rounded to the nearest degree.
- **The `set_temperature` action no longer clamps a portable's target in
  silence.** Above 210 °C on a Crafty, Venty or Veazy it now fails with a
  message saying the device's highest target.
- **The card opens on the right preset tab in °F.** With no tab picked yet,
  it chose the list holding the exact target, so at 379 °F the list holding
  380 was not found. It now matches by device setting.

### Changed

- Internal cleanup: one clamp for targets and boosts shared by every device,
  one base class for the description-driven entities, one reconnect timer,
  and American spelling in code comments. Entity IDs, unique IDs and
  translation keys are unchanged.
- The card's plus and minus buttons are labeled "Raise target" and "Lower
  target" for screen readers, since a step in °F is about 2 °F.

## [4.3.1] - 2026-11-17

### Fixed

- **Fahrenheit targets landed a degree low.** The devices store whole °C, and
  the target was truncated rather than rounded, so 380 °F (193.3 °C) became
  193 °C but 379 °F (192.8 °C) became 192 °C and read back as 378 °F. It is
  now rounded to the nearest degree on the Volcano, Crafty, Venty and Veazy.
- **The card's plus and minus did nothing in °F about half the time.** One °F
  is often the same setting on the device. In °F a press now moves one device
  degree, about 2 °F, so every press changes the target.
- **A °F preset is lit when the device is on its setting**, not only on the
  exact °F value, which the device usually reports a degree off.

## [4.3.0] - 2026-11-17

### Added

- **The dashboard card shows the auto-off countdown** while the heater is on.
  A portable's own countdown is shown as it stands; on the Volcano, which
  reports only the delay, it is estimated from when the heater was turned on
  and marked `~`. The status card feature shows it too.
- **Several named preset lists on the card**, under `preset_lists` or
  **Preset lists** in the editor, with a tab for each. The tab you pick is
  remembered per browser.
- **`presets: false`** hides the card's presets.

### Changed

- Documentation and user-facing text are in American English: *Color*,
  *Charge optimization*, *Startup behavior*, *Unrecognized fault*. Entity IDs
  you already have are kept; a Venty or Veazy added from now on gets
  `sensor.<name>_color` and `switch.<name>_charge_optimization`.
- A card's `presets` can also be written as one line, `presets: 180, 190`.

### Fixed

- **After an update the card could run with the previous release's logic.**
  Home Assistant's service worker kept serving the old `card-logic.js`, whose
  address never changed between releases. It is now loaded with the release
  version in its address, like the card itself.

## [4.2.0] - 2026-11-16

### Added

- **A dashboard card** made for a vaporizer rather than a thermostat. It shows
  the temperature the device is at, a bar that fills as it heats to the
  target, Heat and Fan buttons, and one-tap presets for the temperatures you
  use. Add it from the card picker and choose the device; there is no resource
  to install, and it follows your theme.
- **A status card feature**: *Heating*, *Ready*, or the reason the device is
  not connected, plus battery and *Find device* on a Crafty, Venty or Veazy.
  It can be added to any tile or thermostat card for the device.
- **Blueprints.** Three scripts for the Volcano (fill a bag, a bag session,
  and stepping up through temperatures) and an automation for any device that
  runs your actions when it reports it is ready. Import them from the README.
  The scripts turn the air and the heat off if the temperature is not reached
  or the connection drops.

### Changed

- Releases now carry a zip built by a workflow, which is what HACS installs
  from. Publishing a release whose tag does not match the integration's
  version fails instead of shipping the mismatch.
- The README has a safety section: what the integration re-sends, what it
  never repeats, and why the device's own auto-off timer still matters.

## [4.1.2] - 2026-11-16

### Fixed

- **The device page keeps its serial number, firmware and model current.**
  They were written once, when the entities were created. A Crafty, Venty or
  Veazy that was asleep when Home Assistant started showed none of them until
  the entry was reloaded, and a firmware update was not reflected either.
- **A wait that times out no longer makes the device look unavailable.** If
  *Set temperature* with *Wait until reached*, or *Connect*, ran out of time
  while a poll was in flight, the poll was canceled and counted as a failed
  update, so every entity went unavailable until the next one.

### Changed

- The README shows what the device page looks like.
- The tests also run against the newest Home Assistant published, betas
  included, so a deprecation is noticed before it reaches a release. That run
  reports and does not block.

## [4.1.1] - 2026-11-16

### Fixed

- **A setup that failed part-way no longer keeps the vaporizer's connection.**
  If anything went wrong after Home Assistant had connected, the link stayed
  open with nothing left to close it, so neither the phone app nor a retry
  could get in until Home Assistant was restarted.
- **A startup option that cannot be applied no longer fails the whole device.**
  If *Start the fan on startup* or the initial temperature could not be written, the
  entry failed and stayed failed until it was reloaded by hand. A portable that
  was asleep at startup hit this every time. It is now logged as a warning and
  setup carries on.
- **Reconfigure no longer reports a working vaporizer as unreachable.** It
  tested with a second connection while the device's only connection was
  already in use by the integration itself. A running device is now re-tested
  by rebuilding its own link, and is left connected rather than reloaded.
- **Reconnect after delay waits its full time with auto-connect on.** The
  first advertisement after the link dropped used to reconnect about a second
  later, so the configured delay never ran.
- **Turning auto-connect off in the moment before a reconnect no longer stops
  later reconnects.** Advertisements were ignored from then on until the entry
  was reloaded.
- **A replaced link reporting its disconnect late no longer drops the new
  one.** The live connection was forgotten while still open.
- **A link is always closed when it is thrown away**, including when clearing
  its cached service table fails first.
- Waiting for a temperature no longer logs "Future exception was never
  retrieved" when the wait is aborted and times out at the same moment.

### Changed

- Error messages say "the device" instead of "the Volcano Hybrid", since they
  are also shown for a Crafty, Venty or Veazy.
- The GitHub workflows run with a read-only token, which closes the five
  open code-scanning alerts, and Dependabot keeps the actions they use current.
- Bug reports and feature requests are now forms, and there is a security
  policy.

## [4.1.0] - 2026-11-09

### Changed

- **Home Assistant 2026.11 or newer is now required.** Everything below uses
  APIs that older versions do not have.
- **Reconfigure keeps working on Home Assistant 2026.12.** It reloaded the
  entry through a helper that 2026.12 refuses for an entry with an update
  listener, which this one has for its options. It now schedules the reload
  itself.
- **No more deprecation warnings in the log.** Home Assistant 2026.11 warned
  about this integration on every start, and some of those calls stop working
  between 2027.8 and 2027.11:
  - The climate entity reports its temperatures under the new `native_*`
    names.
  - Device triggers and the actions find the device the way Home Assistant now
    expects, now that a device belongs to exactly one config entry.
  - Moving a device over from the pre-4.0 version or another integration moves
    the device in one step, instead of the add-then-remove sequence Home
    Assistant has deprecated. Entity IDs, areas and labels still come across.
- **Repairs are tied to their config entry.** Removing a vaporizer now removes
  its connection repairs too, and a "move this device" offer goes away when the
  other integration's entry is removed.

### Removed

- `async_migrate_entry`. Home Assistant itself now refuses an entry from a
  newer version before this would run, so it no longer did anything.

### Development

- Tests now use Home Assistant's own `pytest-homeassistant` package, which
  replaces the retired `pytest-homeassistant-custom-component`, and run against
  Home Assistant 2026.11 on Python 3.14.
- Schemas import `probatio`, Home Assistant's validation library since 2026.10,
  directly instead of through the `voluptuous` alias.

## [4.0.1] - 2026-10-22

### Fixed

- **Upgrading from 3.x did not move anything.** Home Assistant only starts a
  custom integration that already has an entry of its own, and straight after
  the rename this one has none, so the code that adopts the old entry never
  ran. The device showed up as a *new* discovery instead, next to the old entry
  that was still working. Discovery now starts the integration, which adopts
  the old entry with its entity IDs, or raises the "remove the old folder"
  repair if the old copy is still installed.
- **A device another integration already has is no longer offered as new.**
  Discovering, picking or typing the address of a device the pre-4.0 version,
  SavageNL's or Chuffnugget's integration has ends in a message pointing to the
  move instead. Adding it again would have created a second set of entities
  and two integrations fighting over one Bluetooth connection.
- **Adoption never takes a device from an old entry that is still running.**
  If the old copy is still installed and loaded, its entities and connection
  are left alone until it is removed.

## [4.0.0] - 2026-10-21

### Changed

- **The integration is now "Storz & Bickel BLE", domain `storzandbickel_ble`.**
  Another HACS integration also uses `volcano_hybrid`, and two integrations
  cannot share a domain. Your existing setup is moved across automatically on the
  first restart after updating: the device and every entity keep their entity
  IDs, areas, labels, aliases, voice exposure and disabled state, so automations,
  scripts and dashboards keep working without edits. See
  [Upgrading from 3.x](README.md#upgrading-from-3x).
- After an advertisement the integration waits the auto-connect delay before
  connecting, so it uses the strongest adapter or proxy rather than the first.
- Heater-off and fan-off are re-sent once if the device still reports them on a
  second later. On-commands are never repeated.
- The auto-off delay can be set from 20 to 180 minutes, down from 1–180. A
  shorter delay set on the device itself is still read and shown.
- When devices have been discovered, adding one starts with a choice: pick a
  discovered device or enter an address. Every option, and the device types on
  the manual step, is translated.

### Added

- **Moving from another integration.** A device set up in SavageNL's Volcano
  Hybrid integration or Chuffnugget's Volcano Integration is offered as a repair:
  accept it and the device moves here, keeping its area and name, and every
  entity that means the same thing here keeps its entity ID. Nothing is moved
  unasked. See
  [Moving from another integration](README.md#moving-from-another-integration).
- **Experimental support for the Crafty / Crafty+, Venty and Veazy.** Implemented
  from Storz & Bickel's web app by way of SavageNL's protocol descriptions; not
  run on hardware by this project, so please report how it goes with the
  diagnostics attached. Each device is recognized from its advertisement, or can
  be added by address with its type chosen.
  - They share the Volcano's self-healing Bluetooth link, link-health sensor,
    auto-connect switch, reconnect buttons, device triggers and actions.
  - They sleep to save battery: being out of reach is normal for them, so setup
    does not wait for one and no connection repairs are raised.
  - Their own entities: battery, auto-off countdown, boost (and on the Venty and
    Veazy superboost) temperature, brightness, vibration, find device, and the
    charging and display settings each device has. See the README.
  - A Crafty below firmware V02.51 is watch-only: its controls show as
    unavailable. A Venty or Veazy in its bootloader is never controlled.
- **Device triggers**: reached the target temperature, reported a fault, lost
  its Bluetooth connection, connection restored. Each fires once per change and
  never for the state found at startup.
- **Actions** for scripts, each failing loudly instead of letting a script carry
  on past a step that did not happen:
  - `set_temperature` with `wait_until_reached`: returns once the device reports
    the target reached on a fresh reading. It stops with an error if the heater
    goes off, the target is changed elsewhere, the link drops or the timeout
    runs out.
  - `connect`: turns auto-connect on and waits for the link.
  - `disconnect`: switches heat and air off, confirms it on the device, then
    turns auto-connect off and releases the link. If either is still on, the
    link is kept and the action fails.
  - The device can be left out when only one is set up. Read-only users cannot
    call them.
- **Link health** sensor: `connected`, `auto_connect_off` or why the link is
  down, with recoveries, link resets, adapter-cache resets and the last outage's
  length as attributes. The self-healing used to be invisible.
- **Auto-connect** switch, on by default. Off hands the device to the Storz &
  Bickel app straight away: no reconnecting on advertisements or polls, no
  connection repairs. Controls stay usable and connect on demand, releasing the
  link again after a minute idle.
- **Ready** binary sensor, from the device's own "target reached" signal. The
  climate action uses the same signal: **Heating** until reached, **Idle** while
  holding.
- **Reconnect** and **Reconnect after delay** buttons, disabled by default: manual
  overrides for a link that already heals itself.
- **Firmware** update entity for the Volcano, report-only and **disabled by
  default** because it has not been checked against a device that was actually
  behind. A weekly workflow asks Storz & Bickel's endpoint and opens an issue
  when new firmware is published.
- Signal strength, connected-via (adapter or proxy) and mains voltage diagnostic
  sensors, disabled by default.
- Adding a device by typing its Bluetooth address, including one not yet in
  range.
- Options for the auto-connect delay (1 s) and the delayed-reconnect wait (11 s).
- A repair, "Remove the old Volcano Hybrid folder", raised if the pre-rename
  copy is still installed. Nothing is moved while it is there, because both
  copies would compete for the device's one Bluetooth connection.

### Fixed

- The device page shows the device's own model, and its model class as reported
  by the device itself.

### Development

- The Bluetooth link code is shared by every device family (`ble_device.py`);
  the Volcano's behavior is unchanged and its whole test suite runs against it.
- Shared code is named after Storz & Bickel rather than the Volcano, and typed
  accessors replace `Any` and attribute lookups by name.
- CI requires 100% line and branch coverage, treats warnings from the
  integration and un-awaited coroutines as errors, checks the translation files
  against the code, and reports the coverage of every changed line.
- The default branch is now `master`.

## [3.3.2] - 2026-10-06

### Fixed

- **A half-connected Volcano no longer needs a reload.** A link could come up with
  only part of its Bluetooth service table: status updates kept arriving, but there
  was no current temperature and every command (heat, fan, screen) failed with
  "Characteristic ... was not found!". Because the status register still answered,
  the existing self-heal never fired, and dropping and reconnecting reused the same
  cached table. Now:
  - every connect checks the characteristics every Volcano has, and rediscovers the
    service table once if any are missing;
  - a command that hits a missing characteristic rebuilds the link and retries once;
  - a poll where status answers but neither temperature does is treated as a dead
    link (new `stale_gatt` failure kind), recovered the same way as one that answers
    nothing, and raises the same "unresponsive" repair if it persists.

## [3.3.1] - 2026-10-04

### Fixed

- **The temperature updated every 15 seconds or more while heating, not 10.** Every
  status-register notification reset Home Assistant's poll timer, and a
  notification carries no temperature, so each one postponed the next temperature
  read by a full interval. 3.3.0 made this much worse by publishing every
  status-bit change, including the "target reached" bit that flickers as the heat
  block holds its setpoint. Notifications now update the entities without touching
  the poll schedule.

## [3.3.0] - 2026-10-04

The status registers are decoded. Until now the integration used two bits of one
register — heater and fan — and named two switches after registers it could not
explain. The firmware decode in magikh0e's
[Volcano BLE spec](https://github.com/magikh0e/home-assistant-volcano-hybrid/blob/main/VOLCANO_BLE_SPEC.md)
covers the rest. This release also ships the 3.2.0 connection fixes below, which
were never released on their own.

### Added

- **Heater/pump fault** binary sensor: the heater timing fault that stops both the
  heater and the pump. Its attributes carry the heater-only fault, the pump
  interlock fault and any regulation faults from status register 2.
- **Service mode** binary sensor: the burn-in mode, which heats the device to
  230 °C for ten minutes.
- **Last fault** sensor. It reads the device's error history rather than reprinting
  it: it names the newest logged fault, and its attributes carry the whole log,
  decoded and raw.
- Raw hex sensors for status registers 2–5 and error history 1–2, disabled by
  default. Registers 4 and 5 are not decoded yet and stay unknown on a device that
  does not report them.
- **Display Fahrenheit** switch, disabled by default.

### Fixed

- **The two `Register` switches never did what they claimed.** They read the whole
  register as one on/off value and wrote a single byte. The settings are single
  bits — display while cooling is register 2 bit 12, vibration is register 3 bit 10,
  both inverted — and the device expects a four-byte set/clear word. They are now
  named **Display while cooling** and **Vibration**, decode the right bit, write the
  right word, and read the register back afterward, so a write the device rejects
  does not show as applied. Existing entity IDs (`switch.<name>_register_2` and
  `_register_3`) are unchanged.

### Changed

- Status register 2 is read on every poll rather than every ten minutes, since
  service mode and the regulation faults live there.
- The **Raw register** sensor is now named **Status register 1**. Its entity ID is
  unchanged.

## [3.2.0] - 2026-08-15 (unreleased; shipped in 3.3.0)

A repair issue told the user to close the Storz & Bickel app on their phone. The
app was not open — Home Assistant held the only connection to the vaporizer, and
the failure it was reporting could not have been caused by anything else.

### Fixed

- **"Refusing connections" was raised for a device that had accepted the
  connection.** Every `VolcanoConnectionError` counted toward the contention
  threshold, whatever it was. So when the vaporizer let Home Assistant in and
  then answered no reads, the integration reported it as a refused connection and
  offered advice — close the phone app, turn off its Bluetooth — that nothing
  could act on. Failures now carry what kind they are, and only a refusal at the
  connect stage can raise that issue; it is the one shape another client holding
  the single allowed connection can actually produce.

- **A link that answered nothing could not recover on its own.** The dead client
  was left in place, and while bleak still considered it connected every later
  poll was handed the same one straight back. The only way out was reloading the
  config entry by hand — which is exactly what fixing the (wrong) repair did, and
  the only reason it appeared to help. The link is now thrown away and rebuilt,
  clearing the cached GATT service table with it, so the next poll reconnects
  from scratch. Three of those in a row also clears the adapter's own cached
  table.

### Added

- **A repair that describes the failure that actually happened.** If the
  vaporizer is still unresponsive after the link has been rebuilt and every cache
  cleared, it says so: connected but not answering, and a power cycle is what
  clears it. Raised one cycle after the last automatic remedy, so it never asks
  for a power cycle the next poll was about to make unnecessary.

### Changed

- The single "answered no reads" warning now carries the underlying Bluetooth
  error. It was logged at debug and therefore lost, which left a real outage
  impossible to explain after the fact — a stale service table and a device that
  has stopped responding produced identical log lines.

## [3.1.3] - 2026-09-06

### Fixed

- Added local Home Assistant brand assets so the integration uses the approved
  Volcano Hybrid HA × S&B icon and logo instead of the generic fallback icon.
- Added matching staging assets for a future Home Assistant brands submission.

## [3.1.2] - 2026-09-05

### Added

- Direct **Open in HACS** and **Add to Home Assistant** buttons for the two
  installation steps.
- Repository release and workflow badges, plus the approved Volcano Hybrid
  branding lockup.

### Changed

- Moved the HACS button next to the HACS installation instructions so it is
  available where users need it.
- Expanded installation, troubleshooting, contribution and release-history
  guidance in the README.

## [3.1.1] - 2026-08-15

### Fixed

- **Reconnecting after a power cycle could sit behind a debouncer cooldown.**
  3.1.0 made a fresh advertisement trigger a reconnect, which is the right signal,
  but routed it through `async_request_refresh` — and that debouncer has a ten
  second cooldown which any recent command has already started. So the reconnect
  waited out whatever was left of it. Measured on hardware: 10-15 seconds when a
  command had just run, under a second when the cooldown happened to have expired.
  The advertisement path now refreshes directly. A guard flag keeps a burst of
  advertisements to one attempt at a time, and clears afterward whether or not
  the attempt succeeded, since an advertisement means the device really is there.

## [3.1.0] - 2026-08-15

Unplugging the vaporizer and plugging it back in is how the thing is actually used,
but the integration treated the device returning as an error to recover from rather
than the expected case. Recovery worked by luck: on one instance the same day it
took under a second four times, eleven seconds once, twenty-nine minutes once and
just under eight hours once.

### Fixed

- **A device Home Assistant could no longer hear was still connected to.** The
  coordinator only ever *overwrote* the cached `BLEDevice`, never cleared it, so
  after the first setup it was never `None` and the cheap "not currently visible"
  guard was dead code. Every poll of an unplugged Volcano instead worked through a
  full connection ladder — nine attempts, six proxies — while holding the GATT lock.
  Since every command needs that same lock, pressing the heater switch during an
  outage blocked for the length of the ladder and then failed, which is what the
  dashboard shows as the device not responding. The lookup result is now recorded
  whether or not it found anything, and connection attempts are capped.
- **Nothing reacted to the device coming back.** A fresh advertisement was adopted
  for future reconnects but never triggered one, so recovery waited for a scheduled
  poll to happen to land after the device returned and outside an in-flight retry.
  Hearing the vaporizer now refreshes immediately when the link is down.
- **An entry that failed setup waited out its backoff.** Setup needs the device
  reachable, so having it switched off at startup parked the entry in `SETUP_RETRY`
  behind an exponential backoff — the twenty-nine minute case. The advertisement
  callback that would have noticed the device return was registered *after* the
  point that raises, and was entry-scoped, so it was torn down along with the failed
  setup. The watcher now lives at component scope, above any individual entry.
- **A dropped link was recorded as a successful update.** The disconnect handler
  published through `async_set_updated_data`, which sets `last_update_success` and
  resets the refresh timer. So an outage counted as a success: the consecutive
  failure counter never moved, which skewed the connection-contention repair, and
  the diagnostic sensors kept reporting available right through it.
- **A link that answered nothing reported as connected.** Failed reads are tolerated
  individually, which is right for firmware missing an optional characteristic, but
  a proxy can drop the device without bleak firing the disconnect callback. Every
  read failing now fails the poll instead of stranding the entities on stale values.

### Changed

- **Polling now follows what the device is doing.** 10 seconds while the heater or
  fan is running, 60 once both are off, and straight back to 10 on any command. The
  10 second figure was chosen so the climate card keeps up with the heat block, and
  there is no ramp to keep up with on a vaporizer that is sitting cold — it was
  costing roughly 8,600 polls and ~2,100 recorder rows a day to watch nothing
  happen. Safe because the status register is a notification subscription, so
  pressing heat on the device itself still shows up straight away.
- **Serial number and firmware are read once per connection** rather than every ten
  minutes. They cannot change while a connection is open. A reconnect reads them
  again, since it may be a different device.
- **Setup no longer connects on its own.** The coordinator's first refresh already
  connects, so doing it beforehand was a second round trip and a second, differently
  worded failure message for the same problem. The now-unused `cannot_connect`
  exception string has gone with it.

## [3.0.0] - 2026-08-11

**Breaking.** The two custom actions are gone. Any automation, script or dashboard
calling them will fail with "service not found".

### Removed

- `volcano_hybrid.fan_timer`
- `volcano_hybrid.screen_animation`

Both were convenience wrappers over entities the integration already exposes, so
nothing is actually lost — the same behavior is a few lines of built-in actions,
and the **Use cases** section of the README now shows exactly that. A fan timer is
`switch.turn_on`, a `delay`, and `switch.turn_off`; a screen animation is a `repeat`
over `light.turn_on`. The one behavioral difference is that a `delay` does not
survive a Home Assistant restart, where the old action's timer was canceled
cleanly on unload.

Removing them also removed roughly 180 lines of coordinator machinery that only
those two actions could reach.

### Fixed

- **The connection-contention repair could only fire once.** The success handler
  reset a differently-spelled attribute than the failure handler incremented, so
  the consecutive-failure counter never returned to zero. After the first episode
  the `== threshold` check could never match again and later contention went
  unreported. Caught while removing the actions; there is now a test that runs two
  separate episodes.

## [2.1.1] - 2026-08-11

### Fixed

- **Diagnostics could leak the Bluetooth address.** When an advertisement carries
  no local name, habluetooth reports the address as the name, so the MAC appeared
  verbatim in the `advertised_name` field of a dump that is otherwise redacted for
  sharing. Found on real hardware; the test fixture always had a name, so the
  original tests could not have caught it. A genuine advertised name is still
  reported, since that is useful and is not an identifier.
- Migrating a version 1 entry that never had an initial temperature no longer
  carries an explicit `None` into the options, where it showed as a
  populated-but-empty setting.

## [2.1.0] - 2026-08-11

Reaches **Platinum** on the [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/),
up from Bronze. Existing installations migrate automatically and keep every entity ID.

### Added

- **Options flow.** The initial temperature and "start the fan on startup" settings
  moved out of the config entry data and into options, so they can be changed from
  the Configure button instead of requiring the integration to be deleted and
  re-added. Config entry version 3; the move happens in place.
- **Reconfigure flow** that re-tests the stored address, so "can Home Assistant
  still reach my vaporizer?" is answerable without reading the log.
- **Diagnostics**, including the raw bytes read from each characteristic. Every
  decoding bug fixed in 2.0.0 was diagnosed from those rather than from entity
  states. The MAC, serial number and scanner source are redacted.
- **A repair issue for connection contention.** A Volcano accepts one Bluetooth
  connection at a time, so a device that is advertising but refusing to connect
  almost always means the Storz & Bickel phone app is holding the link. The repair
  says so and offers a retry. It is gated on the device actually being in range, so
  a vaporizer that is simply switched off never raises it.
- **Faster recovery.** A device rediscovered while its entry is retrying reloads
  immediately instead of waiting out the backoff.
- Documented supported devices, configuration options, how data is refreshed, use
  cases and known limitations.

### Changed

- Connectivity is now logged once when it drops and once when it returns, rather
  than relying on the coordinator's incidental behavior.
- `PARALLEL_UPDATES = 0` on every platform.
- Fully strict-typed: `py.typed`, complete annotations, and mypy at Home Assistant's
  strict settings in CI.
- Test coverage is now above 95% for **every module** individually, not just
  overall, and CI enforces it. 94 tests, 99% overall.

### Fixed

- A repair-issue check read a mis-renamed attribute, raising `AttributeError` inside
  the update-failure handler where the coordinator swallowed it. Caught before
  release by the test added for the feature.

## [2.0.0] - 2026-08-10

Rebuilt on Home Assistant's Bluetooth stack and brought up to the
[Bronze quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).

Existing installations migrate automatically. **All entity IDs are preserved**,
so automations, scripts and dashboards keep working — only the internal device
identifier and entity unique IDs change, and both are rewritten in place.

### Fixed

- **The reported temperature was wrong.** The temperature characteristic is a
  little-endian *signed* 32-bit value in tenths of a degree; it was being read as
  an unsigned 16-bit value. Every genuine reading failed the plausibility check
  and was discarded, logging
  `Received unreasonable temperature reading: 6536°C` on every poll.
- **The displayed temperature came from the status register, not the sensor.**
  A heuristic pulled the high byte out of the status word and accepted it as a
  temperature if it landed between 40 and 230. Because the fan flag is `0x2000`,
  running the fan put `0x28` (= 40) in that byte, so the integration reported a
  steady 40 °C that had nothing to do with the device. Removed.
- **Two deadlocks in the BLE layer.** `connect()` held the connection lock and
  then called helpers that took the same non-reentrant lock, so the initial
  temperature read could never succeed. The command path had the same shape with
  no timeout, permanently wedging every subsequent command. All GATT traffic now
  goes through a single lock acquired at exactly one level.
- **Reconnecting re-applied the setup options.** Any Bluetooth blip re-ran
  "start the fan" and rewrote the initial temperature. These now apply once per
  startup or reload.
- **The screen brightness was never read from the device**, so it reported a
  hardcoded 70 % regardless of reality.
- **The raw register sensor was permanently `unknown`** — its work sat in
  `async_update`, which a `CoordinatorEntity` never calls.
- **Auto-off parsing** no longer guesses between seconds and minutes, and no
  longer silently falls back to 30 minutes.
- **Light brightness** no longer loses a step converting between 0–255 and 0–100.
- **Setup no longer reports success when the device is unreachable**; the entry
  retries instead of loading entities that can never work.
- **Fan timers are canceled on unload**, so a pending timer can no longer
  operate the device after the integration has been removed.
- **Fixed the documentation and issue tracker URLs**, which pointed at a
  repository that does not exist.

### Added

- **Automatic discovery now works.** The Bluetooth matcher was `VOLCANO*`, but
  the device advertises as `S&B VOLCANO H`, so it never matched and the
  integration always had to be added by hand. It now matches on the Storz &
  Bickel manufacturer ID and the correct name.
- **Support for ESPHome Bluetooth proxies.** Connections are established through
  Home Assistant's Bluetooth manager, so the vaporizer no longer has to be in
  range of the Home Assistant host, and reconnects follow whichever adapter or
  proxy last heard it.
- `binary_sensor.<name>_connection` with the connectivity device class.
- An `hvac_action` on the climate entity, so dashboards can tell heating from idle.
- A full test suite, including 100 % coverage of the config flow.
- Removal instructions and documented actions in the README.

### Changed

- Actions are registered in `async_setup` with validated schemas, so they exist
  even when no device is loaded and a missing `duration` can no longer reach
  `asyncio.sleep`.
- Runtime state moved to `ConfigEntry.runtime_data`.
- Device and entity metadata moved into a shared base class instead of being
  copy-pasted across every platform.
- Sensors gained proper units, device classes and state classes; hours of
  operation is now a `total_increasing` duration and can be graphed.
- The debug entities (raw register, connection status, heater/fan status text)
  are disabled by default on new installs. Existing ones stay enabled.
- The current temperature reports `unknown` while the heater is idle instead of
  the device's −18 °C placeholder.

### Removed

- The unregistered `set_temperature` action declaration and the orphaned
  `next_sesh` translation, neither of which existed in the code.
- `brand.json` and the bundled logos, which do nothing inside a custom component;
  they now live in `brands/` for submission to the Home Assistant brands
  repository.
- `utils/get_mac_address.py`, made obsolete by working discovery.
- The bundled `automation/`, `script/` and `custom_templates/` folders moved to
  `examples/`.

## [0.1.0] - 2023-09-01

### Added

- Initial release
