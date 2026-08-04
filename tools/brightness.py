# -*- coding: utf-8 -*-
"""Fix / tune the LCD brightness over USB (Ender 3 V3 SE, this Marlin firmware).

Symptom it fixes: screen is black after flashing, or only visible in the dimmed
power-save state. Cause: a corrupt MAX_SCREEN_BRIGHTNESS value in EEPROM.
(v5+ of the firmware clamps this on load, so this is mostly a rescue tool.)

Raw luminance range is 164 (dimmest) .. 230 (brightest); M256 takes a percentage.

    python brightness.py
    > 230        set normal brightness to max
    > d175       set the power-save (dim) brightness
    > g          restore a known-good value (197)
    > ?          show current
    > q          quit                          (every change is saved to EEPROM)

Requires: pip install pyserial
"""
import sys, time
try:
    import serial
except ImportError:
    print("pyserial missing:  python -m pip install pyserial"); sys.exit(1)

PORT, BAUD = "COM3", 150000     # <-- change PORT to match your machine
GOOD = 197

def lum_to_B(L):   return max(0, min(100, round((L - 164) * 100 / 66)))
def B_to_lum(b):   return 164 + (b * 66) // 100

try:
    ser = serial.Serial(PORT, BAUD, timeout=0.3)
except Exception as e:
    print(f"Could not open {PORT}: {e}"); sys.exit(1)
time.sleep(0.6)

def cmd(c, wait=0.5):
    ser.reset_input_buffer(); ser.write((c + "\n").encode()); ser.flush()
    time.sleep(wait)
    return ser.read(ser.in_waiting or 1).decode(errors="replace").strip()

print("=== LCD brightness ===")
print(cmd("M256"))
print("\nEnter a raw luminance 164..230, or: d<N> = dim level, g = known-good, ? = show, q = quit\n")
while True:
    try:
        s = input("brightness> ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        break
    if s in ("q", "quit", "exit"): break
    if not s: continue
    if s == "?": print(cmd("M256")); continue
    if s == "g":
        b = lum_to_B(GOOD); print(cmd(f"M256 B{b}"), f"-> ~{B_to_lum(b)}"); continue
    if s.startswith("d"):
        try: L = int(s[1:])
        except ValueError: print("use d<number>, e.g. d175"); continue
        b = lum_to_B(L); print(f"dim -> ~{B_to_lum(b)}"); cmd(f"M256 D{b}"); continue
    try: L = int(s)
    except ValueError: print("expected a number 164..230 (or d<n>, g, ?, q)"); continue
    b = lum_to_B(L); r = cmd(f"M256 B{b}")
    print(f"normal -> ~{B_to_lum(b)} (B{b}). {'saved' if 'Stored' in r else r.splitlines()[0] if r else ''}")

ser.close()
print("Done. Last value is stored in EEPROM.")
