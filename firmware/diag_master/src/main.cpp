// DM damage box master: bring-up diagnostics for the ElectroCookie boards (pin map v3).
//
// On boot it prints one report, then streams a line whenever an input changes:
//   1. I2C scan of the main bus (expect the HW-617 at 0x70 and the Wombats at 0x6C-0x6F)
//   2. a scan behind each mux channel (expect an SSD1306 at 0x3C on ch0 = OLED X)
//   3. every Wombat found: version, then a quadrature encoder on WP2/WP3 and on WP1/WP0
//   4. every OLED found shows its header's name (X, Y, Z, MAX, DAMAGE); the first one found shows a
//      live screen instead (switches, encoder counts, uptime, its name at the bottom)
// LED1-4 (D23, D19, TX2, D4, all active-low) light one at a time, 1 to 4, half a second each, so a
// lead in the wrong header lights out of order. All five switch inputs are read, so a cable in the
// wrong header shows up as the wrong name changing.
//
// Serial commands (115200): "scan" repeats the report; "watch [s]" shows Wombat #1 (0x6D) on LED1
// for a press-and-flex hunt (see watchMode); "stop" ends it; "pins [s]" reads WP1/WP0 of every
// Wombat as plain inputs and shows them live on the Z display, for an encoder that never counts.

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <SerialWombat.h>

static const int PIN_SDA = 21, PIN_SCL = 22;   // D21 per the map: Dan moved his SDA wire off D19 on 2026-10-31
static const int PIN_LED1 = 23;
static const int PIN_LEDS[] = {23, 19, 17, 4};   // LED1-4 per the map (LED3 is on the pin marked TX2)

struct Input { const char* name; int pin; bool pullDown; };
static const Input INPUTS[] = {
  {"SW1", 12, false}, {"SW2", 26, false}, {"SW3", 32, false},
  {"SW4", 18, true},  {"ROLL", 16, true},   // SW4 and ROLL switch to 3V3
};
static const int N_IN = sizeof(INPUTS) / sizeof(INPUTS[0]);
static int lastIn[N_IN];

static uint8_t muxAddr = 0;      // 0 = no mux found
static int oledChannel = -1;     // the live screen: the first display found
static bool oledOn[8];
static const char* OLED_NAMES[8] = {"X", "Y", "Z", "MAX", "DAMAGE", "ch5", "ch6", "ch7"};   // pin map v3
static Adafruit_SSD1306 oled(128, 64, &Wire, -1);

struct Wombat { uint8_t addr; SerialWombatChip* chip; SerialWombatQuadEnc* enc23; SerialWombatQuadEnc* enc10; uint16_t last23, last10; };
static Wombat wombats[4];
static int nWombats = 0;

static bool present(uint8_t a) {
  Wire.beginTransmission(a);
  return Wire.endTransmission() == 0;
}

static int probeCode(uint8_t a) {
  Wire.beginTransmission(a);
  return Wire.endTransmission();
}

// "watch [s]": hunt an intermittent Wombat #1 (0x6D). Every 100 ms it probes 0x6D and drives LED1
// from the answer, so Dan can press around the chip and see the result on the board itself:
// solid = answers, off = absent, fast blink = bus stuck (timeout). Changes are printed, and the
// 5 s heartbeat gives the share of probes that answered. 0x6E is printed alongside as the control.
static const uint8_t WATCH_ADDR = 0x6D, WATCH_CTRL = 0x6E;
static bool watchMode = false;
static uint32_t watchUntil = 0, watchUp = 0, watchTotal = 0;
static int watchState = -1;
static uint16_t savedTimeOut = 50;
// Power or data line? The chip counts 1 ms frames from its own reset. After a dropout, a count
// that went DOWN means it restarted, i.e. lost power (VDD/GND); a count that kept climbing means
// it stayed powered and only SDA or SCL broke. Opened with reset=false so we never reset it ourselves.
static SerialWombatChip watchChip;
static bool watchChipReady = false, haveFrames = false;
static uint32_t lastFrames = 0, droppedAt = 0;

static void muxSelect(int ch) {
  if (!muxAddr) return;
  Wire.beginTransmission(muxAddr);
  Wire.write(ch < 0 ? 0 : (1 << ch));
  Wire.endTransmission();
}

// A display that isn't the live one shows its header's name, so one in the wrong header says so.
// Leaves the mux on ch; the caller releases it.
static void drawName(int ch) {
  muxSelect(ch);
  oled.clearDisplay(); oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(3); oled.setCursor(0, 8); oled.print(OLED_NAMES[ch]);
  oled.setTextSize(1); oled.setCursor(0, 48); oled.printf("mux ch%d", ch);
  oled.display();
}

// Read SDA/SCL as plain GPIO with I2C released. A 2k2 pull-up overpowers the ESP32's ~45k
// internal pull-down, so "1 with pull-down" proves an external pull-up reaches that pin.
static void busLines() {
  Wire.end();
  pinMode(PIN_SDA, INPUT_PULLDOWN); pinMode(PIN_SCL, INPUT_PULLDOWN); delay(5);
  int sdaPd = digitalRead(PIN_SDA), sclPd = digitalRead(PIN_SCL);
  pinMode(PIN_SDA, INPUT_PULLUP); pinMode(PIN_SCL, INPUT_PULLUP); delay(5);
  int sdaPu = digitalRead(PIN_SDA), sclPu = digitalRead(PIN_SCL);
  // short test: hold one line low, see if the other follows
  pinMode(PIN_SDA, OUTPUT); digitalWrite(PIN_SDA, LOW); delay(2);
  int sclWhenSdaLow = digitalRead(PIN_SCL);
  pinMode(PIN_SDA, INPUT_PULLUP);
  pinMode(PIN_SCL, OUTPUT); digitalWrite(PIN_SCL, LOW); delay(2);
  int sdaWhenSclLow = digitalRead(PIN_SDA);
  pinMode(PIN_SCL, INPUT_PULLUP); delay(2);
  Serial.printf("bus lines: SDA pd=%d pu=%d | SCL pd=%d pu=%d | short: SCL %s when SDA low, SDA %s when SCL low\n",
                sdaPd, sdaPu, sclPd, sclPu, sclWhenSdaLow ? "stays 1" : "FOLLOWS 0", sdaWhenSclLow ? "stays 1" : "FOLLOWS 0");
  if (!sdaPd || !sclPd) Serial.println("  -> no external pull-up reaches the ESP32 on a 0 above: Board B not wired to A on that line, or B has no 3V3");
  if (!sdaPu || !sclPu) Serial.println("  -> a line reads 0 even with pull-up: shorted to GND or held low by a device");
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  Wire.beginTransmission(0x70);
  Serial.printf("  endTransmission(0x70) = %d (0 ok, 2 NACK, 4/5 bus error/timeout)\n", Wire.endTransmission());
}

static void report() {
  Serial.println();
  Serial.println("=== DIAG REPORT ===");
  busLines();
  // An ESP32 reset leaves the mux on its last channel, and muxSelect needs muxAddr, which isn't found
  // yet: release every mux address directly, or a display mid-draw shows up as "main bus" and hides.
  for (uint8_t a = 0x70; a <= 0x77; a++) { Wire.beginTransmission(a); Wire.write(0); Wire.endTransmission(); }
  Serial.print("main bus:");
  int found = 0;
  bool mainBus[128] = {false};
  for (uint8_t a = 1; a < 127; a++) {
    if (present(a)) { mainBus[a] = true; found++; Serial.printf(" 0x%02X", a); }
  }
  Serial.println(found ? "" : " NOTHING (check SDA/SCL, pull-ups, 3V3)");

  muxAddr = 0;
  for (uint8_t a = 0x70; a <= 0x77; a++) if (mainBus[a]) { muxAddr = a; break; }
  Serial.printf("mux: %s", muxAddr ? "" : "NOT FOUND\n");
  if (muxAddr) Serial.printf("0x%02X\n", muxAddr);

  oledChannel = -1;
  for (bool& o : oledOn) o = false;
  if (muxAddr) {
    for (int ch = 0; ch < 8; ch++) {
      muxSelect(ch);
      Serial.printf("  ch%d:", ch);
      int n = 0;
      for (uint8_t a = 1; a < 127; a++) {
        if (mainBus[a]) continue;               // only what this channel adds
        if (present(a)) { n++; Serial.printf(" 0x%02X", a); if (a == 0x3C || a == 0x3D) { oledOn[ch] = true; if (oledChannel < 0) oledChannel = ch; } }
      }
      Serial.println(n ? "" : " -");
    }
    muxSelect(-1);
  }

  nWombats = 0;
  for (uint8_t a = 0x6C; a <= 0x6F && nWombats < 4; a++) {
    if (!mainBus[a]) continue;
    Wombat& w = wombats[nWombats];
    w.addr = a;
    if (!w.chip) { w.chip = new SerialWombatChip(); w.enc23 = new SerialWombatQuadEnc(*w.chip); w.enc10 = new SerialWombatQuadEnc(*w.chip); }
    w.chip->begin(Wire, a, true);
    delay(300);
    char* v = w.chip->readVersion();
    Serial.printf("wombat 0x%02X: version '%s', supply %u mV\n", a, v ? v : "?", w.chip->readSupplyVoltage_mV());
    w.enc23->begin(2, 3, 2, true, QE_ONBOTH_POLL);   // X / Y header pair (CLK WP2, DT WP3)
    w.enc10->begin(1, 0, 2, true, QE_ONBOTH_POLL);   // Z / MAX header pair (CLK WP1, DT WP0)
    w.last23 = w.enc23->read();
    w.last10 = w.enc10->read();
    nWombats++;
  }
  if (!nWombats) Serial.println("wombat: NONE at 0x6C-0x6F");

  // Every display found gets started; all but the live one show their header's name, so a display
  // in the wrong header says so on its face.
  for (int ch = 0; ch < 8; ch++) {
    if (!oledOn[ch]) continue;
    muxSelect(ch);
    bool ok = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C) || oled.begin(SSD1306_SWITCHCAPVCC, 0x3D);
    Serial.printf("oled: ch%d = %s, init %s\n", ch, OLED_NAMES[ch], ok ? "OK" : "FAILED");
    if (ok && ch != oledChannel) drawName(ch);
  }
  muxSelect(-1);
  if (oledChannel < 0) Serial.println("oled: NONE found behind the mux");

  Serial.print("inputs:");
  for (int i = 0; i < N_IN; i++) { lastIn[i] = digitalRead(INPUTS[i].pin); Serial.printf(" %s=%d", INPUTS[i].name, lastIn[i]); }
  Serial.println("   (SW1-3 idle 1, SW4/ROLL idle 0)");
  Serial.println("leds: one at a time, LED1 D23 -> LED2 D19 -> LED3 TX2 -> LED4 D4, 0.5 s each (active-low)");
  Serial.println("=== END REPORT ===");
}

// Which pins see an external pull-up (reads 1 against the internal pull-down)? Then try each one
// as SDA with SCL on D22. Finds an SDA wire that landed on the wrong ESP32 pin.
static void probe() {
  static const int PINS[] = {4, 5, 13, 14, 15, 16, 17, 18, 19, 21, 23, 25, 26, 27, 32, 33};
  Wire.end();
  Serial.print("probe: external pull-up on:");
  int cand[16], n = 0;
  for (int p : PINS) {
    if (p == 23 || p == 19 || p == 17 || p == 4) continue;   // the LEDs are being driven
    pinMode(p, INPUT_PULLDOWN); delay(3);
    if (digitalRead(p)) { Serial.printf(" D%d", p); cand[n++] = p; }
  }
  Serial.println(n ? "" : " none");
  for (int i = 0; i < n; i++) {
    Wire.begin(cand[i], PIN_SCL, 100000);
    Serial.printf("  SDA=D%d SCL=D22 scan:", cand[i]);
    int f = 0;
    for (uint8_t a = 1; a < 127; a++) if (present(a)) { f++; Serial.printf(" 0x%02X", a); }
    Serial.println(f ? "" : " nothing");
    Wire.end();
  }
  for (int i = 0; i < N_IN; i++) pinMode(INPUTS[i].pin, INPUTS[i].pullDown ? INPUT_PULLDOWN : INPUT_PULLUP);
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
}

// "pins [s]": the encoder decoder is bypassed. WP1 (CLK) and WP0 (DT) of every Wombat become
// plain pulled-up inputs, read every 10 ms, and every change is printed and counted. #1's pair is
// Z, #2's is MAX (a known-good control). Turn slowly: a redraw takes ~90 ms at 100 kHz, and an
// edge that comes and goes inside one is missed.
static const char* pairName(uint8_t addr) { return addr == 0x6D ? "Z" : addr == 0x6E ? "MAX" : "?"; }

static void pinsMode(long secs) {
  int last[4][2]; uint32_t flips[4][2] = {};
  for (int i = 0; i < nWombats; i++)
    for (int p = 0; p < 2; p++) { wombats[i].chip->pinMode(p, INPUT_PULLUP); last[i][p] = wombats[i].chip->digitalRead(p); }
  int screen = oledOn[2] ? 2 : oledChannel;       // the Z display, so the answer is on the header under test
  Serial.printf("pins: WP1/WP0 as inputs for %ld s on the %s display |", secs, screen >= 0 ? OLED_NAMES[screen] : "(none)");
  for (int i = 0; i < nWombats; i++) Serial.printf(" %s WP1=%d WP0=%d", pairName(wombats[i].addr), last[i][1], last[i][0]);
  Serial.println();
  uint32_t until = millis() + secs * 1000UL, tDraw = 0;
  bool dirty = true;
  while ((int32_t)(millis() - until) < 0) {
    for (int i = 0; i < nWombats; i++)
      for (int p = 0; p < 2; p++) {
        int v = wombats[i].chip->digitalRead(p);
        if (v != last[i][p]) {
          last[i][p] = v; flips[i][p]++; dirty = true;
          Serial.printf("[%lu] %s WP%d -> %d\n", millis(), pairName(wombats[i].addr), p, v);
        }
      }
    if (screen >= 0 && (dirty || millis() - tDraw >= 1000)) {
      dirty = false; tDraw = millis();
      muxSelect(screen);
      oled.clearDisplay(); oled.setTextColor(SSD1306_WHITE);
      oled.setTextSize(1); oled.setCursor(0, 0); oled.printf("PINS  CLK DT  %lus", (until - millis()) / 1000);
      oled.setTextSize(2);
      for (int i = 0; i < nWombats && i < 2; i++) {
        oled.setCursor(0, 14 + i * 18); oled.printf("%-3s %d  %d", pairName(wombats[i].addr), last[i][1], last[i][0]);
      }
      oled.setTextSize(1); oled.setCursor(0, 54);
      for (int i = 0; i < nWombats && i < 2; i++) oled.printf("%s %lu/%lu  ", pairName(wombats[i].addr), flips[i][1], flips[i][0]);
      oled.display();
      muxSelect(-1);
    }
    delay(10);
  }
  Serial.print("pins: done | flips");
  for (int i = 0; i < nWombats; i++) Serial.printf(" %s WP1=%lu WP0=%lu", pairName(wombats[i].addr), flips[i][1], flips[i][0]);
  Serial.println();
  for (int i = 0; i < nWombats; i++) { wombats[i].enc10->begin(1, 0, 2, true, QE_ONBOTH_POLL); wombats[i].last10 = wombats[i].enc10->read(); }
  if (screen >= 0 && screen != oledChannel) { drawName(screen); muxSelect(-1); }
}

static void drawOled() {
  if (oledChannel < 0) return;
  muxSelect(oledChannel);
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.printf("DIAG ch%d  up %lus\n", oledChannel, millis() / 1000);   // the live one
  oled.printf("SW1 %s\n", digitalRead(12) ? "open" : "CLOSED");
  for (int i = 0; i < nWombats; i++)
    oled.printf("W%02X 23:%5u 10:%5u\n", wombats[i].addr, wombats[i].enc23->read(), wombats[i].enc10->read());
  oled.setTextSize(2);
  oled.setCursor(0, 44);
  oled.print(OLED_NAMES[oledChannel]);
  oled.display();
  muxSelect(-1);
}

void setup() {
  Serial.begin(115200);
  delay(300);
  for (int p : PIN_LEDS) { pinMode(p, OUTPUT); digitalWrite(p, HIGH); }   // off
  for (int i = 0; i < N_IN; i++) pinMode(INPUTS[i].pin, INPUTS[i].pullDown ? INPUT_PULLDOWN : INPUT_PULLUP);
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  report();
}

void loop() {
  static uint32_t tLed = 0, tPoll = 0, tOled = 0, tBeat = 0;
  static int step = 3;
  uint32_t now = millis();

  if (watchMode) {
    static uint32_t tW = 0;
    if ((int32_t)(now - watchUntil) >= 0) {
      watchMode = false;
      Wire.setTimeOut(savedTimeOut);
      Serial.printf("[%lu] watch: done\n", now);
    } else if (now - tW >= 100) {
      tW = now;
      int c = probeCode(WATCH_ADDR);
      int s = c == 0 ? 1 : (c >= 4 ? 2 : 0);    // 1 answers, 0 absent (NACK), 2 bus stuck (error/timeout)
      watchTotal++;
      if (s == 1) {
        watchUp++;
        if (!watchChipReady) { watchChip.begin(Wire, WATCH_ADDR, false); watchChipReady = true; }
        uint32_t f = watchChip.readFramesExecuted();
        if (watchState != 1 && haveFrames)
          Serial.printf("[%lu] verdict: back after %lu ms, frames %lu -> %lu: %s\n", now, now - droppedAt, lastFrames, f,
                        f < lastFrames ? "RESTARTED, so it LOST POWER (VDD or GND link)"
                                       : "KEPT RUNNING, so power held and a DATA line broke (SDA or SCL)");
        lastFrames = f; haveFrames = true;
      } else if (watchState == 1) {
        droppedAt = now;
      }
      if (s != watchState) {
        Serial.printf("[%lu] watch: 0x%02X %s (code %d) | 0x%02X %s\n", now, WATCH_ADDR,
                      s == 1 ? "ANSWERS" : s == 2 ? "BUS STUCK" : "absent", c, WATCH_CTRL, present(WATCH_CTRL) ? "answers" : "absent");
        watchState = s;
      }
    }
    if (watchMode) digitalWrite(PIN_LED1, (watchState == 1 || (watchState == 2 && (now / 100) % 2)) ? LOW : HIGH);
  }

  if (!watchMode && now - tLed >= 500) { tLed = now; step = (step + 1) % 4;
    for (int i = 0; i < 4; i++) digitalWrite(PIN_LEDS[i], i == step ? LOW : HIGH); }
  if (watchMode) for (int i = 1; i < 4; i++) digitalWrite(PIN_LEDS[i], HIGH);   // LED1 alone carries the watch

  if (now - tPoll >= 20) {
    tPoll = now;
    for (int i = 0; i < N_IN; i++) {
      int v = digitalRead(INPUTS[i].pin);
      if (v != lastIn[i]) { lastIn[i] = v; Serial.printf("[%lu] %s -> %d\n", now, INPUTS[i].name, v); }
    }
  }

  static uint32_t tEnc = 0;
  if (!watchMode && now - tEnc >= 100) {
    tEnc = now;
    for (int i = 0; i < nWombats; i++) {
      Wombat& w = wombats[i];
      uint16_t a = w.enc23->read(), b = w.enc10->read();
      if (a != w.last23) { Serial.printf("[%lu] wombat 0x%02X WP2/WP3 count %u (%+d)\n", now, w.addr, a, (int16_t)(a - w.last23)); w.last23 = a; }
      if (b != w.last10) { Serial.printf("[%lu] wombat 0x%02X WP1/WP0 count %u (%+d)\n", now, w.addr, b, (int16_t)(b - w.last10)); w.last10 = b; }
    }
  }

  if (!watchMode && now - tOled >= 250) { tOled = now; drawOled(); }
  if (now - tBeat >= 5000) {
    tBeat = now;
    Serial.printf("[%lu] alive", now);
    if (watchMode) {
      Serial.printf(" | watch: 0x%02X answered %lu/%lu probes in the last 5 s | its frames %lu\n", WATCH_ADDR, watchUp, watchTotal, lastFrames);
      watchUp = watchTotal = 0;
      return;
    }
    for (int i = 0; i < nWombats; i++)
      Serial.printf(" | wombat 0x%02X WP2/WP3=%u WP1/WP0=%u", wombats[i].addr, wombats[i].enc23->read(), wombats[i].enc10->read());
    Serial.println();
  }

  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd == "scan") report();
    if (cmd == "probe") probe();
    if (cmd.startsWith("watch")) {
      long secs = cmd.length() > 5 ? cmd.substring(5).toInt() : 0;
      if (secs <= 0) secs = 600;
      savedTimeOut = Wire.getTimeOut();
      Wire.setTimeOut(50);                         // a stuck bus costs 50 ms per probe, not a second
      watchMode = true; watchState = -1; watchUp = watchTotal = 0;
      watchUntil = millis() + secs * 1000UL;
      Serial.printf("watch: LED1 shows 0x%02X for %ld s (solid = answers, off = absent, fast blink = bus stuck)\n", WATCH_ADDR, secs);
    }
    if (cmd == "stop") watchUntil = millis();
    if (cmd.startsWith("pins")) {
      long secs = cmd.length() > 4 ? cmd.substring(4).toInt() : 0;
      pinsMode(secs > 0 ? secs : 60);
    }
    if (cmd == "ident") {                          // toggle WP1 of every Wombat found, 1 Hz for 60 s: meter which chip blinks
      for (int i = 0; i < nWombats; i++) wombats[i].chip->pinMode(1, OUTPUT);
      for (int k = 0; k < 60; k++) {
        for (int i = 0; i < nWombats; i++) wombats[i].chip->digitalWrite(1, k & 1 ? HIGH : LOW);
        Serial.printf("ident: WP1 %s\n", k & 1 ? "HIGH" : "LOW");
        delay(1000);
      }
      for (int i = 0; i < nWombats; i++) wombats[i].enc10->begin(1, 0, 2, true, QE_ONBOTH_POLL);
      Serial.println("ident: done");
    }
  }
}
