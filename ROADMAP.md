# Roadmap

This page describes the next releases and the ongoing work. GitHub has the
current issue lists and progress for each [milestone](https://github.com/JustBeanie/hass-volcano-hybrid/milestones).

## [4.4.4](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/13)

Release now. Faster Volcano temperatures, a **Ready** that waits for the
target, Charging and battery details for the Crafty, and a long list of fixes.
The minimum supported version stays 2026.11.0. [Changelog](CHANGELOG.md)

## [4.5.0](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/14)

Rework the Bluetooth link so a command never waits behind a poll, and measure
the difference on a real Volcano.

- Model the link as one explicit state. [#73](https://github.com/JustBeanie/hass-volcano-hybrid/issues/73)
- Split the connection lock from reads and writes. [#55](https://github.com/JustBeanie/hass-volcano-hybrid/issues/55)
- Confirm the Crafty and Crafty+ on real hardware. [#24](https://github.com/JustBeanie/hass-volcano-hybrid/issues/24)

## Ongoing milestones

### [Portables out of experimental](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/1)

Verify discovery, controls, and sleep and wake on real Crafty, Crafty+, Venty,
and Veazy devices. Each model can graduate when its own hardware checklist
passes, with the tested firmware recorded in the README.

**Own one?** You can move this milestone along without writing any code. File a
[Device report](https://github.com/JustBeanie/hass-volcano-hybrid/issues/new?template=device_report.yml)
with the device's **diagnostics download** attached, even if everything works.

### [Home Assistant 2027 readiness](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/2)

Get prerelease failure alerts and deprecation log checks working by July 1,
2027, then verify the targeted betas as they appear. The milestone also tracks
the planned major-release removals of deprecated sensors and migration paths.

### [Volcano polish](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/3)

Fix reconnect and polling races, improve fault history, and measure changes to
Bluetooth reads and notifications on real hardware.

### [Crafty polish](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/4)

Improve polling, fault reporting, and diagnostics for Crafty and Crafty+.
Confirm the proposed Charging sensor on real hardware.

### [Documentation](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/5)

Improve user and maintainer guides, including setup, entities, and safety.
Document how Bluetooth updates and dashboard commands flow through the
integration, and cite the sources behind the protocol constants.

### [HACS default submission](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/6)

Validate a published release, document the migration paths that release offers,
and submit the integration for inclusion in the HACS default catalog.

### [Session controls](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/7)

Add per-device progress and Stop to Volcano sessions, with clear reporting when
shutoff cannot be confirmed. An optional dashboard temperature trend follows
the session progress work.

### [Engineering](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/8)

Improve link lifecycle handling, share Bluetooth test fixtures, and strengthen
coverage with race regressions, hardware captures, and decoder tests.

## Not on the roadmap

The README's [Known limitations](README.md#known-limitations) are constraints of the
devices themselves, not planned work. The Mighty and Mighty+ are not supported
because no Bluetooth protocol for them is known.
