# Loopsy

Loopsy is a Blooper-style modifier looper insert effect for standalone MPCs. Record a loop, add up to eight layers
with undo and redo, and change the loop with two modifiers at a time.

![Loopsy PEDAL page](docs/screenshots/loopsy.png)

Not affiliated with or endorsed by the makers of the original hardware.

The full manual is [docs/MANUAL.md](docs/MANUAL.md).

## Requirements

* MPC OS 3.10.1 or later.
* On the MPC, go to **Preferences > Enhancements (Beta)**. Turn on **Enable Enhancements** and **External Plugin
  Support**. Then restart the MPC.

## Install

**OpenMPC Plugin Manager.** Install the Plugin Manager one time ([instructions](https://open-mpc.github.io/install.html)).
Open the Plugin Manager on the MPC. Find Loopsy (id `loopsy`). Select **Apply**. The MPC restarts one time.

**By hand.**

1. Download `Loopsy-<version>-mpc-sdk.zip` from the [Releases](../../releases) page.
2. Unzip it.
3. Copy the folder `GreasyCratez - VST - Loopsy` into the folder `VST2 Plugins` at the root of an MPC drive.
4. Restart the MPC.
5. Add Loopsy as an insert effect: **External VST Plugins > GreasyCratez > Loopsy**.

The same folder works on 32-bit and 64-bit MPCs. To remove Loopsy, delete the folder.

## MPC Sample (Knob FX)

Loopsy also runs on the MPC Sample as Knob FX. The MPC Sample needs firmware 1.4.0 or later.

1. On the MPC Sample, go to **MIDI Config > Dev Enhancements (Beta)**. Turn on **Custom Plug-In Support**.
2. Put the MPC Sample in **SD Card Access** mode.
3. Copy `GreasyCratez - VST - Loopsy` into `VST2 Plugins` on the microSD card.

The MPC Sample shows no screen for the plugin. These six parameters are the controls:

| | Knob 1 | Knob 2 | Knob 3 |
|---|---|---|---|
| Knobs | Rec/Dub | Mod A | Stability |
| Shift + knobs | Play/Stop | Mod B | Repeats |

Rec/Dub and Play/Stop are footswitches. Turn the knob past the middle to press the footswitch one time.

## Pages and Q-Links

The PEDAL and HIDDEN pages use Q-Link columns: each bank is one column of four controls, and Q-Link 1 is the top
control. The DIPS, GUIDE and BENT pages use Q-Link rows: each bank is one row of controls, left to right. Touch a
control to select its bank.

**PEDAL.** The pedal face, its front edge, the loop window and the hidden options panel. Columns.

| Q-Link | Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|---|
| 1 | Volume | Layers | Repeats | Ramp |
| 2 | Mod A | Stability | Mod B | Mod A On |
| 3 | Slot A (1 2 3) | Mode (NORM ADD SAMP) | Slot B (4 5 6) | Mod B On |
| 4 | Rec/Dub | - | Play/Stop | Smp Loop |

**HIDDEN.** The same screen. The Q-Links control the hidden options panel. Columns.

| Q-Link | Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|---|
| 1 | Expression | Stab Noise | One-Shot | Undo |
| 2 | Exp Active | Add Assist | Erase | Redo |

**DIPS.** The two dip switch banks of the pedal's rear edge. Rows: each bank is four adjacent switches.

| Bank | Q-Links 1 to 4, left to right |
|---|---|
| 1 | Polarity, Sweep, Sync, Bank B |
| 2 | Bank A, Play/Dub, Clock Sync, Dry Kill |
| 3 | Wiggle, Random, Bounce, Ramp Mod B |
| 4 | Ramp Mod A, Ramp Stab, Ramp Repeat, Ramp Layers |

**GUIDE.** The twelve modifiers and the pedal CC map. One row.

| Bank | Q-Links 1 to 4, left to right |
|---|---|
| 1 | Mod A, Stability, Mod B, Ramp |

**BENT.** Circuit bends on the looper's board. All bends are off while Bend is down. Rows.

| Bank | Q-Links 1 to 4, left to right |
|---|---|
| 1 (top row) | Xtal, Rot, Addr XOR, Skip |
| 2 (bottom row) | Ghosts, Howl, RAM, Bend |

**Program Mode Q-Links.**

| Q-Links | Controls |
|---|---|
| 13-16 | Volume, Layers, Repeats, Ramp |
| 9-12 | Mod A, Stability, Mod B, Stab Noise |
| 5-8 | Slot A, Mode, Slot B, Expression |
| 1-4 | Rec/Dub, Play/Stop, Mod A On, Mod B On |

| PEDAL | HIDDEN | DIPS |
|---|---|---|
| ![PEDAL](docs/skin-preview/Loopsy%20-%20PEDAL.png) | ![HIDDEN](docs/skin-preview/Loopsy%20-%20HIDDEN.png) | ![DIPS](docs/skin-preview/Loopsy%20-%20DIPS.png) |

| GUIDE | BENT |
|---|---|
| ![GUIDE](docs/skin-preview/Loopsy%20-%20GUIDE.png) | ![BENT](docs/skin-preview/Loopsy%20-%20BENT.png) |

The orange frame in a preview shows one Q-Link bank.

## Tested on

From [tested.json](tested.json):

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 0.1.0 | MPC Key 61 | 3.10.1.12 | 2026-12-05 |
| 0.1.1 | MPC Key 61 | 3.10.1.12 | 2026-12-12 |
| 0.1.2 | MPC Key 61 | 3.11.0.12 | 2026-12-20 |
| 0.2.0 | MPC Key 61 | 3.11.0.12 | 2026-12-22 |

The 0.1.2 files were tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-20 while still numbered 0.1.1; only the version number changed after that test.

Loopsy is not tested on a 64-bit MPC or on the MPC Sample.

## Build from source

Put this folder in `plugins/Loopsy` of [Akai's MPC Plugin SDK](https://github.com/inmusic-software/mpc-plugin-builder-sdk).
Then run `python tools/build_all.py` (Python with Pillow). Release steps: [docs/RELEASING.md](docs/RELEASING.md).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT ([LICENSE](LICENSE)), Copyright (c) 2026 GreasyCratez.

* The DSP is original. The Filter modifier uses a TPT state-variable filter, from Andrew Simper's (Cytomic)
  published technical papers.
* Skin fonts: Barlow Semi Condensed and Sedgwick Ave, SIL Open Font License ([tools/fonts/OFL.txt](tools/fonts/OFL.txt),
  [tools/fonts/OFL-SedgwickAve.txt](tools/fonts/OFL-SedgwickAve.txt)).
* Built with Akai's MPC Plugin SDK.
* Blooper is a trademark of its owner.

## Changes

* **0.2.0** (2026-12-22): the PEDAL and HIDDEN pages in 3D: the pedal, its front edge, a glass LOOP WINDOW and the hidden-options panel on a wooden desk, bigger print, glass value windows. Sound, parameters, Q-Links unchanged.
* **0.1.2** (2026-12-20): BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
* **0.1.1** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.0** First release.
