# -*- coding: utf-8 -*-
"""Load / inspect the bed mesh over USB (this Marlin firmware).

    g   load the built-in golden CR-Touch mesh   [G212 G]  <- recommended for printing
    v   print the active mesh                    [M420 V]
    q   quit

Requires: pip install pyserial
"""
import sys, time
try:
    import serial
except ImportError:
    print("pyserial missing:  python -m pip install pyserial"); sys.exit(1)

PORT, BAUD = "COM3", 150000     # <-- change PORT to match your machine
try:
    ser = serial.Serial(PORT, BAUD, timeout=0.3)
except Exception as e:
    print(f"Could not open {PORT}: {e}"); sys.exit(1)
time.sleep(0.6)

def cmd(c, w=2.5):
    ser.reset_input_buffer(); ser.write((c + "\n").encode()); ser.flush(); time.sleep(w)
    return ser.read(ser.in_waiting or 1).decode(errors="replace").strip()

print("g = load golden CR-Touch mesh | v = show active mesh | q = quit")
while True:
    try: s = input("mesh> ").strip().lower()
    except (EOFError, KeyboardInterrupt): break
    if s in ("q", "exit"): break
    if not s: continue
    if s == "g":
        print(cmd("G212 G")); print("--- active mesh ---"); print(cmd("M420 V"))
    elif s == "v":
        print(cmd("M420 V"))
    else:
        print("g / v / q")
ser.close()
