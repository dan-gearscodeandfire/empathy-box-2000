"""DM damage box bench console: a small web GUI in front of the master ESP32.

    python server.py                 find the master on a serial port, serve http://127.0.0.1:8790
    python server.py --port COM5     use this serial port
    python server.py --demo          no hardware: two simulated helpers, to look at the GUI
    python server.py --host 0.0.0.0  reachable from the LAN (anyone on it can fire the outputs)

The master runs firmware/master and relays to the helpers (firmware/helper) over ESP-NOW.
Standard library plus pyserial; PlatformIO's Python has pyserial:
    %USERPROFILE%\\.platformio\\penv\\Scripts\\python.exe server.py
"""
import argparse
import collections
import json
import queue
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).parent / "static"
MIME = {".html": "text/html; charset=utf-8", ".woff2": "font/woff2", ".css": "text/css", ".js": "text/javascript"}

MAC_RE = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
CMD_RE = re.compile(r"^[a-z0-9 .]{1,40}$")

REPLY_S = 1.5  # wait this long for one helper's answer
SWEEP_S = 0.5  # collect answers this long after a broadcast
ONLINE_S = 5.0  # a helper not heard from for this long is shown as lost
POLL_S = 2.0


class DemoMaster:
    """Stands in for the serial port: a master with two helpers that answer like the firmware."""

    def __init__(self):
        self.out = queue.Queue()
        self.helpers = {
            mac: dict(armed=False, hv=False, dac=0, vbat=vbat)
            for mac, vbat in (("24:6F:28:AA:BB:01", 7.92), ("24:6F:28:AA:BB:02", 7.31))
        }

    def close(self):
        pass

    def readline(self):
        try:
            return self.out.get(timeout=0.5)
        except queue.Empty:
            return b""

    def _status(self, h):
        return dict(ok=True, armed=h["armed"], hv=h["hv"], dac=h["dac"], ma=round(h["dac"] * 0.3211, 1),
                    vbat=h["vbat"], burst_left=0)

    def _helper(self, mac, cmd):
        h = self.helpers[mac]
        word, _, arg = cmd.partition(" ")
        if word == "id":
            reply = dict(ok=True, fw="dmbox-helper", ver=2, mac=mac)
        elif word in ("pulse", "burst", "sense") and not h["armed"]:
            reply = dict(ok=False, err="not armed")
        elif word in ("hv", "ma") and float(arg) and not h["armed"]:
            reply = dict(ok=False, err="not armed")
        elif word == "sense":
            ma = round(h["dac"] * 0.3211 * (0.98 if h["hv"] else 0), 1)
            reply = dict(ok=True, width_us=int(arg), set_ma=round(h["dac"] * 0.3211, 1), sense_mv=ma * 10, sense_ma=ma)
        elif word in ("pulse", "burst"):
            reply = dict(ok=True)
        else:
            if word == "arm":
                h["armed"] = True
            elif word == "stop":
                h.update(armed=False, hv=False, dac=0)
            elif word == "hv":
                h["hv"] = arg != "0"
            elif word == "ma":
                h["dac"] = round(float(arg) / 0.3211)
            reply = self._status(h)
        self.out.put(f"{mac} {json.dumps(reply)}\n".encode())

    def write(self, data):
        line = data.decode().strip()
        if line == "mac":
            self.out.put(b'{"ok":true,"fw":"dmbox-master","ver":1,"mac":"24:6F:28:AA:BB:00","channel":11}\n')
        elif line == "list":
            for mac in self.helpers:
                self._helper(mac, "id")
        elif line.startswith("all "):
            for mac in self.helpers:
                self._helper(mac, line[4:])
        elif line.startswith("to "):
            _, mac, cmd = line.split(" ", 2)
            if mac in self.helpers and cmd.startswith("sets "):
                s, count, hz, width, gap = (int(x) for x in cmd.split()[1:6])
                total = s * -(-count * 1000 // hz) + (s - 1) * gap
                self.out.put((json.dumps(dict(ok=True, player=1, sets=s, count=count, hz=hz, width_us=width,
                                              gap_ms=gap, pulses=s * count, total_ms=total)) + "\n").encode())
                self._helper(mac, f"burst {count} {hz} {width}")
            elif mac in self.helpers:
                self._helper(mac, cmd)
            else:
                self.out.put(f'{mac} {{"ok":false,"err":"not delivered"}}\n'.encode())


def open_serial(port):
    import serial

    ser = serial.Serial()
    ser.port = port
    ser.baudrate = 115200
    ser.timeout = 0.5
    # held low so opening the port does not reset the dev board
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def find_master():
    """Ask every serial port who it is and return the one running the master firmware."""
    from serial.tools import list_ports

    for info in list_ports.comports():
        try:
            ser = open_serial(info.device)
        except Exception:
            continue
        try:
            time.sleep(0.2)
            ser.reset_input_buffer()
            ser.write(b"mac\n")
            deadline = time.time() + 1.5
            while time.time() < deadline:
                if b"dmbox-master" in ser.readline():
                    return ser
        except Exception:
            pass
        ser.close()
    return None


class Bus:
    """Owns the link to the master: one reader thread, one command at a time."""

    def __init__(self, port, demo):
        self.port, self.demo = port, demo
        self.ser = None
        self.port_name = None
        self.master = None
        self.helpers = {}
        self.log = collections.deque(maxlen=200)
        self.cmd_lock = threading.Lock()
        self.pending = False
        self.replies = queue.Queue()
        self.last = {}  # mac -> the settings of the last stimulus command it took, for the page

    def note(self, kind, text):
        self.log.append(dict(t=time.strftime("%H:%M:%S"), kind=kind, text=text))

    # ---- reader thread -------------------------------------------------------------
    def connect(self):
        if self.demo:
            self.ser, self.port_name = DemoMaster(), "demo"
        elif self.port:
            self.ser, self.port_name = open_serial(self.port), self.port
        else:
            ser = find_master()
            if ser is None:
                return
            self.ser, self.port_name = ser, ser.port
        self.note("event", f"master link open on {self.port_name}")
        self.ser.write(b"mac\n")

    def on_line(self, line):
        mac, payload = None, line
        if len(line) > 18 and line[17] == " " and MAC_RE.match(line[:17]):
            mac, payload = line[:17], line[18:]
        try:
            obj = json.loads(payload)
        except ValueError:
            obj = {}
        if mac is None and obj.get("fw") == "dmbox-master":
            self.master = obj.get("mac")
        if mac and obj.get("err") != "not delivered":
            h = self.helpers.setdefault(mac, dict(mac=mac))
            h["seen"] = time.time()
            for key in ("fw", "ver", "armed", "hv", "dac", "ma", "vbat", "burst_left"):
                if key in obj:
                    h[key] = obj[key]
        if self.pending and "event" not in obj:
            self.replies.put((mac, line))
        elif "boot" not in obj and obj.get("fw") != "dmbox-master":
            self.note("event", line)

    def read_forever(self):
        while True:
            try:
                if self.ser is None:
                    self.connect()
                    if self.ser is None:
                        time.sleep(2)
                    continue
                raw = self.ser.readline()
                if raw:
                    self.on_line(raw.decode("ascii", "replace").strip())
            except Exception as exc:
                if self.ser is not None:
                    self.note("event", f"master link lost: {exc}")
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                self.ser, self.master = None, None
                time.sleep(2)

    # ---- commands ------------------------------------------------------------------
    def command(self, target, cmd, quiet=False):
        """target = a helper MAC, "all", or "master". Returns the reply lines."""
        if target == "master":
            text = cmd
        elif target == "all":
            text = f"all {cmd}"
        else:
            text = f"to {target} {cmd}"
        one = target not in ("all",) and cmd != "list"
        with self.cmd_lock:
            ser = self.ser
            if ser is None:
                return ['{"ok":false,"err":"master not connected"}']
            while not self.replies.empty():
                self.replies.get_nowait()
            self.pending = True
            got = []
            try:
                ser.write((text + "\n").encode("ascii"))
                deadline = time.time() + (REPLY_S if one else SWEEP_S)
                while time.time() < deadline:
                    try:
                        mac, line = self.replies.get(timeout=max(0.01, deadline - time.time()))
                    except queue.Empty:
                        break
                    got.append(line)
                    if one and (target == "master" or mac == target):
                        break
            except Exception as exc:
                got.append(json.dumps(dict(ok=False, err=f"serial write failed: {exc}")))
            finally:
                self.pending = False
        if target not in ("master", "all"):
            self.remember(target, cmd, got)
        if not quiet:
            self.note("sent", text)
            for line in got or ["(no reply)"]:
                self.note("reply", line)
        return got

    def poll_forever(self):
        sweep = True
        while True:
            time.sleep(POLL_S)
            if self.ser is None:
                continue
            if sweep:
                self.command("master", "list", quiet=True)
            sweep = not sweep
            for mac, h in list(self.helpers.items()):
                if time.time() - h.get("seen", 0) < 2 * ONLINE_S:
                    self.command(mac, "status", quiet=True)

    def remember(self, mac, cmd, got):
        """Keep what the unit was last told (current, and the last pulse/burst/sets), whoever sent it."""
        words = cmd.split()
        if not words or words[0] not in ("ma", "pulse", "burst", "sets"):
            return
        ok = any('"ok":true' in line.replace(" ", "") for line in got)
        if not ok:
            return
        try:
            n = [float(w) if words[0] == "ma" else int(w) for w in words[1:]]
        except ValueError:
            return
        last = self.last.setdefault(mac, dict(seq=0))
        if words[0] == "ma" and n:
            last["ma"] = n[0]
        elif words[0] == "pulse" and n:
            last.update(kind="pulse", width=n[0], count=1, hz=None, sets=1, gap=None)
        elif words[0] == "burst" and len(n) >= 3:
            last.update(kind="burst", count=n[0], hz=n[1], width=n[2], sets=1, gap=None)
        elif words[0] == "sets" and len(n) >= 5:
            last.update(kind="sets", sets=n[0], count=n[1], hz=n[2], width=n[3], gap=n[4])
        else:
            return
        last.update(seq=last["seq"] + 1, t=time.strftime("%H:%M:%S"))

    def state(self):
        now = time.time()
        helpers = []
        for mac in sorted(self.helpers):
            h = dict(self.helpers[mac])
            age = now - h.pop("seen", 0)
            h["online"] = age < ONLINE_S
            h["last"] = self.last.get(mac)
            helpers.append(h)
        return dict(connected=self.ser is not None, port=self.port_name, demo=self.demo, master=self.master,
                    helpers=helpers, log=list(self.log))


def make_handler(bus):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/api/state":
                return self.send_json(bus.state())
            rel = "index.html" if self.path == "/" else self.path.lstrip("/")
            path = (STATIC / rel).resolve()
            if STATIC.resolve() not in path.parents or not path.is_file():
                return self.send_error(404)
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", MIME.get(path.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except ValueError:
                return self.send_json(dict(ok=False, err="bad JSON"), 400)
            if self.path == "/api/stop":
                return self.send_json(dict(replies=bus.command("all", "stop")))
            if self.path == "/api/send":
                target, cmd = str(req.get("target", "")), str(req.get("cmd", ""))
                if not (target == "all" or MAC_RE.match(target)) or not CMD_RE.match(cmd):
                    return self.send_json(dict(ok=False, err="bad target or command"), 400)
                return self.send_json(dict(replies=bus.command(target, cmd)))
            self.send_error(404)

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", help="serial port of the master (default: find it)")
    ap.add_argument("--demo", action="store_true", help="simulated master and helpers, no hardware")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--http", type=int, default=8790)
    args = ap.parse_args()

    bus = Bus(args.port, args.demo)
    threading.Thread(target=bus.read_forever, daemon=True).start()
    threading.Thread(target=bus.poll_forever, daemon=True).start()
    print(f"DM damage box console: http://{args.host}:{args.http}" + ("  (demo)" if args.demo else ""))
    ThreadingHTTPServer((args.host, args.http), make_handler(bus)).serve_forever()


if __name__ == "__main__":
    main()
