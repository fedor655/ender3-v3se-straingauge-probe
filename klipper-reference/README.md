# Klipper reference — the same printer, done properly

This folder documents how the **same hardware** (Ender 3 V3 SE, F401 board, CR Touch removed) is configured under Klipper, where the strain-gauge probe works considerably better than in the Marlin firmware in this repo.

Use this as the reference implementation when porting improvements back into Marlin.

## What you need

- **Firmware for the board:** built from [0xD34D/klipper_ender3_v3_se](https://github.com/0xD34D/klipper_ender3_v3_se) (a Klipper fork that carries the Creality V3 SE extras). Build config:
  - `CONFIG_MACH_STM32F401=y`
  - `CONFIG_STM32_FLASH_START_10000=y` — **64 KiB bootloader offset**, required
  - `CONFIG_STM32_CLOCK_REF_8M=y` — 8 MHz crystal
  - `CONFIG_STM32_SERIAL_USART1=y`, `CONFIG_SERIAL_BAUD=250000`
  - `CONFIG_WANT_HX71X=y` — the load cell ADC
  - Flash `out/klipper.bin` exactly like the Marlin binary: `SD:/STM32F4_UPDATE/klipper.bin`
- **A host:** Raspberry Pi (or any Linux box) running Klippy + Moonraker + Mainsail.
- `numpy` and `scipy` in the Klippy virtualenv — `load_cell_probe` requires them.

## Key config sections (excerpt from my working `printer.cfg`)

The pinout is identical to the older GD32 board, so the community V3 SE config applies. The parts that matter for probing without a CR Touch:

```ini
# The nozzle is the probe: Z homes by tapping the bed with the hot end.
[load_cell_probe]
sensor_type: hx711
dout_pin: PC6
sclk_pin: PA4
trigger_force: 75              # grams — much gentler than a raw ADC threshold
force_safety_limit: 2000       # abort if force exceeds 2 kg
z_offset: 0.0
counts_per_gram: 30.0          # see note below
reference_tare_counts: 314000
sensor_orientation: inverted   # load DECREASES counts on this unit
drift_filter_cutoff_frequency: 0.8   # continuous re-tare — the key feature

[stepper_z]
endstop_pin: probe:z_virtual_endstop

[safe_z_home]
home_xy_position: 110, 110     # centre of the bed; no probe X/Y offset (nozzle IS the probe)
speed: 150
z_hop: 10
z_hop_speed: 10

[bed_mesh]
speed: 120
horizontal_move_z: 5
mesh_min: 20, 20
mesh_max: 200, 200
probe_count: 4, 4
algorithm: bicubic

# The [bltouch] section from the stock community config must be removed/commented.
```

### Note on calibration

`LOAD_CELL_CALIBRATE` refuses to finish on this printer: it wants the calibration mass to change the reading by more than 1 %, which on this bed means roughly **2.7 kg**. A 614 g bottle only moved the reading by ~19,000 counts out of ~314,000 (0.23 %).

The values above were therefore set **manually**:
- Rest reading ≈ 314,000 counts → `reference_tare_counts`
- 614 g → −19,092 counts → ≈ 31 counts/gram → `counts_per_gram: 30`
- Load *decreases* the count → `sensor_orientation: inverted`

With `trigger_force: 75` that is ~2,250 counts of signal versus ~330 counts of noise — a comfortable margin.

## Why this works better than the Marlin version

1. **`drift_filter_cutoff_frequency`** — continuous re-taring during the probing move rejects slow drift (thermal, cable tension). The Marlin firmware in this repo takes a single baseline before each tap, so drift shows up directly as mesh error.
2. **Force in grams, not raw counts** — the threshold means the same thing everywhere on the bed.
3. **Onset/curve analysis** in `load_cell_probe.py` removes press-in bias instead of leaving it for the user's Z-offset.
4. **Safety limit** aborts on excessive force instead of grinding the nozzle into the bed.

Result on the same machine: `BED_MESH_CALIBRATE` produces a smooth mesh that matches the mesh the real CR Touch used to produce — the Marlin implementation in this repo does not reach that quality.

## Trade-offs

- The stock touchscreen does **not** work under Klipper — you control the printer from a browser (Mainsail).
- You need a host computer powered on whenever you print.

If those are unacceptable, stay on the Marlin firmware in this repo and use the golden mesh.
