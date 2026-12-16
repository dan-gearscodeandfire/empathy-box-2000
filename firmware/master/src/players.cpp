// The four player slots (his call, 2026-11-04): player one is the leftmost toggle (SW1) and LED
// (LED1), and so on. Each slot is one known helper MAC. Only those units get a heartbeat, light
// an LED, or take anything but "id" and "status" from the master, so a stray or new helper can
// never be sent a stimulus. A new helper goes in a slot here, then the master is reflashed.
//
// LEDs (his call, 2026-11-04, replaces 2026-10-25's): OFF = unit not connected, switch off;
// SOLID = connected, switch off; BLINK 2 Hz = connected, switch on (this player gets the roll);
// BLINK 4 Hz = switch on but no unit connected (a roll would miss them).
// Connected = the unit acked a heartbeat or sent anything in the last LINK_MS.
#include "players.h"

#include <Arduino.h>

// PUT YOUR OWN UNITS HERE. Each unit prints its MAC over USB serial at boot. Write 24:6F:28:AA:BB:CC as
// {0x24, 0x6F, 0x28, 0xAA, 0xBB, 0xCC}. All zeros = empty slot, and nothing is ever sent to it.
static const uint8_t MACS[PLAYERS][6] = {
    {0, 0, 0, 0, 0, 0},  // player one
    {0, 0, 0, 0, 0, 0},  // player two
    {0, 0, 0, 0, 0, 0},  // player three
    {0, 0, 0, 0, 0, 0},  // player four
};

// pin map v3: SW1-3 switch to GND (pull-up), SW4 to 3V3 (pull-down); LEDs active-low
static const int PIN_SW[PLAYERS] = {12, 26, 32, 18};
static const bool SW_ON_HIGH[PLAYERS] = {false, false, false, true};
static const int PIN_LED[PLAYERS] = {23, 19, 17, 4};  // LED3 is on the pin marked TX2

static const uint32_t LINK_MS = 3000;  // three missed heartbeats
static const uint32_t BLINK_SELECTED_MS = 250;  // half a 2 Hz period
static const uint32_t BLINK_MISSING_MS = 125;   // half a 4 Hz period

static volatile uint32_t heardMs[PLAYERS];
static volatile bool heardEver[PLAYERS];

static bool empty(int p) {
  static const uint8_t none[6] = {};
  return !memcmp(MACS[p], none, 6);
}

void playersBegin() {
  for (int p = 0; p < PLAYERS; p++) {
    pinMode(PIN_SW[p], SW_ON_HIGH[p] ? INPUT_PULLDOWN : INPUT_PULLUP);
    pinMode(PIN_LED[p], OUTPUT);
    digitalWrite(PIN_LED[p], HIGH);  // off
  }
}

int playerOf(const uint8_t *mac) {
  for (int p = 0; p < PLAYERS; p++)
    if (!empty(p) && !memcmp(MACS[p], mac, 6)) return p;
  return -1;
}

const uint8_t *playerMac(int p) { return empty(p) ? nullptr : MACS[p]; }

// runs in the Wi-Fi task
void playerHeard(int p) {
  heardMs[p] = millis();
  heardEver[p] = true;
}

bool playerConnected(int p) { return heardEver[p] && millis() - heardMs[p] < LINK_MS; }

bool playerSwitchOn(int p) { return digitalRead(PIN_SW[p]) == (SW_ON_HIGH[p] ? HIGH : LOW); }

void playersPoll() {
  uint32_t now = millis();
  for (int p = 0; p < PLAYERS; p++) {
    bool lit = playerConnected(p);
    if (playerSwitchOn(p)) lit = (now / (lit ? BLINK_SELECTED_MS : BLINK_MISSING_MS)) % 2;
    digitalWrite(PIN_LED[p], lit ? LOW : HIGH);
  }
}

void playersPrint() {
  Serial.print("{\"ok\":true,\"players\":[");
  for (int p = 0; p < PLAYERS; p++) {
    const uint8_t *m = playerMac(p);
    char mac[18] = "";
    if (m) snprintf(mac, sizeof(mac), "%02X:%02X:%02X:%02X:%02X:%02X", m[0], m[1], m[2], m[3], m[4], m[5]);
    Serial.printf("%s{\"player\":%d,\"mac\":%s%s%s,\"switch\":%s,\"connected\":%s}", p ? "," : "", p + 1,
                  m ? "\"" : "", m ? mac : "null", m ? "\"" : "", playerSwitchOn(p) ? "true" : "false",
                  playerConnected(p) ? "true" : "false");
  }
  Serial.println("]}");
}

int playersTargets(char *out, int size) {
  int n = 0, used = snprintf(out, size, "[");
  for (int p = 0; p < PLAYERS; p++) {
    if (!playerMac(p) || !playerSwitchOn(p) || !playerConnected(p)) continue;
    used += snprintf(out + used, size - used, n ? ",%d" : "%d", p + 1);
    n++;
  }
  snprintf(out + used, size - used, "]");
  return n;
}
