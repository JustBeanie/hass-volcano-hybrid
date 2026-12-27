# How the code works

For anyone changing the code: how a value gets from the vaporizer to a
dashboard, and how a tap gets back. The example is the Volcano's heater. The
files are in `custom_components/storzandbickel_ble/`.

## From the vaporizer to an entity

You press the heat button on the Volcano.

1. **`ble_device.py`** subscribed to status register 1 when it connected. Each
   family lists what it wants in `notify_characteristics`. The notification
   arrives at `_handle_notification`, which every family has its own version of.
2. **`volcano.py`** decodes it in `_apply_status_register`, with the masks at the
   top of the file, and stores the result in its `VolcanoState`. If something
   changed it calls `_notify_listeners`. For three seconds after a command,
   `_trusted_value` keeps what was asked for, because the register lags behind.
3. **`coordinator.py`** registered `_handle_push_update` as a listener. It tells the
   entities with `async_update_listeners`, and fires device triggers from
   `_async_fire_edges`. It does not use `async_set_updated_data`, which would
   put off the next poll, which checks that no push was lost.
4. **`climate.py`**, `switch.py` and the other platforms read their value from the
   state when Home Assistant asks. `available` in `entity.py` decides whether
   there is one to show.

A poll takes the same way from step 2. `_async_poll` in the coordinator calls the
device's `async_update`, every 10 seconds while it is working and every 60 when
it is not. [How data is updated](updates.md) has the details.

**To test it:** the decoding in `tests/test_volcano.py`, `test_crafty.py` or
`test_qvap.py`, by handing bytes to the device
(`test_notification_handler_notifies_listeners` is an example). What the
coordinator does with it goes in `tests/test_coordinator.py`
(`test_a_connected_push_does_not_postpone_the_next_poll`).

## From the dashboard to the vaporizer

You tap **Heat** on the card.

1. **`frontend/storzandbickel-card.js`** calls Home Assistant's own
   `climate.set_hvac_mode`. The card has no way of its own to the device.
2. **`climate.py`** gets `async_set_hvac_mode`, and calls the coordinator's
   `async_turn_heater_on`.
3. **`coordinator.py`** runs it through `async_command`, which turns a Bluetooth
   error into a translated one, tells the entities the new state straight away
   and asks for a poll. Home Assistant shares that poll between commands that
   follow each other closely.
4. **`volcano.py`** takes the lock and a live link with `_link()`, writes the
   characteristic and remembers what was asked for. An *off* is checked and sent
   once more if the register still says *on*. Settings are read back, and fail
   if they did not take.
5. The device pushes its status register, and the way back is the one above. The
   card gets the new state from Home Assistant like any other card.

**To test it:** what is written, and in what order, in the family's test file:
`writes` on the fake client has every write. From an action to the bytes goes in
`tests/test_entities.py`, and what the card calls in `tests/frontend/`.

## Where things go

- A new characteristic or bit needs a row in the [protocol table](PROTOCOL.md).
- The Bluetooth files, `ble_device.py`, `volcano.py`, `crafty.py` and `qvap.py`,
  don't import Home Assistant.
- [CONTRIBUTING.md](https://github.com/JustBeanie/hass-volcano-hybrid/blob/master/CONTRIBUTING.md)
  has the checks and the rules about the Bluetooth lock.
