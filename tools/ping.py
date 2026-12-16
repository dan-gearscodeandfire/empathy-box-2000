import sys, time, serial
port, mac = sys.argv[1], sys.argv[2]
s = serial.Serial(); s.port, s.baudrate, s.timeout = port, 115200, 0.1
s.dtr = False; s.rts = False; s.open()
for c in sys.argv[3:]:
    s.write(("to %s %s\n" % (mac, c)).encode()); t=time.time(); o=b""
    while time.time()-t<1.0: o+=s.read(512)
    print(c, "->", o.decode(errors="replace").strip())
