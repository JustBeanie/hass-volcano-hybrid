# Upgrade or move

## Upgrading from 3.x

> **Deprecated, removed in the 2027 readiness release.** That release will not
> import a 3.x install. If you are still on 3.x, update to a 4.x release first
> (any of them), let it move the device across, and then keep updating.

Up to 3.x this integration's domain was `volcano_hybrid`. Another integration
uses that domain too, so 4.0 renamed it to `storzandbickel_ble`. Nothing needs
redoing by hand:

1. Update in HACS as usual and restart Home Assistant.
2. HACS installs the new `custom_components/storzandbickel_ble` folder but may
   leave the old `custom_components/volcano_hybrid` one in place, and the old
   copy keeps working until it is gone. If it is still there, a repair under
   **Settings → System → Repairs** asks you to delete it. Delete it and restart.
3. The next time Home Assistant hears the vaporizer, the integration moves the
   device and every entity across. **Entity IDs stay exactly as they were**,
   along with areas, labels, aliases, voice exposure and disabled entities, so
   automations, scripts and dashboards keep working. The old entry is removed.

Do not use **Add** on the vaporizer if it shows up as a new discovery while the
old folder is still installed: from 4.0.1 it is not offered there at all.

Entries made by the *other* `volcano_hybrid` integration are never touched by
this step; see below.

## Moving from another integration

> **Deprecated, removed in the 2027 readiness release.** Move now to keep your
> entity IDs. After that release, remove the device from the other integration
> first and then add it to this one; it comes up with this integration's own
> entity IDs.

If a device is set up in **SavageNL's Volcano Hybrid** integration or
**Chuffnugget's Volcano Integration**, this integration offers to take it over.
Nothing happens unasked:

1. Install this integration and restart Home Assistant.
2. Under **Settings → System → Repairs**, open **Move *name* from *integration***
   and select **Submit**.

The other integration lets go of the Bluetooth connection, and the device moves
here with its area and name. Every entity that means the same thing here, in the
same unit, keeps its entity ID — the climate entity, temperature, target
temperature, vibration and the other settings switches, the fault and status
sensors and so on — so automations, scripts and dashboards that use them keep
working. The other integration's remaining entities for that device are removed
and this integration adds its own. Its entry is removed too, after which it can be
uninstalled from HACS if nothing else uses it.
