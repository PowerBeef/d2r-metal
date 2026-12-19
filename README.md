<p align="center">
  <img src="docs/images/r3-hero.jpg" width="100%" alt="D2R Metal, native on Apple silicon: Diablo II: Resurrected and Reign of the Warlock">
</p>

<h3 align="center">Diablo II: Resurrected on your Mac, iPhone and iPad. Native, ray traced, and yours to play offline.</h3>

<p align="center">
  <a href="https://github.com/PowerBeef/d2r-metal/releases/latest"><img src="docs/images/r3-btn-mac.png" height="66" alt="Download for Mac"></a>
  <a href="#getting-started"><img src="docs/images/r3-btn-ios.png" height="66" alt="Build for iPhone and iPad"></a>
</p>

<p align="center">
  <a href="https://github.com/PowerBeef/d2r-metal/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/PowerBeef/d2r-metal?style=flat-square&labelColor=0e0b09&color=3a2c1c&label=release"></a>
  <img alt="macOS 27 and later" src="https://img.shields.io/badge/macOS-27%2B-3a2c1c?style=flat-square&labelColor=0e0b09">
  <img alt="iOS and iPadOS 27 and later" src="https://img.shields.io/badge/iOS%20%2F%20iPadOS-27%2B-3a2c1c?style=flat-square&labelColor=0e0b09">
  <img alt="Metal 4 and MetalFX" src="https://img.shields.io/badge/Metal%204-MetalFX-3a2c1c?style=flat-square&labelColor=0e0b09">
  <img alt="Plays offline" src="https://img.shields.io/badge/plays-offline-3a2c1c?style=flat-square&labelColor=0e0b09">
  <a href="#getting-started"><img alt="Needs your own Switch copy of the game" src="https://img.shields.io/badge/needs-your%20own%20Switch%20copy-7a2a1a?style=flat-square&labelColor=0e0b09"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/r3-clip-chaos.jpg" type="image/jpeg">
    <source media="(max-width: 700px)" srcset="docs/images/r3-clip-chaos-s.avif" type="image/avif">
    <source srcset="docs/images/r3-clip-chaos.avif" type="image/avif">
    <img src="docs/images/r3-clip-chaos.jpg" width="100%" alt="Act IV, the Chaos Sanctuary. The hero crosses a stone pentagram between four pools of fire.">
  </picture>
</p>

Sanctuary belongs on Apple silicon. D2R Metal brings **Diablo II: Resurrected with Reign of the Warlock** to your Mac, iPhone and iPad as a real native game: Blizzard's own code running on your chip, drawn by Metal 4, with ray-traced light on Macs that can carry it. No emulator, no streaming, no remake, no account, no internet. Just the Rogue Encampment waiting for you.

> ### 🎮 You need your own copy of the game, the Nintendo Switch version.
> D2R Metal is not the game. It's the port: it builds itself from the files of **your own Switch copy of Diablo II: Resurrected with Reign of the Warlock**, dumped from your own console, and it ships none of the game. The Battle.net PC version can't be used. [How to get your files ready →](docs/GAME_FILES.md)

<p align="center">
  <img src="docs/images/r3-plaques.jpg" width="100%" alt="Ray traced: shadows, shade and materials, picked for your chip. Native: the game's own code on your chip, Metal 4 only. 60 fps: 30 drawn, 60 shown, MetalFX in every frame. One app: installs, updates and starts the game.">
</p>

<h2 align="center" id="ray-traced-sanctuary"><img src="docs/images/r3-plate-rays.jpg" width="100%" alt="Ray-Traced Sanctuary"></h2>

The Chaos Sanctuary opens the tour. Watch the hero’s shadow turn as she passes the Cathedral torch, then follow the light across the wet stones beneath Lut Gholein. In the Durance of Hate, the red portal glows against the dark. On the Glacial Trail, two flames reflect in the ice.

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/r3-clip-cath.jpg" type="image/jpeg">
    <source media="(max-width: 700px)" srcset="docs/images/r3-clip-cath-s.avif" type="image/avif">
    <source srcset="docs/images/r3-clip-cath.avif" type="image/avif">
    <img src="docs/images/r3-clip-cath.jpg" width="49%" alt="Act I, the Cathedral. A moving shadow crosses the flagstones between a torch and a stone column.">
  </picture>
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/r3-clip-sewer.jpg" type="image/jpeg">
    <source media="(max-width: 700px)" srcset="docs/images/r3-clip-sewer-s.avif" type="image/avif">
    <source srcset="docs/images/r3-clip-sewer.avif" type="image/avif">
    <img src="docs/images/r3-clip-sewer.jpg" width="49%" alt="Act II, the sewers beneath Lut Gholein. Twin flames glint in the wet floor beside a broken arch.">
  </picture>
</p>
<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/r3-clip-durance.jpg" type="image/jpeg">
    <source media="(max-width: 700px)" srcset="docs/images/r3-clip-durance-s.avif" type="image/avif">
    <source srcset="docs/images/r3-clip-durance.avif" type="image/avif">
    <img src="docs/images/r3-clip-durance.jpg" width="49%" alt="Act III, the Durance of Hate. The hero runs along the edge of a blood-red pool beside a glowing portal.">
  </picture>
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/r3-clip-glacial.jpg" type="image/jpeg">
    <source media="(max-width: 700px)" srcset="docs/images/r3-clip-glacial-s.avif" type="image/avif">
    <source srcset="docs/images/r3-clip-glacial.avif" type="image/avif">
    <img src="docs/images/r3-clip-glacial.jpg" width="49%" alt="Act V, the Glacial Trail. The hero crosses blue ice between two burning braziers.">
  </picture>
</p>

**The five clips and five landscapes** come from D2R Metal 2.2.0 on a 16 GB M6 Mac mini. **Recommended** selected Full ray tracing, High environment detail and Ultra shadows. MetalFX temporal upscaling took the world from 2176 × 1224 to 2560 × 1440. Frame generation doubled 30 rendered frames per second to 60 displayed. The gallery crops out the HUD.

To see what ray tracing adds, stand beside a torch and switch **Options → Video → Ray Tracing** between **Off** and **Full**. Watch where the shadow falls as you walk past. **Light** adds directional shadows, contact shading and material reflections. **Standard** adds character shadows. **Full** also traces shadows from nearby lights. The game’s own lighting also contributes to the glints on polished floors. [See what Recommended picks on your device](#supported-devices).

<h2 align="center" id="across-sanctuary"><img src="docs/images/r3-plate-sanctuary.jpg" width="100%" alt="Across Sanctuary"></h2>

<p align="center">
  <img src="docs/images/r3-act-tristram.jpg" width="49%" alt="Act I, Tristram. Fire spills through a ruined roof and lights the cobbled lane below.">
  <img src="docs/images/r3-act-arcane.jpg" width="49%" alt="Act II, the Arcane Sanctuary. Two curved staircases float above a field of stars.">
</p>
<p align="center">
  <img src="docs/images/r3-act-docks.jpg" width="49%" alt="Act III, Kurast Docks. Blue waypoint flames light the stone quay above a thatched roof.">
  <img src="docs/images/r3-act-fortress.jpg" width="49%" alt="Act IV, the Pandemonium Fortress. A blue waypoint and warm torchlight reflect on the marble steps.">
</p>
<p align="center">
  <img src="docs/images/r3-act-arreat.jpg" width="100%" alt="Act V, Arreat Summit. Long shadows stretch across the snow between a cliff edge and the carved gateway.">
</p>

<h2 align="center" id="built-for-apple-silicon"><img src="docs/images/r3-plate-apple.jpg" width="100%" alt="Built for Apple Silicon"></h2>

This isn't a Windows game squeezed through a translation layer. It's Diablo II, rebuilt from the inside for the hardware you own.

- **Blizzard's code, your chip.** The game runs directly on Apple silicon, with nothing in between to slow it or break it.
- **Metal 4, and only Metal 4.** The graphics were rebuilt from scratch for Apple's newest graphics API, with no older code path dragging behind.
- **MetalFX Temporal** rebuilds the world at the chosen picture size on supported devices. The interface stays at that size while the game adjusts the resolution of the world.
- **Hardware ray tracing** adds contact shading, shadows and reflections. Recommended checks the GPU, memory and display before switching it on.
- **It sets itself up.** The first time it opens, it reads your chip, your screen, your memory and even whether your Mac has a fan, and picks the picture to match. Change screens and it works it out again.

<h2 align="center" id="smooth-by-design"><img src="docs/images/r3-plate-smooth.jpg" width="100%" alt="Smooth by Design"></h2>

On a 60 Hz display, the target is **30 rendered frames and 60 displayed frames per second**. MetalFX Frame Generation fills the intervals between rendered frames on supported hardware. The extra rendering time helps pay for shadows and reflections. Watch the spacing between frames in this example. Even spacing makes movement look smoother.

<p align="center">
  <img src="docs/images/r3-chart-smooth.jpg" width="100%" alt="Two line charts of the milliseconds between images on screen, both nearly flat at 16.7. Mac mini with an M6, rays at Full, walking the Cathedral: 3,305 images in 55 seconds, 2 of them late, at 33.3 ms. iPhone 17 Pro, the world at 50%, walking the Far Oasis: 19,518 images in 325 seconds, 3 of them late, at 29.2 ms.">
</p>

<sub>One session each, skipping the first 5 seconds while the area loads in. These are the two devices we've measured ourselves. Honest footnote: with 100 monsters on screen the iPhone 17 Pro dips to about 54 fps, and generated frames add a touch of input delay, about 23 ms on an M6. Nothing a Baal run will notice.</sub>

<h2 align="center" id="the-launcher"><img src="docs/images/r3-plate-launcher.jpg" width="100%" alt="The Launcher"></h2>

No terminal, no scripts, no wiki page of steps. On the Mac you download one app, **D2R Metal Launcher**, show it your game files, press **Install**, and a coffee later you press **Play**.

<p align="center">
  <img src="docs/images/r3-launcher-home.jpg" width="100%" alt="D2R Metal Launcher, ready to play, with the release notes, the installed version and a Play button">
</p>
<p align="center">
  <img src="docs/images/r3-launcher-welcome.jpg" width="49%" alt="The launcher's first screen, asking for your game files">
  <img src="docs/images/r3-launcher-working.jpg" width="49%" alt="The launcher building the game, with its progress">
</p>

- **Builds the game on your Mac,** from your own files, in about 10 to 15 minutes the first time. Nothing is uploaded anywhere.
- **Keeps you current.** New version out? It tells you, updates itself and the game in a few minutes, and never touches your characters.
- **Has your back.** It can roll back to the previous version, repair a damaged install, and it's signed and notarized by Apple so macOS just opens it.

<h2 align="center" id="play-your-way"><img src="docs/images/r3-plate-controls.jpg" width="100%" alt="Play Your Way"></h2>

| Mouse and keyboard | Controller | Touch |
|---|---|---|
| The real PC interface, the gauntlet pointer and the keys you already know | The console interface, with the right button hints for Xbox, PlayStation or Switch | Controls built for the game, on iPhone and iPad |

Pick up a controller mid-game and the console interface appears; touch the mouse and the PC one is back. No menu to visit.

<p align="center">
  <img src="docs/images/r3-pc-world.jpg" width="49%" alt="The Rogue Encampment on Mac with the mouse and keyboard layout, a blue waypoint and the life and mana orbs">
  <img src="docs/images/r3-pc-panels.jpg" width="49%" alt="The PC layout on Mac with stash tabs on the left and equipment and inventory on the right">
</p>

<details>
<summary><b>The keys</b></summary>

They're D2R's own PC defaults, so your hands already know them:

- Click to walk, attack, talk and pick up; hold to keep going. Right click casts your right skill, or uses the item under the pointer.
- Shift + click attacks without moving. Hold Shift over an item to compare it with what you wear.
- 1 to 4 drink from the belt, F1 to F8 pick skills, the wheel steps through them.
- I, C, T and Q for inventory, character, skills and quests. Tab for the map, Alt to show the loot on the ground, W to swap weapons, Esc to close things or open the menu.

Rebinding isn't in yet. Everything else about the Mac version is in [docs/MAC.md](docs/MAC.md).

</details>

<h2 align="center" id="made-for-iphone-and-ipad"><img src="docs/images/r3-plate-iphone.jpg" width="100%" alt="iPhone and iPad"></h2>

<p align="center">
  <img src="docs/images/r3-iphone.jpg" width="100%" alt="The Rogue Encampment on an iPhone 17 Pro, with its touch controls">
</p>

Play with touch controls or a paired controller. Recommended balances lighting and detail against the work of drawing a full screen. The game can ease GPU load as your device warms up. You can sync characters through iCloud. For now, [build the app from source with Xcode](#on-iphone-and-ipad-or-to-develop-build-from-source).

<h2 align="center" id="supported-devices"><img src="docs/images/r3-plate-devices.jpg" width="100%" alt="Supported Devices"></h2>

Use Apple silicon with macOS 27 or later, or an A14 or later with iOS or iPadOS 27 or later. A14–A16 devices also need the one-time [Legacy Device Pack](docs/LEGACY_DEVICES.md). Devices with 4 GB of memory have little room to spare.

**Black screen on first launch with v2.2.0?** Quit the game, open D2R Metal Launcher in Applications and choose **Update** to install [v2.2.1](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.2.1). The controls guide is available under **Help → Keys, Mouse and Controller**.

**D2R Metal 2.2.x for Mac requires game update 1.0.35.0.** [v2.1.0](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.1.0) uses the [previous game update](docs/MAC.md#matching-the-game-update). Keep your current installation and game files until you choose to upgrade.

#### Mac

Recommended uses the display where the game opens. On a Mac mini, changing the display or its scaling can change the choice. Our M6 Mac mini drives a 4K panel at 2560 × 1440 backing pixels. It draws the world at 2176 × 1224 with Full ray tracing, High environment detail and Ultra shadows. MetalFX reconstructs the 2560 × 1440 picture. At 3840 × 2160 backing pixels the same chip keeps that picture and scales it to the display. This leaves more time for lighting in crowded scenes. At 3440 × 1440 it uses the full output width with a 75% world scale.

See the [Mac display and GPU tables](docs/MAC.md#what-recommended-picks) for other setups. Automatic ray tracing requires hardware support, at least 16 GB of memory, frame generation and enough estimated time per frame. The M6 at 2560 × 1440 is the Mac measured in the current [crowd and lighting tests](dm/verify/bench/README.md#crowds-lighting-and-sustained-play).

<h4 id="iphone-and-ipad">iPhone and iPad</h4>

**Mobile testing is ongoing.** On iPhone 17 Pro at 40% brightness with Light rays, the phone reported serious thermal pressure after about 21½ minutes in a crowd stress test. The test stopped there. This update distributes the Mac app only.

**Picture Size** sets the resolution of the whole picture. **3D Resolution** sets the resolution of the world inside it. On the tested iPhone 17 Pro, Recommended starts with a 1966 × 904 picture and a 1317 × 606 world. This leaves room for High environment detail, High shadows and Light ray tracing. The device can reduce the render load or suspend rays as it warms up. These adjustments last only for the current session.

<details>
<summary><b>How Recommended varies across iPhones and iPads</b></summary>

Each cell lists Picture Size and 3D Resolution. Full uses the screen, High uses 75% of its rows, Medium uses 62.5% and Low keeps the interface legible at a minimum of 720 rows when the screen allows it. **HD** means High environment detail and High shadows. Light, Standard and Full after HD are ray tracing levels. A missing level means rays are off. An arrow repeats the cell to its left.

The memory columns are examples from the recommendation tests with the required GPU features enabled. Actual memory and GPU support vary by device. The base column covers lower memory with frame generation available. Without frame generation the app uses a tighter frame budget. Only the iPhone 17 Pro has been measured here. All other devices are estimates.

| Device | Base | 8 GB | 12 GB | 16 GB |
| --- | --- | --- | --- | --- |
| iPhone 18 Pro | Full 50% | Full 50% HD | Full 67% HD Light | ← |
| iPhone 18 Pro Max / 17 Pro | Full 50% | High 50% HD | High 67% HD Light | ← |
| iPhone 17 Pro Max | Full 50% | High 50% HD | Medium 67% HD Light | ← |
| iPhone 17 | Full 50% | High 50% HD | ← | ← |
| iPhone Air | High 50% | Medium 50% HD | ← | ← |
| iPhone 17e / 16 Pro / 16 Pro Max / 16 / 16 Plus / 16e / 15 Pro | High 50% | ← | ← | ← |
| iPhone 15 Pro Max / 15 / 15 Plus / 14 Pro / 14 Pro Max / 14 / 13 Pro | Medium 50% | ← | ← | ← |
| iPhone 14 Plus / 13 Pro Max / 13 / 13 mini / 12 Pro Max / 12 Pro / 12 / 12 mini | Low 50% | ← | ← | ← |
| iPhone SE (3rd gen) | Full 50% | ← | ← | ← |
| iPad Pro 13 (M5) | Full 50% | High 50% HD | High 67% HD Standard | High 67% HD Full |
| iPad Pro 11 (M5) | Full 50% | Full 50% HD | Full 67% HD Standard | Full 67% HD Full |
| iPad Pro 13 (M4) / Air 13 (M4) | High 50% | High 50% HD | Medium 67% HD Standard | ← |
| iPad Pro 11 (M4) / Air 11 (M4) / Air 11 (M3) | Full 50% | High 50% HD | High 67% HD Standard | ← |
| iPad Pro 12.9 (M2) / Air 13 (M2) | High 50% | Medium 50% HD | ← | ← |
| iPad Pro 11 (M2) | Full 50% | High 50% HD | ← | ← |
| iPad Pro 12.9 (M1) / mini (A17 Pro) / iPad (A16) | Medium 50% | ← | ← | ← |
| iPad Pro 11 (M1) / Air (M1) | High 50% | ← | ← | ← |
| iPad Air 13 (M3) | High 50% | Medium 50% HD | Medium 67% HD Standard | ← |
| iPad Air 11 (M2) | High 50% | High 50% HD | ← | ← |
| iPad mini (A15) / iPad (A14) / Air (A14) | Low 50% | ← | ← | ← |

</details>

<h2 align="center" id="getting-started"><img src="docs/images/r3-plate-start.jpg" width="100%" alt="Get Started"></h2>

**[Check which game update matches your version](docs/MAC.md#matching-the-game-update) before installing.** Use your own Nintendo Switch copy of Diablo II: Resurrected with Reign of the Warlock. Use **1.0.35.0** for v2.2.x and for builds from this source. Back up your saves before upgrading. [Use your own game files](docs/GAME_FILES.md). This project distributes neither the game nor its updates.

**On a Mac:**

1. **Download** `D2R-Metal-Launcher-<version>.dmg` from the [latest release](https://github.com/PowerBeef/d2r-metal/releases/latest) and drag **D2R Metal Launcher** to Applications.
2. **Choose your game files.** Select the base game and matching update packages with your console’s `prod.keys`, or choose an extracted folder.
3. **Press Install,** go make a coffee, then press **Play**. Keep about 30 GB free while it builds. More in [docs/LAUNCHER.md](docs/LAUNCHER.md).

<details id="on-iphone-and-ipad-or-to-develop-build-from-source">
<summary><b>On iPhone and iPad, or to develop: build from source</b></summary>

The iPhone and iPad app, a Mac App with iCloud sync, and development all build from this repository on a Mac with Xcode 27:

1. **Put your game files in the workspace** (default `~/dm-work`, or set `DM_ROOT`):

   ```
   ~/dm-work/data/switch/3.4.95035/Update/ExeFS/    main, sdk, subsdk0
   ~/dm-work/data/switch/3.4.95035/Update/RomFS/    data/…
   ```

   `./setup.sh <packages…> <prod.keys>` extracts them from your game packages for you.

2. **Prepare the workspace.** This checks your tools, rewrites the game program and translates the game's shaders to Metal; the first run takes a while. `./setup.sh check` reports what is missing and what to run next.

   ```bash
   ./setup.sh
   source ~/dm-work/build/cache/dm/venv/bin/activate
   ```

3. **Build the app.**

   - **iPhone / iPad**: copy `dm/ios/local.env.example` to `dm/ios/local.env` and set your signing details (`DM_TEAM_ID`, `DM_BUNDLE_ID`; with a free Apple ID also `DM_FREE_ACCOUNT=1` and `DM_IOS_UDID`), then `cd dm/ios && ./run.sh build && ./run.sh install`. On first launch the app asks for the game resource folder ([docs/GAME_FILES.md](docs/GAME_FILES.md)).
   - **Mac**: `dm/tools/mac_app.sh` produces `~/dm-work/out/macapp/D2R Metal.app`. No developer account needed; with a paid one it can carry iCloud sync. See [docs/MAC.md](docs/MAC.md#build-from-source).

Run `./setup.sh` again after updating to a new commit. It also rewrites three files that depend on your local tools (`dm/gfx/tools/dmsh_chain.lock`, `dm/gfx/nvn/dmsh_chain.h`, `dm/gfx/nvn/c1_full.tsv`); that is expected, don't commit them. The full dependency list is in [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).

</details>

<details id="picture-settings">
<summary><b>Picture settings</b></summary>

Open **Options → Video**. MetalFX Temporal and Frame Generation run automatically where supported.

- On **Mac**, choose Display Mode and a fixed output width or Native. The height follows the aspect ratio.
- On **iPhone and iPad**, choose Picture Size. Restart to apply a new size.
- On **both**, adjust 3D Resolution, Color, filtering, environment shadows, shadow quality, environment detail, ray tracing and how to handle frame drops. Only supported ray tracing choices can be selected. Follow the restart hints on screen.
- **Recommended** uses the device and display. **Performance** reduces load and turns off rays on mobile. **Quality** asks for more detail and preserves your ray tracing choice. Customized graphics survive recommendation updates.

<p align="center">
  <img src="docs/images/r3-video-top.jpg" width="49%" alt="Mac Video settings on the M6 Mac mini with Recommended selected, native output and 85% 3D resolution">
  <img src="docs/images/r3-video-bottom.jpg" width="49%" alt="The same preset with 16× filtering, environment shadows on, Ultra shadows, High environment detail and Full ray tracing">
</p>

</details>

<details id="saves-you-can-trust">
<summary><b>Saves you can trust</b></summary>

Nothing hurts like a lost character, so saving got real attention.

- The Mac app saves whenever you quit, however you quit: from the Dock, at logout, even with a text box still open. Minimizing saves too.
- The iPhone app saves the moment it goes to the background, so swiping it away loses nothing.
- If a save can't be written (a full disk, say), the game tells you, and the next save still goes through. One failure can never quietly block the rest.
- A damaged shared stash can't jam iCloud sync.
- **iCloud sync** works between iPhones and iPads, and with a Mac app you build and sign yourself with a paid developer account. The Mac app from the launcher keeps its saves on the Mac; moving a character over by hand takes a minute ([docs/MAC.md](docs/MAC.md#saves-logs-and-icloud)).

</details>

<details id="the-game-as-it-shipped">
<summary><b>The game as it shipped</b></summary>

**D2R Metal changes the platform, not the game.** Drop rates, the economy, skills and their caps, the stash, the automap and the difficulties are exactly what Blizzard shipped. No mods, no balance changes, no added systems. The only touch to the game's logic is the piece of a community fix that lets it run offline.

A few quality-of-life switches live on the **Extras** tab of Options, each one off if you want it off: light beams on valuable drops, item notes, potion pickup and belt refill, and a buzz on valuable drops on iPhone. New games start beside the town waypoint, and the pause menu has a **Quick Restart** for your farming runs.

</details>

<details id="questions-and-answers">
<summary><b>Questions and answers</b></summary>

**Is this an emulator?** No. The game's own code, from the Switch release, runs directly on your Apple chip. The handful of instructions a normal app can't run are rewritten once, ahead of time, and the graphics are rebuilt on Metal 4. Nothing is emulated and nothing is streamed.

**Why the Switch version?** Because it's the Arm build of the game, which is what Apple silicon speaks. You need your own copy and its update, dumped from your own console with its keys ([docs/GAME_FILES.md](docs/GAME_FILES.md)).

**I own it on Battle.net. Can I use that?** Not with D2R Metal, which is built on the Switch release. On a Mac, CrossOver runs the PC version.

**Can I play online?** No. D2R Metal is single player, offline, forever yours.

**Will I get ray tracing?** Check Options → Video. Recommended can enable it on capable Macs, iPhones and iPads. Try comparing the same stone wall, wet floor or torchlit crowd with rays on and off. The difference is more subtle in open sunlight.

**How do updates work?** The launcher watches this project's releases, updates the game and itself, and can roll back. The game's main menu also lets you know when something new is out.

**Coming from D2R Mobile?** Your saves load straight in. Items kept in its extra stash space (the wider columns, extra pages, Pouch or vault) don't carry over.

</details>

<details id="for-developers">
<summary><b>For developers</b></summary>

<details>
<summary>How it works</summary>

1. An offline step rewrites a few instructions in the game's aarch64 program so it can run as an ordinary process (no code is generated at run time, which iOS forbids).
2. A native host loads it, provides the Switch system services it calls, and runs it on the device's CPU.
3. The game's NVN graphics calls are replayed on Metal 4, with its shaders translated offline to Metal.

A tour of the code is in [dm/README.md](dm/README.md).

</details>

<details>
<summary>Built to be measured</summary>

Every change is checked before it lands, and the numbers below come from runs that can be repeated. One command runs the checks in tiers, from a few seconds of source checks to long soak runs: `dm/verify/fork_gate.sh` ([dm/verify/FORK_GATE.md](dm/verify/FORK_GATE.md)). Picture-neutral changes are checked against tick-identical replays, FLIP pixel comparisons of this Mac's Recommended, the iPhone's and the original pictures, and structural checks of the interface pages; costs are measured with alternating A/B runs.

The tools in the repository:

- a **control port** to drive a running game, and a **scenario runner** that plays scripted sessions on the command-line host, the Mac App, the iOS app on a Mac, or an iPhone ([control_port.md](dm/verify/control_port.md), [scenarios](dm/verify/scenarios/README.md));
- **checks that read the game's own state**: the panels on screen, the focused widget, the controller actions as the game names them, and the save system, where a save that never commits is a failure; every scripted session also checks that its saved game would load;
- **baselines recorded from this project's own build**: three routes replay tick for tick, the replayed saves match the recorded ones byte for byte, and key screens are compared;
- **save fault tests** (a full disk at different moments, a quit in the middle of a save), a **playtest bot** that checks invariants after every action, and long **soak** runs;
- **A/B benchmarks** with statistics, regression checks against a kept build, sampled profiles per game thread and function, per-pass GPU timing, and **frame capture and replay**;
- **sanitizer builds** (ASan, UBSan, TSan), seeded **random exploration** with shrinking, **replay**, and LLDB commands that read the game's panels, focus and saves ([debugging.md](dm/verify/debugging.md)).

Measured on Apple hardware:

- **Mac with an M6, frame generation and ray tracing** (Mac App in front, full screen, 2560 × 1440, 2026-11-06): the game draws 30 frames and shows 60. Presenting without the display link, as Apple's frame interpolation guide does, took late images from 15 to 0 over four 24 s runs in town with rays off, and from 58 to 3 (discarded images 48 to 0) in a 52 s walk through the Cathedral with rays on. Input to picture is about 96 ms against 73.5 at real 60 (two runs of 26 trials, rays off). Rays at Full take about 11 ms more GPU time per drawn frame in the Cathedral, measured at full clock.
- **iPhone 17 Pro, the same with presents on their own queue** (3D at 50%, alternating runs, 30 s counted, 2026-11-06): late images in town from 1.7–1.9% to 0.06–0.11%, real frames discarded from about 30 to none, and a crowd of 100 monsters from 24 fps to about 54. A 5.5-minute walk at thermal state 2 had 5 late images of 19,200. The image follows its frame's start by 56 ms against 50 with the display link.
- **iPhone 17 Pro, what each picture size costs** (3D at 50%, own GPU time under a fixed added load): 2622 × 1206 23.5 ms, 1952 × 900 13.7, 1640 × 754 10.2, 1568 × 720 9.3, 1280 × 590 7.1, which fit 1.4 + 7.0 ms per megapixel. Below 720 rows the HUD loses its orb and belt art.
- **Slower iPhones, simulated on the iPhone 17 Pro** (each device's picture size, plus added GPU work to reach its estimated time; [debugging.md](dm/verify/debugging.md)): 60 fps in town with at most 2 late images in 30 s on every tier. A crowd of 100: 55 fps at the iPhone 16 Pro's settings, 44 at the iPhone 12's. The CPU isn't slowed.
- **Mac, the costs behind the settings** (M6, 12 GPU cores, alternating runs, before frame generation): the 3D at 75% takes about the same GPU time as a 1920 × 1080 picture with MetalFX; letting rendering passes overlap saves 0.54 ms (−8.5%); skipping repeated state binds cuts bind records by 57% and the replay thread's instructions by 13%; Ultra shadows take about 0.59 ms more shadow-pass time than Standard. This GPU lowers its clock when it has room, so these are relative sizes on this machine, not costs for slower Macs.
- Not measured yet: any Mac slower than the M6; any iPhone or iPad other than the iPhone 17 Pro; long-session battery life and mobile shadow costs.

</details>

<details>
<summary>History</summary>

- D2R Metal began in October 2026 as a fork of D2R Mobile. Its first changes went back upstream (four were adopted in D2R Mobile v2.0); since 2026-10-28 it is developed on its own, for Apple platforms only.
- **1.0** (2026-10-31) is the first release, with D2R Metal Launcher for the Mac. Releases are listed on the [releases page](https://github.com/PowerBeef/d2r-metal/releases).
- **1.1** (2026-11-02) plays with a mouse and keyboard as D2R does on PC: the game's own PC interface, gauntlet pointer and PC keys; a controller brings the console interface back.
- **1.2** (2026-11-03) picks the picture settings for your Mac from its chip and screen.
- **2.0** (2026-11-06) brings ray tracing, MetalFX Temporal and frame generation, and a steadier picture.
- `main` is the trunk. Changes are checked by the project's own gate ([dm/verify/FORK_GATE.md](dm/verify/FORK_GATE.md)); see [CONTRIBUTING.md](CONTRIBUTING.md).

</details>

</details>

---

## Legal

**You must own the game, including the Reign of the Warlock expansion.** This is an independent, non-commercial project. It is not affiliated with, endorsed by, or sponsored by Blizzard Entertainment, Nintendo or Apple. Diablo and Blizzard Entertainment are trademarks of Blizzard Entertainment, Inc.; Nintendo Switch is a trademark of Nintendo; Apple, Mac, iPhone, iPad, Metal and MetalFX are trademarks of Apple Inc. Use it only with a copy of the game that you own. The banner, section plates, buttons and icon on this page are original artwork made for this project; they use no art from the game. The screenshots and clips show the game running in D2R Metal; they live with this page in `docs/images` and are not part of any release.

<details id="acknowledgements">
<summary><b>Acknowledgements</b></summary>

D2R Metal exists because of **[D2R Mobile](https://github.com/jhaizhou-ops/d2r-mobile)** by [@jhaizhou-ops](https://github.com/jhaizhou-ops) and its contributors, who built the port: the original program running unchanged, touch controls, controller support and five languages. Their acknowledgements, including the community authors of the Android and HarmonyOS ports, are in upstream's README.

The project stands on the open-source work below. Thank you to its authors and maintainers.

- **Ryujinx** (Ryubing Canary 1.3.351, MIT): `dm/third_party/ryujinx` bundles its shader translator unchanged (the Ryujinx.Graphics.Shader, Spv.Generator and Ryujinx.Common projects), which translates the Switch game's shaders to SPIR-V.
- **deko3d** (fincs, devkitPro, zlib): the texture layout size algorithm in `dm/gfx/nvn/nvn_tex.c` is ported from it; the file carries deko3d's notice.
- **nvn.h** (h1k421, MIT): the graphics API declarations in `dm/gfx/nvn/include/nvn.h`.
- **nxnative** (seedds, MIT): GPU timestamps, the 120 Hz display-link timing, the Metal compile cache, the shader bounds guard, NVN frame capture and replay, the function-map and fuzzing tools are adapted from it; each adapted file says so in its header.
- The full texts of these two licenses are in [dm/third_party/notices](dm/third_party/notices), and every release pack that carries the adapted code carries them too.
- **libdeflate** (Eric Biggers, MIT): decompressing game data.
- **bcdec** (iOrange, MIT or Unlicense): decoding BC textures on devices that do not support the BC formats.
- **FLIP** (NVIDIA, BSD 3-Clause): the image difference metric used in image-quality checks.
- **Offline fix patch** (LFS Mod Offline Fix): the two rewrites in `dm/tools/patch_nso.py` that let the game run offline come from this community patch, whose original author is not reliably recorded. Its two other byte patches change game logic and are left out.
- Tools used to build and verify: SPIRV-Cross, XcodeGen, .NET, Capstone and Unicorn, Pillow, numpy, lz4, astcenc, hactool, libimobiledevice and LLVM. Versions and links are in [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).

</details>

## License

MIT, see [LICENSE](LICENSE) (Copyright (c) 2026 jhaizhou; Copyright (c) 2026 the d2r-metal contributors). Third-party code keeps its own license in its own directory; see [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).
