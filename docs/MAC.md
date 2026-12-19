# Playing on a Mac (macOS App)

On an Apple silicon Mac D2R Metal is a native macOS App, `D2R Metal.app`, with keyboard, mouse, trackpad and gamepad all working. It runs the same game and the same features as on iPhone and iPad (the Extras page, the Video tab and so on). With the mouse and keyboard it shows the game's own PC interface and plays as D2R does on PC; with a controller, the console interface. Most players install it with **D2R Metal Launcher**; it can also be built from source.

**How it has been tried**: the App is played on an M6 Mac with the keyboard, the mouse and an Xbox Wireless Controller, windowed and in full screen, and quit from the menu and the Dock. Where this page says "verified" without more, the check was an unattended run: keys and mouse events injected by a test script, quitting, full screen and resizing through test switches. What nobody has tried by hand yet is listed under [Known shortcomings](#known-shortcomings); if you try one of those, please open an Issue and tell us how it went.

## Requirements

Apple silicon and **macOS 27 or later** (Intel Macs are not supported; see "[Supported devices](../README.md#supported-devices)" in the README for every device). D2R Metal draws only through Metal 4 and uses what macOS 27 adds, without fallbacks for older systems; on an earlier system the App does not open (the system says it cannot be used with this version of macOS).

## Matching the game update

Check the D2R Metal version you plan to run before choosing the update for your Switch copy of Diablo II: Resurrected with Reign of the Warlock.

| D2R Metal version | Required game update |
| --- | --- |
| [v2.1.0](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.1.0) | **1.0.34.0** |
| [v2.2.0](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.2.0) and [v2.2.1](https://github.com/PowerBeef/d2r-metal/releases/tag/v2.2.1) | **1.0.35.0** |

You can keep playing v2.1.0 until you have the matching files for the new build. Keep the older files separate, and back up your characters and shared stash before opening them in a newer game. If you return to the older game, use the backup made before upgrading. Compatibility of newer saves with the older game is unverified.

## Install with the launcher

Download **D2R Metal Launcher** from the [latest release](https://github.com/PowerBeef/d2r-metal/releases/latest), choose your game packages and `prod.keys` (or an extracted folder) and press **Install**. It builds the App on your Mac from your own files and keeps it up to date from this project's releases, with no Xcode, Homebrew or developer account; open the game from the launcher from then on. An app it installs compiles the game's shaders with macOS's own compiler: once at install (a few minutes), and once more after each macOS update, with a progress window. Everything about it is in [LAUNCHER.md](LAUNCHER.md).

The rest of this page applies to both kinds of App, except where it says otherwise.

## Build from source

Build it yourself to work on the project, or to sign it with a paid developer account for iCloud save sync. The prerequisites are the same as for iOS: game files in place and `./setup.sh` finished (see "Getting started" in the README). Then:

```bash
source ~/dm-work/build/cache/dm/venv/bin/activate
dm/tools/mac_app.sh                  # macOS 27 or later
```

The build takes ten-odd seconds and produces `~/dm-work/out/macapp/D2R Metal.app` (about 3 MB). To put the output elsewhere, add an output directory after the command.

The App contains only our own program. The rewritten game program, the shader libraries and the UI overlay are all made from your game files; they stay in your working directory (`~/dm-work`) and the App only records where they are — so **the App runs only on the Mac that built it**. Please do not copy it to anyone, and do not delete or move the working directory. Signing is local ad-hoc signing: no developer account and no device registration.

Version and build number can be set: `DM_MAC_VERSION` (default 1.0) and `DM_MAC_BUILD` (default: the current month-day-hour-minute).

The App gets the project's own icon (the layered Runestone icon from `dm/brand`). Use your own picture with `DM_MAC_ICON_SOURCE=<image>` (an opaque square that fills the whole picture; macOS 26 and later round the corners themselves, and a picture with transparent margins is shown shrunk inside a gray frame), or build without an icon with `DM_MAC_ICON_SOURCE=none`.

## First launch

Open the game from the launcher (an App it installs already knows where your game files are) or double-click an App you built. An App you built asks on its first launch for the **game resource folder**: pick `~/dm-work/data/switch/3.4.95035/Update` (or the `RomFS` inside it); it must contain a `data` folder. Choosing the folder that directly holds the `.data` files and `build_manifest.psv` also works. A wrong choice is explained and you are asked again; a correct one is remembered.

Choose **Help → Keys, Mouse and Controller** in the menu bar when you want the controls guide. Starting with v2.2.1, the game opens directly so that a hidden guide cannot block the first frame.

Language: the first launch follows the system language: a Chinese system starts in Chinese, every other one in English. To change it (Chinese, English, Spanish, Russian or Korean): Options → Extras, the language switch in the first row → Apply → close and reopen the App.

## Mouse and keyboard, or a controller

The App has two interfaces and switches between them by what you play with, as D2R does on PC:

- **Mouse and keyboard: the PC interface.** The PC HUD (the orbs with their angel and demon, skill buttons, belt and mini panel), the PC main menu and character screens, the game's own gauntlet pointer and D2R's PC keys.
- **A controller: the console interface,** the Switch's own, with its button prompts.

Press a button on a connected controller and the console interface comes up; move the mouse or press a key and the PC one comes back. The switch takes a moment while the game rebuilds its screens; nothing you were doing is lost. The App starts in the PC interface.

### In game with the mouse and keyboard

The keys are D2R's PC defaults:

| Keys | What they do |
|---|---|
| Left click | Walk there; on a monster attack it; on a character, chest, waypoint or item on the ground, use it. Held after a click on a monster, keep attacking that monster; held on the ground, keep walking towards the pointer |
| Right click | Cast the right skill at the pointer (held: again and again, following the pointer); on an item in a panel, use it (drink, read, open) |
| Shift + left click | Attack without moving |
| Shift held | Compare the item under the pointer with what you wear |
| 1 – 4 | Drink from the belt |
| F1 – F8 | Select skills |
| Mouse wheel | Previous / next skill; over a list, scroll it |
| I or B, C or A, T, Q | Inventory, character, skill tree, quests; press again to close |
| Tab | Map |
| Alt | Show items on the ground |
| W | Swap weapons |
| R | Run / walk |
| Space | Close all panels (with an NPC, as Esc) |
| Esc | Close what is open (with an NPC, its speech, then its menu); with nothing open, the game menu (Save and Exit, Quick Restart, Options, Chronicle); in Options, back. After death, continue |

**Panels** (inventory, character, stash, vendors, the cube) are the console ones, drawn so they end above the PC HUD, and worked with the mouse as on PC: a left click picks an item up onto the pointer and the next one puts it down (or swaps it); Shift + left click equips or unequips (a potion goes into the belt); Ctrl + left click moves an item to the other side (stash or cube) or sells it with a vendor open, takes off a worn one, and with nothing else open drops it; a right click uses, reads or opens (the cube) and buys from a vendor. Hover an item for its description and hold Shift to compare. Descriptions use the PC wording ("Right Click to Use", "Hold Shift to Compare"). The PC HUD's mini panel and run / walk button take clicks.

The pointer is the game's own gauntlet in the PC interface. In the console interface it is the macOS arrow, which hides itself after it has rested over the game window for 3 seconds and comes back the moment the mouse moves; to change the delay: `defaults write org.d2rmobile.mac CursorHideSeconds -float 5` (seconds; `0` turns it off), then restart the App.

### In the menus, and with a controller

Outside a game the menus take clicks, and the keyboard works them too: the arrow keys move, Return confirms (it acts as + where the bottom of the page shows a "+" hint, such as Accept after naming), Esc goes back and `=` is + (new character). The other controller buttons are also on keys there: Space or J = A, K = B, U / I = X / Y, Q / E = L / R, Z / C = ZL / ZR, Tab = −.

A controller works as soon as it is connected, alongside the keyboard: the console interface, its buttons as on the Switch and the button prompts of the controller you use (Switch, Xbox or PlayStation).

**Creating a character, start to finish**: on the main menu click "New Character" (or press `=`) → click a class's figure (or choose one with the arrow keys and press Return) → on the mode page press Return → on the naming page press Return to open the text box, type, Return → press Return once more to create. With a controller, A on the naming page brings up the on-screen keyboard instead (see below).

### Typing names and amounts

When the game asks for text — a character name, an amount of gold to drop or move, a Chronicle search — what appears depends on what you are playing with:

- **Keyboard and mouse**: a text box slides down from the top of the game window as a sheet. Type, then Return (or click OK); Esc or Cancel backs out.
- **Gamepad**: an on-screen keyboard appears over the lower part of the picture, drawn in the game's style with its own fonts. D-pad or left stick moves, A types the highlighted key, B deletes (on an empty box it cancels), X switches between lower case, one capital and caps lock, Y types a space, + confirms and − cancels. The hint line at the bottom names the buttons of the controller you are using (Switch letters, Xbox letters by position, or PlayStation symbols). The amount keyboard is a number pad with Half and Max.
- **Switching midway**: press a key or click while the on-screen keyboard is up and it hands over to the sheet with what you typed; press a gamepad button while the sheet is up and the on-screen keyboard comes back, also keeping the text.
- **The game's rules apply in both**: a name is 2 – 15 letters (or Chinese characters) with at most one `-` or `_`, not at either end, and OK stays greyed until it fits; an empty name gets a random one, as with the game's own button. An amount can't go above what you have.
- While either is open the game waits, as on the Switch; quitting the App answers Cancel first, so the save still goes through.

## Window and Options

The menu bar has View → Full Screen (⌃⌘F), Window → Minimize (⌘M), Quit (⌘Q) and, under Help, the key reference. The window can be resized freely and keeps the picture's shape. In game the picture takes the main screen's shape and fills the window or screen: on a 16:10 MacBook both windowed and full screen are filled, with the interface along the bottom; on a 21:9 screen the game fills the whole width and lays its interface out across it. A screen wider than 2.4:1 gets a 2.4:1 picture with bars at the sides, and one narrower than 4:3 a 4:3 picture with bars. The front-end pages such as the main menu and character select are drawn at 16:9 on a narrower screen (bars above and below) and at most about 2.2:1 on a wider one (bars at the sides). The shape is set from the main screen when the App starts; moving the window to another screen keeps it until the next start.

Options has five tabs: **Video**, **Audio**, **Gameplay**, **Settings** and **Extras**. **Picture settings** are on the **Video** tab, in the **Display** and **Graphics** sections; the features this port adds (language, light beams and the rest) are on **Extras**. **Default** resets only the tab you are on. The Options pages have the same roomy rows as on iPhone, with **Apply**, **Default** and **Discard** buttons at the bottom. Click them; with a controller, press the button shown under each one (on an Xbox controller X = Apply, Y = Default, B = Discard; the Switch and PlayStation controllers get their own). Back (B, or Esc) on this page is Discard: unapplied changes are dropped and the page closes, without the "apply or discard?" prompt.
**MetalFX Temporal and Frame Generation** run automatically where supported. On a 60 or 120 Hz display the target is 30 rendered and 60 displayed frames per second. To keep intervals even on fixed-refresh screens the game can pick another divisor, such as 36 to 72 on a 144 Hz display. Generated frames use the world image with the interface drawn over it. Colour correction or HDR can require real frames. The app checks upscaling and interpolation support independently. A device can keep temporal upscaling without interpolation. Spatial upscaling is the fallback when temporal scaling is unavailable.

- **Display Mode** (Windowed / Fullscreen) switches as soon as you press Apply, and the App opens that way next time. Switching with View → Full Screen (⌃⌘F) updates the setting too.
- **Resolution** chooses a fixed width of 1600, 1920 or 2560 pixels, or Native. The height follows the game aspect ratio. Native uses the launch display’s macOS backing dimensions, excluding the notch, up to 3840 pixels wide and a total budget of 3840 × 2160 pixels. A scaled display can draw at a different size than its physical panel. A 5K or 6K monitor may enlarge the final picture. Resolution takes effect at the next launch. A restart hint appears when the current display needs a different size or Recommended profile.
- **Color** (Vivid / Accurate): *Accurate* tags the picture as sRGB, the color space the game was made in, so macOS maps it to your display; on the wide-gamut (P3) screens of recent Macs *Vivid* shows the same values stretched to the display's wider primaries, which is how the App looked before. The picture itself (and every screenshot) is the same either way. It changes as soon as you press Apply.
- **Anisotropic Filtering** (Original / 4x / 8x / 16x) keeps ground textures sharp as they recede from the camera. *Original* uses the filtering the game asks for; the other settings raise it on the game's trilinear textures only (never on shadows or the interface). 16x costs about 0.2 ms of GPU time per frame on an M6 (at a lowered clock, as above: a relative size).
- **Environment Shadows** (Off / On): on the Switch almost all scenery (trees, walls, fences, buildings) casts no shadow; only characters do. *On* lets the scenery cast shadows too, as on PC. On an M6 (12-core GPU) its shadow passes take about 0.70 ms more GPU time per frame in town with Ultra shadows (0.55 ms with Standard), measured at that GPU's own clock, which it lowers when it has room; it is part of the full picture in Recommended. Models take it when they load, so it takes effect the next time the App starts, and the page says so until then.
- **Shadow Quality** (Standard / High / Ultra) sets how fine shadows are, on characters (their self-shadowing) and on the ground. *Standard* is the Switch's own shadow map (2100 pixels a side); *High* (3072) and *Ultra* (4096) are the sizes the game uses on PC. Ultra is part of the full picture in Recommended: on an M6 its shadow passes take about 0.59 ms more GPU time per frame than Standard's, and at Recommended the town route runs at 59–60 fps. It takes effect the next time the App starts, and the page says so until then.
- **Environment Detail** (Standard / High): how much of the game's own world detail is drawn. *Standard* is the Switch's. *High* uses the top values of two settings the game already has: terrain detail (the full ground textures, such as the grass of the Monastery's lawns) and light from torches and effects, which then light the walls and floors around them. It goes with the full Recommended picture. On an M6 at 2560 × 1440 it costs no measurable graphics time. It takes effect at the next start.
- **Ray Tracing** takes effect when you apply the change. Light adds directional shadows, contact shading and material reflections. Standard adds character shadows. Full adds shadows from nearby lights, including fire, and traces an extra occlusion ray on Mac. Compare a stone wall, a wet floor or a group of characters around a torch. Open daylight can look much closer to the original. The Mac Performance and Quality presets preserve your ray tracing choice.
- **Frame Drops** offers Lower 3D Res and Keep 3D Res. Lower lets the game reduce the world resolution during sustained frame drops and bring it back up after recovery. The interface keeps the same resolution. On Mac, Recommended selects Lower when rays are on or the estimated budget is tight. An explicit choice takes priority. Mobile devices can also respond to serious thermal pressure.
- **3D Resolution** changes the world alone. The choices are 100%, 85%, 75%, 67% and 50%. For example, 75% at 2560 pixels wide draws a 1920-pixel world. The temporal scaler reconstructs detail at the chosen output size. At 100%, the renderer can use a slightly smaller input to stay inside the scaler’s supported range. If the output still needs enlargement, the final stretch uses bilinear filtering. Apply changes while playing.
- **Graphic Presets** include Recommended, Performance and Quality. Performance uses a fixed 1600-pixel output with standard shadows and detail. Quality requests Native, Ultra shadows and High environment detail. Changes that no longer match a preset appear as Custom.
- **Default** at the bottom of the panel puts the Display rows and the Graphics rows back to Recommended and Frame Drops to the default that comes with this Mac's Recommended (see Frame Drops); press Apply to keep it.
- The settings live in `sw_video.txt` next to the App's saves (Frame Drops with the Extras options in `sw_custom.txt`). The App works out Recommended again when the launch display or the Mac changes, and moves you to it if you were on Recommended; delete `sw_video.txt` to start over from Recommended.

### What Recommended picks

Recommended starts with the display that opens the game. The app remembers a move to a different monitor and falls back to the main display if that monitor is unavailable. A change of display mode, aspect ratio or refresh rate can change the recommendation even when the Mac stays the same. To try the new recommendation after choosing Custom, select Recommended on the Video tab and apply it.

Automatic ray tracing requires hardware support, at least 16 GB of memory and frame generation. At 60 displayed fps, each real frame has 33.3 ms. Recommended sets aside a third of that time for crowds, effects and uneven frame times. It tries Full rays first, then Standard and Light. Within each tier it favours the widest output that fits. Fanless Macs receive a lower estimated sustained budget. Frame Drops can lower 3D resolution during play while keeping the interface at the chosen output resolution.

On a large display, producing and interpolating every pixel can cost more than the lighting. Recommended can choose a smaller output and scale it to the display. Full and Standard keep the interface at least two thirds as wide as the game's Native setting. Every automatic ray tier starts with a 3D scale that keeps at least half the Native width before temporal reconstruction.

#### External displays and Mac mini

Read each cell as **output width · 3D scale · ray tracing**. The column labels are macOS backing pixels at 60 Hz, including any system scaling. A 4K panel that currently draws at 2560 × 1440 uses the second column of results. The 100% setting can use a slightly smaller input for the temporal pass. The profile assumes at least 16 GB and support for temporal upscaling and interpolation.

| GPU and cores | 1920 × 1080 | 2560 × 1440 | 3440 × 1440 | 3840 × 2160 | 5120 × 2880 | 6016 × 3384 |
| --- | --- | --- | --- | --- | --- | --- |
| M1 (8) | 1920 · 100% · Off | 2560 · 50% · Off | 1920 · 100% · Off | 1920 · 100% · Off | 1920 · 100% · Off | 1920 · 100% · Off |
| M2 (10) | 1920 · 100% · Off | 2560 · 100% · Off | 3440 · 67% · Off | 1920 · 100% · Off | 1920 · 100% · Off | 1920 · 100% · Off |
| M2 Pro (16) | 1920 · 100% · Off | 2560 · 100% · Off | 3440 · 100% · Off | 3840 · 75% · Off | 3840 · 75% · Off | 3840 · 75% · Off |
| M4 (10) | 1920 · 85% · Standard | 1920 · 85% · Standard | 2560 · 75% · Light | 1920 · 100% · Light | 2560 · 100% · Off | 2560 · 100% · Off |
| M4 Pro (16) | 1920 · 100% · Full | 2560 · 85% · Full | 3440 · 75% · Full | 2560 · 85% · Full | 2560 · 85% · Full | 2560 · 85% · Full |
| M4 Pro (20) | 1920 · 100% · Full | 2560 · 100% · Full | 3440 · 85% · Full | 2560 · 100% · Full | 2560 · 100% · Full | 2560 · 100% · Full |
| M5 (10) | 1920 · 100% · Full | 1920 · 100% · Full | 2560 · 85% · Full | 2560 · 85% · Standard | 2560 · 85% · Standard | 2560 · 75% · Standard |
| M6 (12) | 1920 · 100% · Full | 2560 · 85% · Full | 3440 · 75% · Full | 2560 · 85% · Full | 2560 · 85% · Full | 2560 · 85% · Full |

The M6 Mac mini completed a half-hour [crowd test](../dm/verify/bench/README.md#crowds-lighting-and-sustained-play) with a 2560 × 1440 game surface. Short trials on that Mac also used different simulated display sizes with matching Metal drawables. These exercise GPU cost on one physical display. The other chips are estimates. Tests of the selection logic also cover 720p, 8K, 32∶9 and portrait geometry and refresh rates up to 240 Hz.

<details id="which-chips-get-ray-tracing"><summary>Ray tracing estimates for typical displays</summary>

| Chip | GPU cores | Backing pixels | Output pixels | 3D scale | Ray tracing |
| --- | --- | --- | --- | --- | --- |
| M6 | 12 | 2560 × 1440 | 2560 × 1440 | 85% | Full |
| M5 Ultra | 64 | 3840 × 2160 | 3840 × 2160 | 100% | Full |
| M5 Ultra | 80 | 3840 × 2160 | 3840 × 2160 | 100% | Full |
| M5 Max | 32 | 3456 × 2160 | 3456 × 2160 | 100% | Full |
| M5 Max | 40 | 3456 × 2160 | 3456 × 2160 | 100% | Full |
| M5 Pro | 16 | 3024 × 1890 | 3024 × 1890 | 85% | Full |
| M5 Pro | 20 | 3024 × 1890 | 3024 × 1890 | 100% | Full |
| M5 | 8 | 2940 × 1838 | 1920 × 1200 | 85% | Light |
| M5 | 10 | 2940 × 1838 | 2560 × 1600 | 67% | Light |
| M4 Max | 32 | 3456 × 2160 | 3456 × 2160 | 85% | Full |
| M4 Max | 40 | 3456 × 2160 | 3456 × 2160 | 100% | Full |
| M4 Pro | 16 | 3024 × 1890 | 2560 × 1600 | 85% | Full |
| M4 Pro | 20 | 3024 × 1890 | 3024 × 1890 | 75% | Full |
| M4 | 8 | 2940 × 1838 | 2940 × 1838 | 50% | Off |
| M4 | 10 | 2940 × 1838 | 2940 × 1838 | 85% | Off |
| M3 Ultra | 60 | 3840 × 2160 | 3840 × 2160 | 100% | Full |
| M3 Ultra | 80 | 3840 × 2160 | 3840 × 2160 | 100% | Full |
| M3 Max | 30 | 3456 × 2160 | 2560 × 1600 | 100% | Full |
| M3 Max | 40 | 3456 × 2160 | 3456 × 2160 | 85% | Full |
| M3 Pro | 14 | 3024 × 1890 | 2560 × 1600 | 67% | Light |
| M3 Pro | 18 | 3024 × 1890 | 2560 × 1600 | 85% | Standard |
| M3 | 8 | 2940 × 1838 | 1920 × 1200 | 100% | Off |
| M3 | 10 | 2940 × 1838 | 2940 × 1838 | 67% | Off |

The base chips use a typical fanless panel size, Pro and Max use a MacBook Pro panel, and Ultra uses a 4K display. The M6 row is the Mac mini. M1 and M2 families keep ray tracing off. GPU and display overrides in automated tests exercise the recommendation code only. See the [stress test](../dm/verify/bench/README.md#crowds-lighting-and-sustained-play) for the separate gameplay checks.

</details>

## Saves, logs and iCloud

- Saves: `~/Library/Application Support/D2R Mobile/save` (the data folders keep the project's former name, so saves carry over from earlier builds)
- Log: `~/Library/Logs/D2R Mobile/host.log` (the previous run is `host.prev.log`). When reporting a problem use Help → Share Logs… in the menu bar: it packs these two logs and a version-information file into one archive and lets you choose where to save it; nothing is uploaded, no saves are included, and the user name in the logs is replaced with `~`.
- No sound: at launch the log has a line `audio：输出设备「…」…，系统缺省输出「…」…` (the output device in use and the system default output; a mismatch is marked red), and on exit a line `声卡回调累计 N` — N = 0 means no sound was played this time. (These log lines are in Chinese.)

**iCloud save sync: off in the App the launcher installs and by default in an App you build; a paid developer account can turn it on in a build of your own.** The program has the same sync as on iPhone / iPad wired in, but it needs the App to carry the iCloud signing entitlement. By default the App is signed locally without it, so saves stay on this Mac, the log records one line saying iCloud is unavailable and only local saves are used, and the game runs as usual. With a paid developer account, download a Mac provisioning profile that carries iCloud, put the `.provisionprofile` into `~/dm-work/mac-sign` (or point `DM_MAC_SIGN_DIR` at its folder) and build with `DM_MAC_ICLOUD=1 dm/tools/mac_app.sh`: the script reads the team, bundle identifier and entitlements from the profile and signs with the matching certificate in your keychain. The bundle identifier in the profile decides the iCloud container, so a profile for your iOS App's identifier syncs with your iPhone / iPad. Contributed by [@xielh96](https://github.com/xielh96) ([#121](https://github.com/jhaizhou-ops/d2r-mobile/pull/121)). Without a paid account, bring your phone's progress over by importing it by hand as below.

### Importing saves from an iPhone / iPad

Importing is a one-time manual copy: afterwards each side goes its own way and progress diverges; to bring them together later you copy the whole thing again and let one side overwrite the other.

**1. Find the save on the iPhone / iPad**

- Quit the game completely on the phone / tablet first (swipe it away in the app switcher).
- Open the built-in Files app → "On My iPhone" (or "On My iPad") → "D2R Metal" → the `save` folder inside is the save.

**2. Copy the whole `save` folder, do not pick files**

It holds one folder per character (folder name = character name), a few shared-stash files and a `Settings` folder (game settings including the interface language — after copying, the Mac's game settings become the phone's). The switches on the Extras page are not in it; each device keeps its own.

AirDrop, a cable (the Files tab in Finder) or iCloud Drive all work for getting it to the Mac.

**3. Put it on the Mac**

1. Quit the game on the Mac completely (⌘Q).
2. In Finder press ⇧⌘G, enter `~/Library/Application Support/D2R Mobile` and press Return. (This folder exists only after the game has been started once.)
3. **Back up first**: rename the existing `save` folder there (for example `save backup`); do not delete it.
4. Put the `save` folder from the phone here. Correct looks like this: directly under `D2R Mobile/save/` are the character folders, `Settings` and a few `.d2i` files — no extra level (not `save/save/…`).
5. If `save.work`, `save.new` or `save.prev` sit next to it, leave them; the game manages them itself (it rebuilds the first two at launch, and `save.prev`, the previously saved version, is replaced at every save). A `save.work.orphan` folder holds the unsaved progress of a run that ended before it could save (kept aside, never put back into the save automatically); it can be deleted once you no longer need it.
6. Open the game; the phone's characters should appear on the main menu.

Got it wrong or want to go back: quit the game, take the `save` you just put in away, and rename the one from step 3 back to `save`.

The other direction (Mac → iPhone / iPad) uses the same files and mirrors the steps: quit the game on the Mac, copy the Mac's `save` into the game's folder in Files on the phone, replacing the one there (rename the phone's original first as a backup). Keep the App on both sides as current as you can.

Verified: on a Mac, a save placed in the save directory laid out as in step 4 shows its characters on the main menu after launch and can enter a game (one unattended run). The whole route from a real iPhone / iPad through the Files app onto the Mac, the other direction, and hardcore characters have not been operated by a person.

## Quitting and saving

Closing the window, ⌘Q and Quit in the menu all save before quitting, in any state: in game, with the pause menu open, with a panel open, and on the loading screen were each verified with one run. It waits at most 3 seconds; if saving has not finished by then, the log records a line saying it quit without saving.

After a forced quit or a crash, the system's "reopen windows?" dialog no longer comes up to block the game window on the next launch.

## Known shortcomings

- Not tried by hand yet: the resource-folder dialog on a fresh install, and PlayStation or Switch controllers on the Mac (an Xbox Wireless Controller is what has been used).
- The keys can't be rebound yet: the game's own Key Bindings page opens in the PC interface, but it doesn't take a new key, so the App doesn't offer it. The keys are D2R's PC defaults.
- The PC interface's panels are the console ones (the Switch build's own PC inventory and stash grids take no clicks), drawn a little smaller and higher than on a console so they end above the PC HUD. The panel group's tab bar keeps the tab it opened on when a key (C, T, Q) switches the page.
- Click-to-walk and clicks on monsters were verified in the camp and the Blood Moor. Clicking a distant monster through a wall may stop the character at the obstacle; step around and click again. The party, message log, help and mercenary keys (P, M, H, O) are untested.
- The Share Logs menu item and save panel have not been operated by a person; what was verified is the archive it produces.
- An App you build yourself does no update check (it does not go online), and has iCloud save sync only when built with `DM_MAC_ICLOUD=1` and a paid account's profile (see "Saves, logs and iCloud"). The App the launcher installs checks the project's releases and shows a new version on the main menu, but keeps its saves on this Mac.
