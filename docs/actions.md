# Actions

For scripts. Each stops the script with an error rather than carrying on past a
step that did not happen. `heat_to` targets the climate entity; the others take
an optional **device**, needed only when more than one vaporizer is set up.

| Action | What it does |
| --- | --- |
| `storzandbickel_ble.set_temperature` | Sets the target. With `wait_until_reached: true` it returns only once the device reports the target reached on a reading taken after the change, and fails if the heater goes off, someone else changes the target, the connection is lost or `timeout` (default 600 s) runs out. The heater must already be on. |
| `storzandbickel_ble.heat_to` | Sets `temperature` (in Home Assistant's unit; optional), turns the heater on (unless `turn_on: false`) and returns once the device reports it is ready. `tolerance` finishes that many degrees early, except on a Venty or Veazy, which don't report a temperature. `timeout` is 600 s by default. |
| `storzandbickel_ble.connect` | Turns auto-connect on and, unless `wait: false`, waits up to `timeout` (default 60 s) for the link. |
| `storzandbickel_ble.disconnect` | Switches heat and air off, confirms on the device that they are off, then turns auto-connect off and releases the link for the phone app. If the device still reports either on, the link is kept and the action fails. |

```yaml
- action: storzandbickel_ble.heat_to
  target:
    entity_id: climate.volcano_hybrid
  data:
    temperature: 185
- action: switch.turn_on
  target:
    entity_id: switch.volcano_hybrid_fan
```

During a heat-up the heater can read off for a second or two, and the link can
drop for a few seconds. Both waits ride that out: they give up only after the
heater has been off for 15 seconds or the link gone for 30. Switching the heater
off in Home Assistant, turning auto-connect off or changing the target ends them
at once.

To decide for yourself what happens next, ask for a response. A target that is
not reached is then an answer instead of an error. `reason` is `reached`,
`timeout`, `heater_off`, `target_changed` or `disconnected`.

```yaml
- action: storzandbickel_ble.heat_to
  target:
    entity_id: climate.volcano_hybrid
  data:
    temperature: 185
    timeout: 900
  response_variable: heat_up
- if: "{{ not heat_up['climate.volcano_hybrid'].reached }}"
  then:
    - action: climate.turn_off
      target:
        entity_id: climate.volcano_hybrid
    - stop: "{{ heat_up['climate.volcano_hybrid'].reason }}"
      error: true
```

Home Assistant skips an entity that is unavailable, so without a response
`heat_to` does nothing, and raises no error, while the vaporizer is out of
range. With a response it fails.
