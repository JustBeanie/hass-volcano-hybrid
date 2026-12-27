# How data is updated

The integration holds a **persistent Bluetooth connection** rather than connecting
for each read. Over that connection:

- **As it happens**, the Volcano sends its temperature, target, heater, air and
  fault state by itself, as a BLE notification. The temperature is shown at most
  once a second while the heater or fan is running, and every 30 seconds while
  it cools down, to keep the database small.
- **Every 10 seconds while the heater or fan is running** a poll reads the same
  values, because nothing says when a notification was lost.
- **Every 60 seconds once both are off.** Pressing a button in Home Assistant
  restores the fast interval immediately.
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
