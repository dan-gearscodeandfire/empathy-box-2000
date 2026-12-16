// The DM's panel: four encoders through two Serial Wombat 4B chips, five SSD1306 displays
// behind the HW-617 mux. Each knob's display shows its value and nothing else, in damage
// XdY + Z order: X dice, Y sides, Z bonus, MAX the party's max hit points. DAMAGE stays blank
// until the ROLL button (or the "roll" command) rolls XdY + Z.
//
// MAX is a scale, not a cap (his rule, 2026-11-01): DAMAGE shows the whole roll, and the
// stimulus share is damage / MAX, at most 1, so a kobold's spear barely registers on a 10th
// level party and hits a 1st level one hard. The share becomes a number of sets (hitSets below),
// and ROLL hits every player whose switch is on (hitPlayers, main.cpp).
//
// Protoboard wiring (pin map v3): both Wombats on the main bus, #1 = 0x6D (X on WP2/WP3,
// Z on WP1/WP0), #2 = 0x6E (Y on WP2/WP3, MAX on WP1/WP0). The JLC board puts #1 behind mux
// channel 5 and #2 behind channel 6, at any address 0x6C-0x6F (2026-11-08 bring-up: 0x6F and
// 0x6C). panelBegin looks on the main bus first, then behind the chip's channel, so one firmware
// runs both boards.
#include "panel.h"
#include "hits.h"
#include "players.h"

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <SerialWombat.h>

static const int PIN_SDA = 21, PIN_SCL = 22;
static const uint8_t MUX = 0x70, OLED = 0x3C;
static const int CH_DAMAGE = 4;
static const int PIN_ROLL = 16;  // RX2; the button switches it to 3V3, so it idles low

// Clockwise counted DOWN on all four knobs at the bench (2026-11-01), so the count is flipped.
// QE_ONBOTH_POLL counts both edges of CLK: two counts per click.
static const int DIRECTION = -1;
static const int COUNTS_PER_CLICK = 2;

// Y steps through the D&D dice (his call, 2026-11-01); the others count in ones.
static const int DICE[] = {4, 6, 8, 10, 12, 20};

struct Knob {
  const char *name;
  uint8_t wombat, clk, dt, channel;
  int pos, lo, hi;      // the value, or with choices, an index into them
  const int *choices;
  SerialWombatQuadEnc *enc;
  uint16_t last;
  int partial;  // counts toward the next click
  bool dirty;
};
static Knob knobs[] = {
    {"x", 0x6D, 2, 3, 0, 1, 1, 99},
    {"y", 0x6E, 2, 3, 1, 1, 0, 5, DICE},  // d6
    {"z", 0x6D, 1, 0, 2, 0, -10, 10},  // his range, 2026-11-02
    {"max", 0x6E, 1, 0, 3, 10, 1, 999},
};

static int value(const Knob &k) { return k.choices ? k.choices[k.pos] : k.pos; }

static SerialWombatChip wombat1, wombat2;
static int wombatsFound = 0;
static const int WOMBAT_CH[2] = {5, 6};  // JLC board: #1 behind ch5, #2 behind ch6
static int wombatCh[2] = {-1, -1};       // where each chip was found: -1 = main bus
static Adafruit_SSD1306 oled(128, 64, &Wire, -1);
static bool oledOk[CH_DAMAGE + 1];

static bool present(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

static void mux(int ch) {
  Wire.beginTransmission(MUX);
  Wire.write(ch < 0 ? 0 : 1 << ch);
  Wire.endTransmission();
}

// The text centred, size 5 (30 x 40 px a character): four characters fit, and the largest
// roll, 99d20 + 999 = 2979, is four.
static void show(int ch, const char *text) {
  if (!oledOk[ch]) return;
  mux(ch);
  oled.clearDisplay();
  if (text[0]) {
    int16_t x, y;
    uint16_t w, h;
    oled.setTextSize(5);
    oled.setTextColor(SSD1306_WHITE);
    oled.getTextBounds(text, 0, 0, &x, &y, &w, &h);
    oled.setCursor((128 - (int)w) / 2 - x, (64 - (int)h) / 2 - y);
    oled.print(text);
  }
  oled.display();
  mux(-1);
}

void panelBegin() {
  pinMode(PIN_ROLL, INPUT_PULLDOWN);
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  // An ESP32 reset leaves the mux on its last channel: release every mux address first, or a
  // display caught mid-draw sits on the main bus.
  for (uint8_t a = 0x70; a <= 0x77; a++) {
    Wire.beginTransmission(a);
    Wire.write(0);
    Wire.endTransmission();
  }
  for (int ch = 0; ch <= CH_DAMAGE; ch++) {
    mux(ch);
    oledOk[ch] = present(OLED) && oled.begin(SSD1306_SWITCHCAPVCC, OLED, false, false);
  }
  mux(-1);

  SerialWombatChip *chips[] = {&wombat1, &wombat2};
  const uint8_t addrs[] = {0x6D, 0x6E};
  bool found[2] = {false, false};
  for (int i = 0; i < 2; i++) {
    uint8_t addr = 0;
    if (present(addrs[i])) {
      addr = addrs[i];
    } else {
      mux(WOMBAT_CH[i]);
      for (uint8_t a = 0x6C; a <= 0x6F && !addr; a++)
        if (present(a)) addr = a;
      if (addr) wombatCh[i] = WOMBAT_CH[i];
    }
    if (addr) {
      chips[i]->begin(Wire, addr, true);  // resets the chip: the counts start from scratch
      found[i] = true;
      wombatsFound++;
    }
    mux(-1);
  }
  delay(300);
  for (Knob &k : knobs) {
    int i = k.wombat == 0x6D ? 0 : 1;
    if (found[i]) {
      mux(wombatCh[i]);
      k.enc = new SerialWombatQuadEnc(*chips[i]);
      k.enc->begin(k.clk, k.dt, 2, true, QE_ONBOTH_POLL);
      k.last = k.enc->read();
      mux(-1);
    }
    k.dirty = true;
  }
  show(CH_DAMAGE, "");
}

// XdY + Z from the hardware RNG (true random while the radio is on). Never below 0: a big
// negative bonus doesn't heal. One "event" line, which the bench GUI logs instead of taking it
// as a command's reply. "targets" = the players this roll hits (switch on and connected).
void panelRoll() {
  int x = value(knobs[0]), y = value(knobs[1]), z = value(knobs[2]), max = value(knobs[3]);
  int damage = z;
  for (int i = 0; i < x; i++) damage += 1 + esp_random() % y;
  if (damage < 0) damage = 0;
  float share = damage >= max ? 1.0f : (float)damage / max;
  char text[8];
  snprintf(text, sizeof(text), "%d", damage);
  show(CH_DAMAGE, text);
  char targets[16];
  playersTargets(targets, sizeof(targets));
  int sets = hitSets(damage, max);
  Serial.printf("{\"event\":\"roll\",\"x\":%d,\"y\":%d,\"z\":%d,\"damage\":%d,\"max\":%d,\"share\":%.2f,\"sets\":%d,\"targets\":%s}\n",
                x, y, z, damage, max, share, sets, targets);
  hitPlayers(sets);
}

// damage / MAX -> sets, his rule (2026-11-05): 20 of 40 feels like 5 of 10. The share is a felt-HP
// target on his 40 HP scale, run backwards through the curve he rated that night,
// HP = 40 / (1 + e^-((sets - 12.5) / 3.4)), rescaled so 0 sets = 0 HP and 40 sets = 40 HP exactly.
// 0 damage = no hit; any hit is at least 1 set; damage at or over MAX = all 40 (1990 ms).
int hitSets(int damage, int max) {
  if (damage <= 0 || max <= 0) return 0;
  if (damage >= max) return 40;
  const float S0 = 12.5f, K = 3.4f;
  float lo = 40.0f / (1.0f + expf(S0 / K)), hi = 40.0f / (1.0f + expf(-(40.0f - S0) / K));
  float target = lo + (float)damage / max * (hi - lo);
  int sets = (int)lroundf(S0 - K * logf(40.0f / target - 1.0f));
  return sets < 1 ? 1 : sets > 40 ? 40 : sets;
}

void panelPoll() {
  static uint32_t lastMs = 0, rollMs = 0;
  static bool rollDown = false;
  if (millis() - lastMs < 20) return;
  lastMs = millis();

  // one roll per press: a new press counts only after 50 ms of the button reading released
  bool down = digitalRead(PIN_ROLL);
  if (down && !rollDown && millis() - rollMs > 50) panelRoll();
  if (down) rollMs = millis();
  rollDown = down;

  for (Knob &k : knobs) {
    if (!k.enc) continue;
    int w = k.wombat == 0x6D ? 0 : 1;
    if (wombatCh[w] >= 0) mux(wombatCh[w]);
    uint16_t now = k.enc->read();
    if (wombatCh[w] >= 0) mux(-1);
    k.partial += DIRECTION * (int16_t)(now - k.last);  // int16_t: the count wraps at 65535
    k.last = now;
    // One step per click. Clamped at the ends, so turning back responds at once.
    int was = k.pos;
    for (; k.partial >= COUNTS_PER_CLICK; k.partial -= COUNTS_PER_CLICK)
      if (k.pos < k.hi) k.pos++;
    for (; k.partial <= -COUNTS_PER_CLICK; k.partial += COUNTS_PER_CLICK)
      if (k.pos > k.lo) k.pos--;
    if (k.pos != was) k.dirty = true;
  }

  for (Knob &k : knobs) {
    if (!k.dirty) continue;
    k.dirty = false;
    char text[8];
    snprintf(text, sizeof(text), "%d", value(k));
    show(k.channel, text);
  }
}

int panelWombats() { return wombatsFound; }

int panelDisplays() {
  int n = 0;
  for (bool ok : oledOk) n += ok;
  return n;
}

void panelPrint() {
  Serial.printf("{\"ok\":true,\"x\":%d,\"y\":%d,\"z\":%d,\"max\":%d}\n", value(knobs[0]), value(knobs[1]),
                value(knobs[2]), value(knobs[3]));
}
