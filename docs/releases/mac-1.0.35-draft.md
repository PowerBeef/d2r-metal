# D2R Metal 2.2.0 for Mac

**This release needs the 1.0.35.0 Switch game update with Reign of the Warlock.** Still on 1.0.34.0? Choose **Play** to keep using your installed v2.1.0 game. You can update later. Updating the launcher itself leaves your installed game in place.

This update is for Apple silicon Macs running macOS 27 or later. Download **D2R-Metal-Launcher-2.2.0.dmg** for a new installation.

## Before you switch

Save and quit. Copy `~/Library/Application Support/D2R Mobile/` to a safe location before opening a character in the new version. Keep the copy until you are confident everything carried over. Your characters, stash and settings use the same location as before.

## Changes on Mac

- The launcher tells you which game files you need and lets you return to the installed game. An interrupted installation can reuse a completed import.
- Startup handles a long graphics compilation queue more gracefully. The Mac renderer also starts compiling the ray tracing library earlier and fixes a synchronization problem during scene changes.
- Recommended now chooses a rendering resolution using your GPU, available memory and display size. On high-resolution external screens, it can reduce the output resolution to leave time for lighting and frame generation. Reapply Recommended in Options → Video to try the new settings.
- Full ray tracing adds stronger contact shadows and reflections. Compare wet stone, walls and torchlit interiors. The difference in open daylight is more subtle. Changes to depth sampling and screen edges help keep the lighting stable while you move.
- Charsi’s Trade/Repair panel now has **Repair** and **Repair All** buttons when you use a mouse and keyboard. Both use the game’s original prices. We verified that repaired items and the remaining gold survived a restart.

Thanks to @BurningSea for reproducing the problem, sharing the [PC repair patch](https://github.com/PowerBeef/d2r-metal/issues/2#issuecomment-7619926845) and testing both buttons in-game. Thanks to @ddeconinck for [reporting the missing buttons](https://github.com/PowerBeef/d2r-metal/issues/2).

## What we measured

On a 16 GB M6 Mac mini, Recommended rendered the world at 2176 × 1224 with Full ray tracing and used MetalFX temporal upscaling to produce a 2560 × 1440 picture. Across 30 minutes of measured combat scenes, we counted 54,719 rendered frames and 54,719 generated frames, about 60 displayed frames per second. There were 20 late intervals and no discarded frames. Other chip and display combinations are estimates.

On the same Mac at 2560 × 1440, the longest cold frame in three development runs fell from 458–493 ms to 152–179 ms after moving ray tracing setup work off the main path. A first-use hitch remains. These were sequential tests. In a separate matched town and field comparison, the 95th percentile stayed at 33.334 ms per rendered frame. A short windowed trace measured 59.87 displayed frames per second, half of them generated. These measurements describe the tested Mac and routes.

We could not reproduce the reported whole-texture flashes in the short visual checks. [Graphics error #1](https://github.com/PowerBeef/d2r-metal/issues/1) remains open.

## Recovery

If the files are rejected, choose **Back to installed game** and check the game update number. If interrupted, reopen the launcher and continue the update. **Manage → Repair** rebuilds the installed version. **Manage → Previous Version** restores the earlier app when available. It leaves your saves as they are. Keep newer saves separate and use the pre-update backup with the older game. Never overwrite your only copy.

## Update

1. Quit the game and open the launcher in Applications. Let it update and restart.
2. Select **Update…** and choose your own 1.0.35.0 files. If they have already been imported, choose **Update** to continue. The launcher checks the files before switching versions.
3. Open your character and check your stash, gold and settings. Keep the old game files while you need the recovery option.

## Install

Use an Apple silicon Mac running macOS 27 or later. Move D2R Metal Launcher from the disk image to Applications and open it. Follow the prompts to select your own game files.

## Files

Use your own base game and 1.0.35.0 update packages with your console's keys, or the extracted update folder containing `ExeFS` and `RomFS`. Allow about 30 GB free for packages or about 3 GB for an extracted folder on the same APFS volume. Allow extra space for a copy from another volume. Game files and keys are not supplied.
