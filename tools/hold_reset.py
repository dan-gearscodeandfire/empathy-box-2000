"""hold_reset.py PORT SECONDS : hold an ESP32 devkit in reset (RTS -> EN low), then release it."""
import sys
import time

import serial

port, seconds = sys.argv[1], float(sys.argv[2])
s = serial.Serial()
s.port, s.baudrate = port, 115200
s.dtr = False  # IO0 high, so the release boots the app, not the bootloader
s.rts = True   # EN low: held in reset
s.open()
print(f"{time.strftime('%H:%M:%S')} {port} held in reset for {seconds:.0f} s", flush=True)
time.sleep(seconds)
s.rts = False
s.close()
print(f"{time.strftime('%H:%M:%S')} {port} released", flush=True)
