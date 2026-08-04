# -*- coding: utf-8 -*-
"""Timestamped serial logger for the Ender 3 V3 SE running this Marlin firmware.

Logs everything the printer prints (including SGPROBE debug lines) to a file,
and lets you type G-code interactively at the same time.

    python serial_logger.py         ->  logs/printer_YYYYmmdd_HHMMSS.log
    q + Enter                       ->  quit

Requires: pip install pyserial
Note: this firmware uses 150000 baud, NOT 115200.
"""
import sys, time, os, threading, datetime
try:
    import serial
except ImportError:
    print("pyserial missing:  python -m pip install pyserial"); sys.exit(1)

PORT, BAUD = "COM3", 150000     # <-- change PORT to match your machine

logdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(logdir, exist_ok=True)
logfile = os.path.join(logdir, "printer_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".log")

try:
    ser = serial.Serial(PORT, BAUD, timeout=0.2)
except Exception as e:
    print(f"Could not open {PORT}: {e}\n(close other terminals - only one program can hold the port)")
    sys.exit(1)

f = open(logfile, "a", encoding="utf-8", buffering=1)
stop = False

def ts():
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]

def log(line, direction):
    rec = f"[{ts()}] {direction} {line}"
    f.write(rec + "\n")
    if direction == "<<":
        print(rec)

def reader():
    buf = b""
    while not stop:
        try:
            n = ser.in_waiting
            data = ser.read(n) if n else b""
        except Exception:
            break
        if data:
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                log(line.decode(errors="replace").rstrip("\r"), "<<")
        else:
            time.sleep(0.02)

threading.Thread(target=reader, daemon=True).start()
print(f"=== LOGGER RUNNING ===\nPort: {PORT} @ {BAUD}\nLog:  {logfile}")
print("Type G-code (e.g. M114, M119, G212 H C20). 'q' to quit.\n")
try:
    while True:
        s = input()
        if s.strip().lower() in ("q", "quit", "exit"):
            break
        if s.strip():
            ser.write((s.strip() + "\n").encode()); ser.flush()
            log(s.strip(), ">>")
except (EOFError, KeyboardInterrupt):
    pass
stop = True
time.sleep(0.3)
ser.close(); f.close()
print(f"\nSaved: {logfile}")
