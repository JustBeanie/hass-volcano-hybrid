# Protocol

Every characteristic, command and bit the integration uses, with where its
meaning comes from. `tests/test_protocol_traceability.py` compares this page
with the code in both directions, so a constant without a row fails CI.

## How sure it is

| Confidence | Meaning |
| --- | --- |
| Seen | Captured from, or used on, the Volcano Hybrid this integration is developed on |
| Documented | In a published description of the firmware, but not confirmed here |
| App | Read from Storz & Bickel's web app, never run on hardware here |
| Community | Worked out by other projects on one or two devices, never run on hardware here |

## Sources

- **magikh0e**: [VOLCANO_BLE_SPEC.md](https://github.com/magikh0e/home-assistant-volcano-hybrid/blob/main/VOLCANO_BLE_SPEC.md), decoded from the firmware.
- **SavageNL Crafty**, **SavageNL Venty**: `CRAFTY_BLE_SPEC.md` and `VENTY_BLE_SPEC.md` in [SavageNL/home-assistant-volcano-hybrid](https://github.com/SavageNL/home-assistant-volcano-hybrid), read from the vendor's web app. The Crafty's battery values are not in the app: they come from community clients and were checked against one Crafty+ on V03.25.
- **lorek123**: [lorek123/snb-ble](https://github.com/lorek123/snb-ble), measured on a Crafty+ with firmware V04.26.

## Volcano Hybrid

In `volcano.py`. The base is `xxxxxxxx-5354-4f52-5a26-4249434b454c`. Numbers are
little-endian.

**Status register 1 is read-only.** Writing `1010000c` can stop the pump, and
leaves a wrong value in the register until the Volcano is unplugged. Never work
out a temperature from it either: with the pump running its high byte looks like
one, which once showed as a steady 40 °C.

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `CHAR_CURRENT_TEMP` | `10110001` | Block temperature, tenths of a °C, signed. −18.0 while the probe has no reading | magikh0e | Seen |
| `CHAR_TARGET_TEMP` | `10110003` | Target, tenths of a °C | magikh0e | Seen |
| `CHAR_BRIGHTNESS` | `10110005` | Screen brightness, percent | magikh0e | Seen |
| `CHAR_STATUS_REGISTER` | `1010000c` | Status register 1; pushed. **Never written** | magikh0e | Seen |
| `CHAR_HEAT_ON` | `1011000f` | Heater on | magikh0e | Seen |
| `CHAR_HEAT_OFF` | `10110010` | Heater off | magikh0e | Seen |
| `CHAR_FAN_ON` | `10110013` | Air pump on | magikh0e | Seen |
| `CHAR_FAN_OFF` | `10110014` | Air pump off | magikh0e | Seen |
| `CHAR_AUTO_OFF_REMAINING` | `1011000c` | Auto-off, seconds. Read only if the setting is missing | magikh0e | Documented |
| `CHAR_AUTO_OFF_SETTING` | `1011000d` | Auto-off delay, seconds | magikh0e | Seen |
| `CHAR_SERIAL_NUMBER` | `10100008` | Serial number, text | magikh0e | Seen |
| `CHAR_BLE_FIRMWARE` | `10100004` | Bluetooth module firmware, text | magikh0e | Seen |
| `CHAR_FIRMWARE` | `10100003` | Firmware, text | magikh0e | Seen |
| `CHAR_MAINS_VOLTAGE` | `10100006` | The mains it was built for, text such as `230VAC`. Never written | magikh0e | Documented |
| `CHAR_MODEL` | `10100007` | Model class, text such as `HYBRID`. Never written | magikh0e | Documented |
| `CHAR_HOURS_OF_OPERATION` | `10110015` | Hours of operation | magikh0e | Seen |
| `CHAR_MINUTES_OF_OPERATION` | `10110016` | Minutes on top of the hours | magikh0e | Seen |
| `CHAR_REGISTER2` | `1010000d` | Status register 2: faults and display settings | magikh0e | Documented |
| `CHAR_REGISTER3` | `1010000e` | Status register 3: hardware settings | magikh0e | Documented |
| `CHAR_REGISTER4` | `1010000f` | Status register 4, shown raw | magikh0e | Documented |
| `CHAR_REGISTER5` | `10100010` | Status register 5, shown raw. Not on every device | magikh0e | Documented |
| `CHAR_HISTORY1` | `10100015` | Error history: two decimal digits per slot, `00` for empty | magikh0e | Documented |
| `CHAR_HISTORY2` | `10100016` | The same, continued | magikh0e | Documented |

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `MASK_HEATER` | `0x0020` | Register 1: heater on | magikh0e | Seen |
| `MASK_FAN` | `0x2000` | Register 1: air pump on | magikh0e | Seen |
| `MASK_HEATER_FAULT` | `0x0008` | Register 1: fault 60, stops the heater | magikh0e | Documented |
| `MASK_HEATER_PUMP_FAULT` | `0x0010` | Register 1: fault 61, stops the heater and the pump | magikh0e | Documented |
| `MASK_PUMP_INTERLOCK` | `0x4000` | Register 1: pump interlock | magikh0e | Documented |
| `MASK_R1_ERR` | `0x4018` | Register 1: the three above | magikh0e | Documented |
| `MASK_TARGET_REACHED` | `0x0400` | Register 1: heating towards the target, from a little over halfway. Counts as reached only once the temperature is there too. Cleared only by raising the target 3 °C or more | magikh0e | Seen |
| `MASK_SERVICE_MODE` | `0x0040` | Register 2: burn-in, heats to 230 °C for ten minutes | magikh0e | Documented |
| `MASK_FAHRENHEIT` | `0x0200` | Register 2: display in °F | magikh0e | Documented |
| `MASK_DISPLAY_COOLING_OFF` | `0x1000` | Register 2: display off while cooling, so clear keeps it on | magikh0e | Documented |
| `MASK_R2_ERR` | `0x003B` | Register 2: every regulation fault below | magikh0e | Documented |
| `R2_ERROR_FLAGS` | `0x0001` | Register 2: regulation sample out of range | magikh0e | Documented |
| `R2_ERROR_FLAGS` | `0x0002` | Register 2: regulation value outside its window | magikh0e | Documented |
| `R2_ERROR_FLAGS` | `0x0008` | Register 2: heartbeat timeout | magikh0e | Documented |
| `R2_ERROR_FLAGS` | `0x0010` | Register 2: heater feedback low | magikh0e | Documented |
| `R2_ERROR_FLAGS` | `0x0020` | Register 2: heater feedback high | magikh0e | Documented |
| `MASK_VIBRATION_OFF` | `0x0400` | Register 3: vibration off, so clear means on | magikh0e | Documented |
| `REGISTER_SET_FLAG` | `0x00010000` | Registers 2 and 3: with it a write sets the mask, without it the write clears the mask | magikh0e | Documented |

Register 2 also has a bit `0x2000` that nothing here uses. On V01.03 it was seen
to flip about once a second while the block cooled down, and each flip is pushed.

## Crafty and Crafty+

In `crafty.py`. The base is `xxxxxxxx-4c45-4b43-4942-265a524f5453`. Values are
16-bit little-endian. Commands need firmware V02.51 or newer. A diagnostics
download also reads `13`, `43` and `b3` to `183` raw.

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `CRAFTY_SERVICE` | `00000001` | Service it advertises | SavageNL Crafty | App |
| `CHAR_CURRENT_TEMP` | `00000011` | Current temperature, tenths of a °C | SavageNL Crafty | App |
| `CHAR_TARGET_TEMP` | `00000021` | Target, tenths of a °C, or of a °F when set to show that | SavageNL Crafty | App |
| `CHAR_BOOST` | `00000031` | Boost on top of the target, tenths of a °C | SavageNL Crafty | App |
| `CHAR_BATTERY` | `00000041` | Battery, percent | SavageNL Crafty | App |
| `CHAR_LED_BRIGHTNESS` | `00000051` | LED brightness, percent | SavageNL Crafty | App |
| `CHAR_AUTO_OFF_COUNTDOWN` | `00000071` | Seconds until it switches off | SavageNL Crafty | App |
| `CHAR_HEAT_ON` | `00000081` | Heater on | SavageNL Crafty | App |
| `CHAR_HEAT_OFF` | `00000091` | Heater off | SavageNL Crafty | App |
| `CHAR_FIRMWARE` | `00000032` | Firmware, text | SavageNL Crafty | App |
| `CHAR_SERIAL_NUMBER` | `00000052` | Serial number, text | SavageNL Crafty | App |
| `CHAR_HOURS` | `00000023` | Hours of operation | SavageNL Crafty | App |
| `CHAR_MINUTES` | `000001e3` | Minutes on top of the hours | SavageNL Crafty | App |
| `CHAR_STATUS1` | `00000093` | Status register 1 | SavageNL Crafty | App |
| `CHAR_STATUS2` | `000001c3` | Status register 2, settings | SavageNL Crafty | App |
| `CHAR_SYSTEM_STATUS` | `00000083` | System status. **Never written** | SavageNL Crafty | App |
| `CHAR_BATTERY_STATUS1` | `00000063` | Battery status 1 | SavageNL Crafty | App |
| `CHAR_BATTERY_STATUS2` | `00000073` | Battery status 2 | SavageNL Crafty | App |
| `CHAR_CHARGER_STATUS` | `000000a3` | Charger: 0 unplugged, 2 charging. Read only without the status words above | J-Cat/crafty-control, sasquatch-jr/VapeLog | Community |
| `CHAR_BATTERY_VOLTAGE` | `000000b3` | Battery voltage, mV | SavageNL Crafty | Community |
| `CHAR_BATTERY_CURRENT` | `000000e3` | Battery current, mA, positive either way | SavageNL Crafty | Community |
| `CHAR_FULL_CAPACITY` | `00000143` | Capacity when full, mAh | SavageNL Crafty | Community |
| `CHAR_DISCHARGE_CYCLES` | `00000163` | Discharge cycles | SavageNL Crafty | Community |
| `CHAR_CHARGE_CYCLES` | `00000173` | Charge cycles | SavageNL Crafty | Community |
| `CHAR_DESIGN_CAPACITY` | `00000183` | Capacity when new, mAh. **Never written** | SavageNL Crafty | Community |

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `MASK_HEATER` | `0x0010` | Status 1: heater on | SavageNL Crafty | App |
| `MASK_BOOST` | `0x0020` | Status 1: boost | SavageNL Crafty | App |
| `MASK_SUPERBOOST` | `0x0040` | Status 1: superboost | SavageNL Crafty | App |
| `MASK_READY` | `0x0100` | Status 1: at temperature, with about 2 °C of hysteresis | lorek123 | Community |
| `MASK_ERROR` | `0x2008` | Status 1: error | SavageNL Crafty | App |
| `MASK_NEEDS_FACTORY_RESET` | `0x8000` | Status 1: needs a factory reset | SavageNL Crafty | App |
| `MASK_VIBRATION_OFF` | `0x0001` | Status 2: vibration off | SavageNL Crafty | App |
| `MASK_CHARGE_LED_OFF` | `0x0002` | Status 2: charge LED off | SavageNL Crafty | App |
| `MASK_TARGET_REACHED` | `0x0004` | Status 2: the app's own ready bit. Cleared again after 2.4 s on V04.26, so used only until `MASK_READY` has been seen | SavageNL Crafty, lorek123 | Community |
| `MASK_FIND` | `0x0008` | Status 2: buzz for 30 s (Crafty+) | SavageNL Crafty | App |
| `MASK_PERMANENT_BLUETOOTH` | `0x1000` | Status 2: Bluetooth stays on while it sleeps | SavageNL Crafty | Community |
| `MASK_PLUGGED_IN` | `0x0001` | System status: plugged in | lorek123 | Community |
| `MASK_SYSTEM_ERROR` | `0x0280` | System status: error | SavageNL Crafty | App |
| `MASK_BATTERY_FULL` | `0x0050` | Battery status 1: both bits set when full | lorek123 | Community |
| `MASK_BATTERY_ERROR` | `0x0600` | Battery status 1: error | SavageNL Crafty | App |
| `MASK_BATTERY_PLUGGED_IN` | `0x2000` | Battery status 2: plugged in | lorek123 | Community |

## Venty and Veazy

In `qvap.py`. The base is `xxxxxxxx-5354-4f52-5a26-4249434b454c`. There is one
characteristic: a request starts with a command, and the reply is a notification
that starts with the same one. The position of each value in a frame is named
next to the commands in `qvap.py`. The current temperature reads `0x8000`, for
"not reported", in every frame seen from a Venty on V01.11.

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `QVAP_SERVICE` | `00000000` | Service it advertises | SavageNL Venty | App |
| `CHAR_CONTROL` | `00000001` | Every request and reply | SavageNL Venty | App |

| Constant | Value | Meaning | Source | Confidence |
| --- | --- | --- | --- | --- |
| `CMD_STATUS` | `0x01` | Command: status, read and write | SavageNL Venty | App |
| `CMD_FIRMWARE` | `0x02` | Command: firmware | SavageNL Venty | App |
| `CMD_USAGE` | `0x04` | Command: minutes heating and charging | SavageNL Venty | App |
| `CMD_SERIAL` | `0x05` | Command: serial number and color | SavageNL Venty | App |
| `CMD_DISPLAY` | `0x06` | Command: brightness, vibration, boost timeout | SavageNL Venty | App |
| `CMD_FIND` | `0x0D` | Command: signal where it is. A Venty from V01.12 | SavageNL Venty | App |
| `FIRMWARE_FLAG_APPLICATION` | `0x01` | Firmware byte 1: running normally, not in the bootloader | SavageNL Venty | App |
| `WRITE_TARGET` | `0x02` | Status write mask: target | SavageNL Venty | App |
| `WRITE_BOOST` | `0x04` | Status write mask: boost | SavageNL Venty | App |
| `WRITE_SUPERBOOST` | `0x08` | Status write mask: superboost | SavageNL Venty | App |
| `WRITE_HEATER` | `0x20` | Status write mask: heater | SavageNL Venty | App |
| `WRITE_SETTINGS` | `0x80` | Status write mask: settings | SavageNL Venty | App |
| `SETTING_FAHRENHEIT` | `0x01` | Status byte 14: display in °F | SavageNL Venty | App |
| `SETTING_TARGET_REACHED` | `0x02` | Status byte 14: at temperature | SavageNL Venty | App |
| `SETTING_CHARGE_OPTIMIZATION` | `0x08` | Status byte 14: slower charging | SavageNL Venty | App |
| `SETTING_TARGET_CHANGED` | `0x10` | Status byte 14: target changed on the device | SavageNL Venty | App |
| `SETTING_CHARGE_LIMIT` | `0x20` | Status byte 14: charge limit | SavageNL Venty | App |
| `SETTING_BOOST_VISUALIZATION` | `0x40` | Status byte 14: show boost. Inverted on the Veazy | SavageNL Venty | App |
| `SETTING2_PERMANENT_BLUETOOTH` | `0x01` | Status byte 16: Bluetooth stays on while it sleeps. A Venty from V01.12 | SavageNL Venty | App |
| `DISPLAY_BRIGHTNESS` | `0x01` | Display write mask: brightness | SavageNL Venty | App |
| `DISPLAY_VIBRATION` | `0x08` | Display write mask: vibration | SavageNL Venty | App |
| `DISPLAY_BOOST_TIMEOUT` | `0x10` | Display write mask: boost timeout | SavageNL Venty | App |
