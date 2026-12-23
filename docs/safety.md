# Safety

**Do not leave the device heating unattended.** This integration can switch a
heating element on from an automation, and Bluetooth is not a link to trust
with that on its own.

**Always keep an auto-off set.** It is the one safeguard that runs on the
device itself, so it still works when Home Assistant, Bluetooth or an
automation does not. Set the Volcano's **Auto-off time** to the shortest delay
that suits how you use it (20 to 180 minutes here). Don't raise it to cover a
long session; switch the heater on again instead. A portable uses its own
auto-off, and its **Auto-off countdown** shows how long is left.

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
