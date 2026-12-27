# Blueprints and examples

The blueprints and examples here are based on what I use with my own Volcano
Hybrid.

## Blueprints

Ready-made scripts and an automation. Select **Import**, choose your device,
and they are ready to run; nothing has to be edited.

| Blueprint | Kind | What it does | |
| --- | --- | --- | --- |
| **Fill a bag** | Script | Heats to a temperature, waits until the Volcano says it is there, runs the air long enough for one bag, then turns the heat off. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Ffill_bag.yaml) |
| **Bag session** | Script | Several bags in a row at one temperature, with a pause to swap between them. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Fbag_session.yaml) |
| **Temperature steps** | Script | A bag at each of a rising series of temperatures, for example 175, 185, 195 and 205. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fscript%2Fstorzandbickel_ble%2Ftemperature_steps.yaml) |
| **When it is ready** | Automation | Runs the actions you choose when the device reports it has reached its target: a notification, a light, an announcement. Works with every supported device. | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJustBeanie%2Fhass-volcano-hybrid%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fstorzandbickel_ble%2Fwhen_ready.yaml) |

The three scripts are for the Volcano Hybrid, the only device with an air
pump. Temperatures are entered in whichever unit Home Assistant is set to.
They need version 4.4.4 or newer of the integration.

Each script gives up safely. If the temperature is not reached within the
limit you set, the connection is lost, or someone turns the heater off at the
device, it switches the air and the heat off and stops with an error, so a
bag is never filled from a cold Volcano and the heater is not left on.

## Use cases

**Step through session temperatures.** Vaporizing the same load repeatedly works
better at a rising temperature. Watch the fan switch, and each time a bag finishes,
bump the target to the next value in a list:

```yaml
triggers:
  - trigger: state
    entity_id: switch.volcano_hybrid_fan
    from: "on"
    to: "off"
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.volcano_hybrid
    data:
      temperature: >-
        {{ [180, 190, 200, 210, 220]
           | select('>', state_attr('climate.volcano_hybrid', 'temperature') | float)
           | list | first
           | default(220) }}
```

**Tell me when it is ready.** The vaporizer takes a couple of minutes to reach
temperature and it is easy to wander off. Pulse the screen as a visual cue, and
notify as well so it reaches you in another room:

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.volcano_hybrid_temperature
    above: 179
actions:
  - repeat:
      count: 3
      sequence:
        - action: light.turn_on
          target:
            entity_id: light.volcano_hybrid_screen
          data:
            brightness_pct: 100
        - delay:
            seconds: 1
        - action: light.turn_on
          target:
            entity_id: light.volcano_hybrid_screen
          data:
            brightness_pct: 10
        - delay:
            seconds: 1
  - action: notify.persistent_notification
    data:
      message: Volcano is up to temperature.
```

**Fill a bag without standing over it.** Run the fan for a measured time, then shut
everything down:

```yaml
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.volcano_hybrid_fan
  - delay:
      seconds: 36
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_fan
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_heater
```

A `delay` does not survive a Home Assistant restart. If Home Assistant restarts
mid-bag the fan keeps running until you stop it, so pair this with the auto-off
number entity if that matters to you.

**Never leave it heating.** The device has its own auto-off, but it is capped at
180 minutes and does not know whether you are home:

```yaml
triggers:
  - trigger: state
    entity_id: person.you
    to: not_home
conditions:
  - condition: state
    entity_id: switch.volcano_hybrid_heater
    state: "on"
actions:
  - action: switch.turn_off
    target:
      entity_id: switch.volcano_hybrid_heater
```

More, including the full session script this was originally built around, are in
[`examples/`](https://github.com/JustBeanie/hass-volcano-hybrid/tree/master/examples).
