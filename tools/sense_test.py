"""sense_test.py PORT MAC MA : arm, boost on, set current, three sense pulses (500 us), stop. Always stops."""
import sys, time, serial
port, mac, ma = sys.argv[1], sys.argv[2], float(sys.argv[3])
s = serial.Serial(); s.port, s.baudrate, s.timeout = port, 115200, 0.2
s.dtr = False; s.rts = False
s.open()
def say(c, wait=1.0):
    s.write(("to %s %s\n" % (mac, c)).encode())
    t = time.time(); out = b""
    while time.time() - t < wait: out += s.read(512)
    print(time.strftime("%H:%M:%S"), c, "->", out.decode(errors="replace").strip(), flush=True)
try:
    say("arm"); say("hv 1", 2.0); say("ma %g" % ma)
    for _ in range(3): say("sense 500")
    say("adc 34"); say("adc 35")
finally:
    say("stop")
