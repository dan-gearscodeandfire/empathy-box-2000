"""arm_soak.py PORT MAC SECONDS HV : arm (hv 1 if HV=1; DAC stays 0, never a pulse), poll status 4x/s,
log every drop to armed:false and re-arm. 'vbat' every 20 s holds the 60 s deadman off. Always stops."""
import sys, time, serial, json
port, mac, secs, hv = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4] == "1"
s = serial.Serial(); s.port, s.baudrate, s.timeout = port, 115200, 0.02
s.dtr = False; s.rts = False; s.open()
def say(c, wait=0.25):
    s.write(("to %s %s\n" % (mac, c)).encode())
    t = time.time(); out = b""
    while time.time() - t < wait: out += s.read(512)
    return out.decode(errors="replace")
def parse(r):
    for line in reversed(r.strip().splitlines()):
        i = line.find("{")
        if i >= 0:
            try: return json.loads(line[i:])
            except Exception: pass
    return None
def arm():
    say("arm", 0.5)
    if hv: say("hv 1", 1.0)
drops, polls, noreply = [], 0, 0
t0 = time.time(); last_keep = t0
try:
    arm(); armed_since = time.time()
    while time.time() - t0 < secs:
        st = parse(say("status"))
        polls += 1
        if st is None:
            noreply += 1; continue
        if not st.get("armed"):
            dt = time.time() - armed_since
            drops.append(round(dt, 1))
            print(time.strftime("%H:%M:%S"), "DROP after %.1f s armed" % dt, json.dumps(st), flush=True)
            arm(); armed_since = time.time()
        if time.time() - last_keep > 20:
            say("vbat", 0.3); last_keep = time.time()
finally:
    say("stop", 0.6)
    print("done: %.0f s, hv=%s, polls=%d, no-reply=%d, drops=%d %s" % (time.time()-t0, hv, polls, noreply, len(drops), drops), flush=True)
    print("final:", say("status", 0.6).strip())
