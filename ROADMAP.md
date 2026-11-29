# Roadmap

This page describes the next releases and the ongoing work. GitHub has the
current issue lists and progress for each [milestone](https://github.com/JustBeanie/hass-volcano-hybrid/milestones).

## [4.4.2](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/11)

Release as soon as compatibility with Home Assistant 2026.12 is verified. The
2026.12 beta rejects labels that have yet to be created in the label registry.
The legacy migration tests currently fail when setting up their label fixture.
Reconfigure already received its 2026.12 fix in 4.1.0. [Failing beta run](https://github.com/JustBeanie/hass-volcano-hybrid/actions/runs/46208600878/job/141176937436) · [Changelog](CHANGELOG.md)

- Run the dedicated Home Assistant 2026.12 job on `master`. [#106](https://github.com/JustBeanie/hass-volcano-hybrid/issues/106)
- Fix the migration test fixture and verify that migration preserves a registered label. [#102](https://github.com/JustBeanie/hass-volcano-hybrid/issues/102)
- Verify the supported minimum and 2026.12, record the changes, and publish the patch. [#105](https://github.com/JustBeanie/hass-volcano-hybrid/issues/105)

## [4.4.3](https://github.com/JustBeanie/hass-volcano-hybrid/milestone/12)

Target mid-December 2026. Pick up small, independent improvements as time
allows. Unfinished items can roll forward.

- Add the Bluetooth troubleshooting guide. [#67](https://github.com/JustBeanie/hass-volcano-hybrid/issues/67)
- Check that the minimum Home Assistant version stays in sync across HACS, the test pin, and the blueprints. [#98](https://github.com/JustBeanie/hass-volcano-hybrid/issues/98)
- Move annotation-only imports into type-checking blocks. [#103](https://github.com/JustBeanie/hass-volcano-hybrid/issues/103)
- Consolidate duplicate Volcano temperature decoder tests. [#104](https://github.com/JustBeanie/hass-volcano-hybrid/issues/104)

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
