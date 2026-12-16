"""hv_hold_probe.py PORT MAC TRIES : arm, hv 1 (DAC 0, no pulses), poll status 5x/s for 6 s, stop. Repeat."""
import sys, time, serial, json
port, mac, tries = sys.argv[1], sys.argv[2], int(sys.argv[3])
s = serial.Serial(); s.port, s.baudrate, s.timeout = port, 115200, 0.05
s.dtr = False; s.rts = False; s.open()
def say(c, wait=0.2):
    s.write(("to %s %s\n" % (mac, c)).encode())
    t = time.time(); out = b""
    while time.time() - t < wait: out += s.read(512)
    return out.decode(errors="replace").strip()
try:
    for n in range(tries):
        say("stop", 0.5)
        print("try", n+1, "arm:", say("arm", 0.6)[-80:], flush=True)
        t0 = time.time()
        print("  hv1:", say("hv 1", 1.0)[-90:], flush=True)
        while time.time() - t0 < 6:
            r = say("status", 0.2)
            print("  %.1fs %s" % (time.time()-t0, r[-95:]), flush=True)
        say("stop", 0.5); time.sleep(2)
finally:
    print("final stop:", say("stop", 0.8))
