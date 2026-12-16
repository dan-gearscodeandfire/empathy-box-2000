"""pulse_test.py PORT MAC START_HHMMSS MA COUNT HZ WIDTH_US : at START arm, boost on, settle 2 s,
set the current, fire COUNT pulses at HZ, then stop. Always stops."""
import sys, time, datetime, serial
port, mac, start = sys.argv[1], sys.argv[2], sys.argv[3]
ma, count, hz, width = float(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])
s = serial.Serial(); s.port, s.baudrate, s.timeout = port, 115200, 0.2
s.dtr = False; s.rts = False
s.open()
def say(c, wait=1.0):
    s.write(("to %s %s\n" % (mac, c)).encode())
    t = time.time(); out = b""
    while time.time() - t < wait: out += s.read(512)
    print(time.strftime("%H:%M:%S"), c, "->", out.decode(errors="replace").strip(), flush=True)
now = datetime.datetime.now()
if start == "now":
    t0 = now
else:
    h, m, sec = int(start[:2]), int(start[2:4]), int(start[4:])
    t0 = now.replace(hour=h, minute=m, second=sec, microsecond=0)
try:
    say("status")
    while datetime.datetime.now() < t0: time.sleep(0.05)
    say("arm"); say("hv 1", 2.0)
    say("ma %g" % ma)
    say("burst %d %d %d" % (count, hz, width))
    end = time.time() + count / hz + 1
    while time.time() < end:
        say("status", 0.5); time.sleep(1.5)
finally:
    say("stop"); say("status")
