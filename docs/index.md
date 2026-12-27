---
template: home.html
title: Storz & Bickel BLE for Home Assistant
hide:
  - navigation
  - toc
hero:
  title: Storz &amp; Bickel
  accent: Bluetooth LE
  text: Control your Volcano Hybrid from Home Assistant. Set the temperature, switch on the fan, and get notified when it’s ready. Everything runs locally.
  size: [1944, 809]
  layers: # docs/assets/onyx.css cuts out the ridges
    - images/ridges.webp
    - images/ridges.webp
    - images/ridges.webp
    - images/onyx.webp
  actions:
    - label: Install with HACS ↗
      url: install/
    - label: Try the card ↓
      url: "#demo"
    - label: Release notes ↗
      url: https://github.com/JustBeanie/hass-volcano-hybrid/releases
---

<section class="guide-row" id="demo" markdown>
<div markdown>

<span class="eyebrow">Interactive preview</span>

## Try the dashboard card

Pick a preset, nudge the target up or down, or toggle the fan. Watch the heat bar turn green when the simulated device reaches its target.

This demo runs in your browser. It never connects to a device.

[Set up the dashboard card →](card.md)

</div>
<div class="preview">
  <div id="card-mount"><img src="images/dashboard-card.png" alt="Dashboard card showing heating and ready states"></div>
  <div class="demo-tools" hidden>
    <span id="demo-status" role="status">Simulated device</span>
    <button type="button" id="demo-reset">Reset demo</button>
  </div>
</div>
</section>

<section class="guide-block" markdown>

<span class="eyebrow">Getting started</span>

## Connect your Volcano

<div class="guide-links" markdown>
<div markdown>

### [01 · Install](install.md)

Add the integration through HACS and restart Home Assistant. A manual install is also available.

</div>
<div markdown>

### [02 · Pair](install.md#setup)

Close the phone app, switch on the device, then confirm discovery in **Devices & services**.

</div>
<div markdown>

### [03 · Automate](examples.md)

Import a blueprint to trigger a notification when your Volcano is ready, or build your own automation.

</div>
</div>

Keep the device in sight while it heats and leave auto-off enabled. [Read the safety guide →](safety.md)

</section>

<section class="guide-row devices" markdown>
<div markdown>

<span class="eyebrow">Compatibility</span>

## Which devices work?

The **Volcano Hybrid** is the model we’ve tested. Support for the four portable models is experimental. If you try one, [send a device report](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new?template=device_report.yml).

[Check firmware and device limits →](devices.md)

</div>
<div class="device-list">
  <div>Volcano Hybrid <span>Tested</span></div>
  <div>Crafty &amp; Crafty+ <span>Experimental</span></div>
  <div>Venty <span>Experimental</span></div>
  <div>Veazy <span>Experimental</span></div>
</div>
</section>

<section class="guide-block" markdown>

<span class="eyebrow">Field guide</span>

## Explore the documentation

<div class="reference-links" markdown>

- [Entities and triggers](entities.md)
- [Actions](actions.md)
- [How data is updated](updates.md)
- [Blueprints and examples](examples.md)
- [Upgrade or move](upgrade.md)
- [Troubleshooting](troubleshooting.md)
- [Release notes](https://github.com/JustBeanie/hass-volcano-hybrid/releases)

</div>

Not affiliated with or endorsed by Storz & Bickel.

</section>
