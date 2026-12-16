"""Send commands to the test firmware and print each reply.

Through the master (firmware/master), to helpers on battery:
    python bench.py --port COM5 list
    python bench.py --port COM5 "to 24:6F:28:AA:BB:CC arm" "to 24:6F:28:AA:BB:CC hv 1"
    python bench.py --port COM5 "all stop"

Straight into a helper (firmware/helper) over USB, resistor load only:
    python bench.py --port COM6 arm "hv 1" "ma 10" "pulse 100" status stop

Commands run in order on one open connection. The port is opened with DTR and RTS held low
so the dev board does not reset (a reset would clear arm, the boost and the current setting).
Needs pyserial; PlatformIO's Python has it: %USERPROFILE%\\.platformio\\penv\\Scripts\\python.exe
"""
import argparse
import sys
import time

import serial
from serial.tools import list_ports

FIRST_REPLY_S = 2.0  # how long to wait for the first reply line
MORE_REPLIES_S = 0.4  # then keep collecting until the line has been quiet this long (several helpers)


def read_replies(ser):
    lines = []
    ser.timeout = FIRST_REPLY_S
    while True:
        line = ser.readline().decode("ascii", "replace").strip()
        if not line:
            return lines
        lines.append(line)
        ser.timeout = MORE_REPLIES_S


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", help="serial port, e.g. COM5 (omit to list ports)")
    ap.add_argument("--wait", type=float, default=0.0, help="seconds to pause between commands")
    ap.add_argument("commands", nargs="*")
    args = ap.parse_args()

    if not args.port:
        for p in list_ports.comports():
            print(p.device, "-", p.description)
        return 0

    ser = serial.Serial()
    ser.port = args.port
    ser.baudrate = 115200
    ser.dtr = False
    ser.rts = False
    ser.open()
    try:
        time.sleep(0.2)
        ser.reset_input_buffer()
        failed = False
        for cmd in args.commands:
            ser.write((cmd + "\n").encode("ascii"))
            replies = read_replies(ser)
            print(f"> {cmd}")
            for reply in replies or ["(no reply)"]:
                print(f"  {reply}")
            if not replies or any('"ok":true' not in r for r in replies):
                failed = True
            time.sleep(args.wait)
        return 1 if failed else 0
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
