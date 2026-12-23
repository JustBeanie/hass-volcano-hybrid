---
title: Storz & Bickel BLE for Home Assistant
hide:
  - navigation
  - toc
hero:
  title: Run your Volcano from Home Assistant
  text: >-
    Heat, air, target temperature and presets over local Bluetooth. No cloud,
    no account, and no phone app holding the connection.
  image: images/volcano.png
  alt: An orange volcano with a house drawn inside it
  actions:
    - label: Install it
      url: install/
    - label: See the blueprints
      url: examples/
---

# Storz & Bickel BLE for Home Assistant

## Start here

| Page | What it covers |
| --- | --- |
| [Install](install.md) | Add it through HACS, then connect your vaporizer |
| [Dashboard card](card.md) | Temperature, heat-up bar, buttons and your presets on one card |
| [Blueprints and examples](examples.md) | Scripts and automations based on what I use with my own Volcano |
| [Entities and triggers](entities.md) | Everything you can use in an automation |
| [Safety](safety.md) | What it does when something goes wrong, and what it can't do |
| [Troubleshooting](troubleshooting.md) | It isn't found, or it won't stay connected |

## Which devices work

The **Volcano Hybrid** is supported and is what this is built and tested on.
The **Crafty**, **Crafty+**, **Venty** and **Veazy** are experimental and have
not been tested on real hardware yet. If you own one, a
[device report](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new?template=device_report.yml)
helps a lot. See [Supported devices](devices.md) for the details.

## The dashboard card

![The dashboard card while heating and when ready](images/dashboard-card.png){ width="640" }

The card comes with the integration. Choose **Edit dashboard → Add card → Storz
& Bickel** and pick your device.

Not affiliated with or endorsed by Storz & Bickel.
