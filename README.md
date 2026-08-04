# Ender 3 V3 SE — printing without CR Touch, using the bed strain gauge

Custom Marlin firmware for the **Creality Ender 3 V3 SE** that lets the printer **home Z and probe the bed with the built-in load cell (strain gauge)** instead of the CR Touch probe.

**Why:** the CR Touch on my printer burned out. Stock firmware refuses to print without it. But the V3 SE has a *second* sensor — a strain gauge (HX711 load cell) under the bed, used by stock firmware only for one-point Z-offset. This firmware repurposes it as a full Z probe, so the printer works with the CR Touch **physically removed**.

> ⚠️ **Read the [Known problems](#known-problems--honest-assessment) section before flashing.** This works, but it is not as good as a real probe. I am publishing it because it is useful and because the fixes are known — see [How to make this better](#how-to-make-this-better-port-from-klipper).

---

## Hardware this was built for

| | |
|---|---|
| Printer | Creality Ender 3 V3 SE |
| Board | **CR4NS200320C14 → STM32F401RET6** ("F401" variant) |
| Stock firmware it was flashed over | V1.1.0_F401 |
| Load cell ADC | HX711, **SCK = PA4, SDO = PC6** |
| CR Touch connector | Z_STOP = PC14, SERVO0 = PC13 (unused by this firmware) |

Base: [navaismo/Ender-3V3-SE](https://github.com/navaismo/Ender-3V3-SE), branch `SMT32F401` (which is Creality's Marlin 2.0 source with community fixes).

**If your board is the older GD32F303 variant, this binary will not work** — you need to rebuild from source for that MCU. The pinout is identical, only the MCU differs.

---

## What works

- ✅ **Z homing via the strain gauge** — the nozzle taps the bed in the center, contact is detected by force, that becomes Z=0.
- ✅ **No more "CR Touch error"** anywhere — the probe self-test that hard-locks stock firmware in an infinite loop is neutralised.
- ✅ **Filament change / purge / print start** work without a probe.
- ✅ **A hardcoded "golden" bed mesh** — the last mesh made by the (now dead) CR Touch is compiled into the firmware and can be restored at any time with `G212 G`. This is the recommended way to print.
- ✅ **Bed mesh probing with the nozzle** (`G29`) — works, but see known problems.
- ✅ Power-loss recovery writes to SD disabled (no constant SD wear/stutter during prints).
- ✅ Screen brightness is validated on load, so a corrupt EEPROM value can't leave you with a black screen.

## What does NOT work well

See [Known problems](#known-problems--honest-assessment). Short version: **the auto-generated mesh is unreliable**, because a single load cell mounted under one corner of the bed has very uneven sensitivity across the bed.

---

## Install

1. Get a microSD card, **FAT32**, 4096-byte allocation unit.
2. From the [Release](../../releases), download `E3V3SE_F401_prod_v5.bin` (**recommended — see version table below**).
3. Put it inside a folder named exactly `STM32F4_UPDATE` in the SD card root:
   ```
   SD:/STM32F4_UPDATE/E3V3SE_F401_prod_v5.bin
   ```
4. Power off the printer, insert the SD into the **mainboard** slot (not the screen slot), power on. Wait ~15 s.
5. Connect over USB at **150000 baud** (not 115200) for the debug/G-code commands below.

**If it doesn't flash:** rename the `.bin` to a *new* name (e.g. `fix02.bin`). The bootloader skips a file whose name matches the last one it flashed. Also try a different SD card (≤8 GB works best).

**Rollback:** flash the official Creality firmware the same way. The bootloader is not touched by SD flashing, so you can always go back.

### After flashing

```gcode
G212 G      ; load the built-in golden CR-Touch mesh into EEPROM, enables leveling
G28         ; home — Z is found by tapping the bed with the nozzle
```
Then set your Z-offset for the first layer as usual (babystep while printing, then `M500`).

---

## Version table

All binaries are in the [Release](../../releases). They differ only in probing behaviour.

| Version | State | Notes |
|---|---|---|
| **v5** | ✅ **Recommended** | Most stable. Prints. Golden mesh works. Auto-mesh is mediocre but does not crash the head. |
| v6b | ⚠️ OK | v5 + power-loss SD writes disabled + median-of-3 taps per mesh point + larger travel clearance. |
| v7 | ❌ Experimental, **do not use blindly** | Adds Klipper-style "onset" contact detection. It shifted the coordinate frame in my test and **scratched the bed**. The idea is right, the implementation needs work. |
| v1–v4 | Historic | Development steps, kept for reference. |

> **The source in this repo is the v7 state** (the latest experiment), *not* v5. If you want to reproduce the recommended binary, flash the released `v5.bin`. The v5↔v7 differences are described in `patches/` comments and the version table above. This is called out explicitly so nobody is surprised.

---

## Building from source

```bash
git clone -b SMT32F401 https://github.com/navaismo/Ender-3V3-SE.git
cd Ender-3V3-SE
git apply /path/to/patches/strain-gauge-probe.patch
pio run -e STM32F401RE_creality
# output: .pio/build/STM32F401RE_creality/firmware.bin
```

**Windows gotcha:** build from a **short path** like `C:\e3se`. Marlin's deep relative includes blow past the 260-char `MAX_PATH` limit and you get a confusing `Marduino.h: No such file or directory` error even though the file exists.

---

## How it works

### The core: `sgProbeZ()` in `Marlin/src/module/AutoOffset.cpp`

Creality's own HX711 driver (`ProbeAcq` / `checkTrigger`) is present in the stock source, but **its trigger logic does not work for this unit**: it expects the force reading to *increase* on contact, while on my printer the reading *drops* by ~250,000 counts. It also samples the ADC *while the Z motor is stepping*, which injects noise and causes false triggers.

So this firmware adds its own probe routine:

1. Discard the first ~12 HX711 samples (warm-up transient).
2. Take a median baseline while stationary, and measure the noise band.
3. Step Z down in small increments (0.3 mm).
4. **Pause**, then read a median of several samples — *no motor motion during the read*.
5. Trigger when `|baseline − reading| > threshold` — sign-agnostic, so load cell polarity does not matter.

Typical numbers on my machine: **noise ±170 counts, contact ≈ 250,000 counts** — a ~1000× margin, which is why the simple threshold is reliable *near the sensor*.

`sgProbeZ()` is wired into two places:
- `home_z_safely()` in `G28.cpp` → `G28` homes Z with the nozzle.
- `Probe::run_z_probe()` in `probe.cpp` → `G29` / mesh probing uses it.

### Other changes

| File | Change |
|---|---|
| `feature/bltouch.cpp` | `deploy_proc()` / `stow_proc()` return success immediately. Without this, the missing probe triggers `while(1){ idle(); CR_Touch_error_func(); }` — an infinite loop that hard-locks the printer. |
| `Configuration.h` | `NOZZLE_TO_PROBE_OFFSET {0,0,0}` (the nozzle *is* the probe), `GRID_MAX_POINTS_X 4`, larger `Z_CLEARANCE_BETWEEN_PROBES`. |
| `module/AutoOffset.cpp` | `sgProbeZ()`, `loadGoldenMesh()` (+ `G212 G` command). |
| `module/settings.cpp` | Clamp screen brightness on EEPROM load (prevents permanently black screen). |
| `feature/powerloss.cpp` | `PrintJobRecovery::save()` returns immediately — no SD writes during printing. |
| `lcd/dwin/e3v2/dwin.cpp` | Skip the forced first-run calibration wizard (it drives the nozzle into the bed unsafely). |

### Useful G-code

| Command | What it does |
|---|---|
| `G212 H C200` | Dump 200 raw HX711 readings to serial. **Safest first test** — no motion. Press the bed with your hand; the numbers must move. |
| `G212 G` | Load the built-in golden CR-Touch mesh, save it, enable leveling. |
| `G212 K` | Single nozzle tap at the sensor position (Creality's routine). |
| `M256 B<0-100>` | Set screen brightness (fixes a black screen without reflashing). |

---

## Known problems — honest assessment

**1. The auto-generated bed mesh is unreliable. This is the big one.**

There is one load cell, mounted under one corner of the bed. The force that reaches it from a nozzle tap depends heavily on *where* on the bed you tap:
- Near the sensor: strong signal, triggers early → the nozzle may over-press before detection.
- Far from the sensor: weak signal, may not reach the threshold at all → in the worst case the nozzle keeps descending and pushes into the bed (audible stepper skipping, bed scratches).

In practice: with a 4×4 grid most points are fine and 1–3 points are off by up to ~1 mm. With denser grids (I tried 10×10) the far corner reliably fails.

**Workaround: use the golden mesh (`G212 G`) instead of `G29`.** A mesh made by a real probe, compiled in, is far better than a bad mesh made by this one.

**2. Z=0 sits slightly below the true bed surface.** The trigger fires only after the nozzle has already pressed *into* the bed a little. You compensate with Z-offset, but it means "Z=0" is not the physical surface. v7 tried to fix this properly (see below) and made things worse in its current state.

**3. Print quality is average.** Banding, mild under-extrusion, elephant's foot, some stringing. Most of this is normal slicer/PID/pressure-advance tuning that I have not done — it is not necessarily the probe's fault.

**4. The screen can appear black after flashing.** This is a corrupt brightness value in EEPROM, not dead hardware. Fixed in v5+ by clamping the value on load; on older builds use `M256 B100` over USB. There is a Python helper in `tools/brightness.py`.

**5. Mesh grid is fixed at 4×4** to match my golden mesh. Changing it means re-hardcoding the golden mesh array.

---

## How to make this better (port from Klipper)

**Important context: this problem is already solved properly — in Klipper.** After finishing this firmware I moved the same printer to [Klipper](https://www.klipper3d.org/) with the [0xD34D fork](https://github.com/0xD34D/klipper_ender3_v3_se), whose mainline `load_cell_probe` module handles this exact hardware. There, `BED_MESH_CALIBRATE` produces a **clean, accurate mesh** that matches the real CR Touch mesh — the thing that does not work well in this Marlin firmware.

So if you want to improve this firmware, the algorithms to copy are known and proven:

1. **Continuous tare / drift filter** — Klipper continuously re-zeroes the load cell during the probing move, rejecting slow drift (thermal, cable tension). This is *the single biggest quality difference*, and it is why Klipper's mesh is clean and this one is not. See `drift_filter_cutoff_frequency` in Klipper's `load_cell_probe`.
2. **Onset detection (back-tracking the force curve)** — instead of "trigger when force exceeds X", record the (height, force) curve and, after triggering, walk *back* to the point where force first started rising. That point is the true surface, so press-in bias cancels out and is computed per-tap from data rather than being a magic constant. I attempted this in v7 (`sgProbeZ()` has a ring buffer and back-tracking) but got the coordinate frame wrong — **the idea is correct, the integration needs fixing**.
3. **Reject bad taps by curve shape** — if the force curve is not monotonic after onset, discard the tap and retry, instead of averaging garbage in.
4. **A real force calibration** (`counts_per_gram`) so the trigger threshold is in grams rather than raw ADC counts, which makes it comparable across positions.

Files to read: `klippy/extras/load_cell_probe.py` and `klippy/extras/load_cell.py` in any recent Klipper checkout.

**My honest recommendation:** if you just want your printer working without a CR Touch and you have a Raspberry Pi (or any spare Linux box), **use Klipper** — it does this better today. Use this firmware if you want to stay on Marlin, keep the stock screen, and don't want a host computer.

---

## Repo layout

```
patches/strain-gauge-probe.patch   Unified diff against navaismo SMT32F401
modified/                          The modified files, full copies (easier to read)
upstream-orig/                     The unmodified originals, for reference/diffing
tools/                             Python helpers (serial logger, brightness fixer, mesh switcher)
klipper-reference/                 Working Klipper config for the same printer (load_cell_probe)
```

## Credits & license

- Base firmware: Creality's Marlin source via [navaismo/Ender-3V3-SE](https://github.com/navaismo/Ender-3V3-SE).
- The HX711 driver and `ProbeAcq` framework are Creality's own code (author noted in file headers as 王玉龙, 2022).
- Klipper's `load_cell_probe` (referenced for algorithms, no code copied) — [Klipper3d](https://github.com/Klipper3d/klipper).
- Marlin is GPLv3; this work is published under the same license.

**No warranty.** This firmware drives your nozzle into your bed on purpose. It can scratch the build surface or skip steps if the load cell does not trigger. Keep a hand near the power switch the first few times.
