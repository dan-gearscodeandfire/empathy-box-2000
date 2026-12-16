// DM damage box master: USB serial to ESP-NOW bridge.
//
// The PC talks to this board over USB (115200 baud, one command per line). It relays
// commands to the player units ("voluntary-helpers", firmware/helper) by radio and prints
// every reply as "<helper MAC> <JSON>". The helpers stay on battery with no cable to anything.
//
//   mac                 this board's MAC and channel
//   list                ask every helper in range to identify itself
//   to <MAC> <command>  send a helper command to one unit, e.g. to 24:6F:28:AA:BB:CC status;
//                       a unit that isn't a player (players.cpp) takes only id and status
//   player <n> <command> the same, to player n (1 to 4)
//   all <command>       send a helper command to every player's unit
//   players             each player's MAC, switch and link
//   ... sets S COUNT HZ WIDTH GAP_MS  after "to <MAC>" or "player <n>": S bursts of COUNT pulses,
//                       GAP_MS apart, timed here and sent as one "burst" each (players only;
//                       the whole hit at most 2000 ms, his cap 2026-11-05). "stop" cancels it.
//   panel               the knob values: X, Y, Z (damage XdY + Z) and MAX
//   roll                roll XdY + Z onto the DAMAGE display and hit every targeted player, as
//                       the ROLL button does (see "The roll's hit" below)
//   curve <D> <MAX>     the sets a roll of D damage against MAX would send (sends nothing)
//
// The board's own panel (panel.cpp) runs alongside: each knob's display shows its value. It
// prints nothing while the knobs turn, because the bench GUI takes any line that arrives while
// a command is pending as that command's reply.
//
// A heartbeat goes out once a second. Helpers light their link LED while they hear it, and a
// helper that was armed by radio shuts its output off if the heartbeat stops. It goes to every
// player's unit as a unicast (acked and retried by the radio; the ack is what lights that
// player's LED), plus one broadcast so a new unit can find the master: broadcasts are never
// retried, and on 2026-10-23 several in a row went missing, tripping the helper's link-lost
// cutoff (12 silent disarms in 10 minutes).
#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "hits.h"
#include "panel.h"
#include "players.h"

static const uint8_t ESPNOW_CHANNEL = 11;  // must match firmware/helper
static const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static const uint32_t HEARTBEAT_MS = 1000;

struct RadioMsg {
  uint8_t mac[6];
  char text[251];
};
static QueueHandle_t radioQueue;

static void ensurePeer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = 0;  // current channel
  peer.ifidx = WIFI_IF_STA;
  esp_now_add_peer(&peer);
}

static void queueLine(const uint8_t *mac, const char *text) {
  RadioMsg msg;
  memcpy(msg.mac, mac, 6);
  strlcpy(msg.text, text, sizeof(msg.text));
  xQueueSend(radioQueue, &msg, 0);
}

// both callbacks run in the Wi-Fi task: queue the text and let loop() print it. Every reply is
// printed (that's how "list" finds a new unit's MAC), but only a player's counts as its link.
static void onRadio(const uint8_t *mac, const uint8_t *data, int len) {
  int p = playerOf(mac);
  if (p >= 0) playerHeard(p);
  RadioMsg msg;
  memcpy(msg.mac, mac, 6);
  size_t n = len < (int)sizeof(msg.text) - 1 ? len : sizeof(msg.text) - 1;
  memcpy(msg.text, data, n);
  msg.text[n] = 0;
  xQueueSend(radioQueue, &msg, 0);
}

// one entry per send, in send order (the send callbacks come back in that order): 1 = heartbeat
static QueueHandle_t sentKinds;

// "hbstat": per-player heartbeat results (added 2026-11-08 to find player 4 dropping; kept on his call)
static volatile uint32_t dbgOk[PLAYERS], dbgFail[PLAYERS], dbgSendErr[PLAYERS];
static volatile int dbgLastErr[PLAYERS];

static void onSent(const uint8_t *mac, esp_now_send_status_t status) {
  uint8_t heartbeat = 0;
  xQueueReceive(sentKinds, &heartbeat, 0);
  int p = playerOf(mac);
  if (p >= 0 && heartbeat) (status == ESP_NOW_SEND_SUCCESS ? dbgOk : dbgFail)[p]++;
  if (p >= 0 && status == ESP_NOW_SEND_SUCCESS) playerHeard(p);
  if (heartbeat) return;  // a missed heartbeat is not news: the next one is a second away
  if (status != ESP_NOW_SEND_SUCCESS && memcmp(mac, BROADCAST, 6) != 0)
    queueLine(mac, "{\"ok\":false,\"err\":\"not delivered\"}");
}

static bool sendRaw(const uint8_t *mac, const char *text, uint8_t heartbeat) {
  ensurePeer(mac);
  xQueueSend(sentKinds, &heartbeat, 0);
  esp_err_t err = esp_now_send(mac, (const uint8_t *)text, strlen(text));
  if (err == ESP_OK) return true;
  int p = playerOf(mac);
  if (p >= 0) { dbgSendErr[p]++; dbgLastErr[p] = err; }
  xQueueReceive(sentKinds, &heartbeat, 0);  // no callback will come for a send that never started
  return false;
}

static void sendText(const uint8_t *mac, const char *text) {
  if (!sendRaw(mac, text, 0)) Serial.println("{\"ok\":false,\"err\":\"send failed\"}");
}

// One hit made of several bursts with gaps between them. The helper runs one burst per command,
// so the master sends each at its time. Radio latency is the same for every send, so the gaps
// keep their length; a gap under 10 ms could let a late burst cut the one before it short.
static const uint32_t SETS_MAX_MS = 2000;  // 500, then 1500, until 2026-11-05: longer set trains kept feeling stronger
// One train per player, so a roll can hit several players at once.
struct Train {
  bool active;
  int left, done;
  uint32_t nextMs, stepMs, startMs;
  char burst[32];
};
static Train train[PLAYERS];

// nullptr if a hit's numbers are fine, else why not; *totalMs = the hit's length
static const char *setsInvalid(unsigned s, unsigned count, unsigned hz, unsigned width, unsigned gap,
                               uint32_t *totalMs) {
  static char why[64];
  if (s < 1 || s > 40) return "sets is 1 to 40";
  if (count < 1 || hz < 1 || hz > 1000 || width < 20 || width > 1000)
    return "count 1+, rate 1 to 1000 Hz, width 20 to 1000 us";
  // helper v6 rule: the output is on at most 20% of the time
  if ((uint64_t)width * hz > 200000ULL) return "width x rate is over 20% on time";
  if (s > 1 && (gap < 10 || gap > 1000)) return "gap is 10 to 1000 ms";
  *totalMs = s * ((count * 1000UL + hz - 1) / hz) + (s - 1) * gap;
  if (*totalMs > SETS_MAX_MS) {
    snprintf(why, sizeof(why), "hit is %lu ms, the cap is %lu", *totalMs, SETS_MAX_MS);
    return why;
  }
  return nullptr;
}

static void beginSets(int p, unsigned s, unsigned count, unsigned hz, unsigned width, unsigned gap) {
  Train &t = train[p];
  t.active = true;
  t.left = s;
  t.done = 0;
  t.stepMs = (count * 1000UL + hz - 1) / hz + gap;
  t.startMs = t.nextMs = millis();
  snprintf(t.burst, sizeof(t.burst), "burst %u %u %u", count, hz, width);
}

static void startSets(const uint8_t *mac, const char *args) {
  unsigned s, count, hz, width, gap;
  uint32_t totalMs = 0;
  int p = playerOf(mac);
  if (p < 0) return (void)Serial.println("{\"ok\":false,\"err\":\"sets go to a player's unit only\"}");
  if (sscanf(args, "%u %u %u %u %u", &s, &count, &hz, &width, &gap) != 5)
    return (void)Serial.println("{\"ok\":false,\"err\":\"sets S COUNT HZ WIDTH GAP_MS\"}");
  const char *why = setsInvalid(s, count, hz, width, gap, &totalMs);
  if (why) return (void)Serial.printf("{\"ok\":false,\"err\":\"%s\"}\n", why);
  beginSets(p, s, count, hz, width, gap);
  Serial.printf("{\"ok\":true,\"player\":%d,\"sets\":%u,\"count\":%u,\"hz\":%u,\"width_us\":%u,\"gap_ms\":%u,"
                "\"pulses\":%u,\"total_ms\":%lu}\n",
                p + 1, s, count, hz, width, gap, s * count, totalMs);
}

// The roll's hit (2026-11-05). Every set is the shape the curve was rated on: 82 mA x 1000 us,
// 8 pulses at 200 Hz, then a 10 ms gap, so one set every 50 ms, and 40 sets (1990 ms) = 40 HP.
// A hit arms the unit, turns the 50 V rail on, sets the current, waits HIT_SETTLE_MS for the rail
// (the bench always waited 2 s), runs the sets, then always sends "stop" (disarm, rail off).
static const unsigned HIT_COUNT = 8, HIT_HZ = 200, HIT_WIDTH_US = 1000, HIT_GAP_MS = 10;
static const uint32_t HIT_SETTLE_MS = 2000, HIT_TAIL_MS = 300;
static struct {
  bool pending, running;
  int sets;
  uint32_t fireMs, stopMs;
} hit[PLAYERS];

static void stopHit(int p, const char *why) {
  if (!hit[p].pending && !hit[p].running) return;
  hit[p].pending = hit[p].running = false;
  Serial.printf("{\"event\":\"hit stopped\",\"player\":%d,\"why\":\"%s\"}\n", p + 1, why);
}

int hitPlayers(int sets) {
  if (sets < 1) return 0;
  int n = 0;
  for (int p = 0; p < PLAYERS; p++) {
    if (!playerMac(p) || !playerSwitchOn(p) || !playerConnected(p)) continue;
    if (hit[p].pending || hit[p].running || train[p].active) {
      Serial.printf("{\"event\":\"hit skipped\",\"player\":%d,\"why\":\"a hit is already running\"}\n", p + 1);
      continue;
    }
    sendText(playerMac(p), "arm");
    sendText(playerMac(p), "hv 1");
    sendText(playerMac(p), "ma 82");
    hit[p].pending = true;
    hit[p].sets = sets;
    hit[p].fireMs = millis() + HIT_SETTLE_MS;
    Serial.printf("{\"event\":\"hit armed\",\"player\":%d,\"sets\":%d,\"fire_in_ms\":%lu}\n", p + 1, sets, HIT_SETTLE_MS);
    n++;
  }
  return n;
}

static void pollHits() {
  for (int p = 0; p < PLAYERS; p++) {
    if (hit[p].pending && (int32_t)(millis() - hit[p].fireMs) >= 0) {
      uint32_t totalMs = 0;
      setsInvalid(hit[p].sets, HIT_COUNT, HIT_HZ, HIT_WIDTH_US, HIT_GAP_MS, &totalMs);
      beginSets(p, hit[p].sets, HIT_COUNT, HIT_HZ, HIT_WIDTH_US, HIT_GAP_MS);
      hit[p].pending = false;
      hit[p].running = true;
      hit[p].stopMs = millis() + totalMs + HIT_TAIL_MS;
    } else if (hit[p].running && (int32_t)(millis() - hit[p].stopMs) >= 0) {
      hit[p].running = false;
      if (playerMac(p)) sendText(playerMac(p), "stop");
      Serial.printf("{\"event\":\"hit done\",\"player\":%d,\"sets_sent\":%d}\n", p + 1, train[p].done);
    }
  }
}

static void cancelSets(int p, const char *why) {
  stopHit(p, why);
  if (!train[p].active) return;
  train[p].active = false;
  Serial.printf("{\"event\":\"sets stopped\",\"player\":%d,\"why\":\"%s\",\"sent\":%d}\n", p + 1, why, train[p].done);
}

static void pollSets() {
  for (int p = 0; p < PLAYERS; p++) {
    Train &t = train[p];
    if (!t.active || (int32_t)(millis() - t.nextMs) < 0) continue;
    if (!playerConnected(p)) {
      cancelSets(p, "unit not connected");
      sendText(playerMac(p), "stop");
      continue;
    }
    sendText(playerMac(p), t.burst);
    t.done++;
    Serial.printf("{\"event\":\"set\",\"player\":%d,\"n\":%d,\"at_ms\":%lu}\n", p + 1, t.done, millis() - t.startMs);
    t.nextMs += t.stepMs;
    if (--t.left == 0) t.active = false;
  }
}

// a helper command from the PC: sets run here, "stop" also cancels a running set or hit
static void toUnit(const uint8_t *mac, const char *cmd) {
  if (!strncmp(cmd, "sets ", 5)) return startSets(mac, cmd + 5);
  if (!strcmp(cmd, "stop") && playerOf(mac) >= 0) cancelSets(playerOf(mac), "stop");
  sendText(mac, cmd);
}

static void handle(char *line) {
  unsigned m[6];
  int used = 0;

  if (!strcmp(line, "mac")) {
    Serial.printf("{\"ok\":true,\"fw\":\"dmbox-master\",\"ver\":6,\"mac\":\"%s\",\"channel\":%u}\n",
                  WiFi.macAddress().c_str(), ESPNOW_CHANNEL);
  } else if (!strcmp(line, "panel")) {
    panelPrint();
  } else if (!strcmp(line, "roll")) {
    panelRoll();
  } else if (sscanf(line, "curve %d %d", (int *)&m[0], (int *)&m[1]) == 2) {
    int sets = hitSets((int)m[0], (int)m[1]);
    Serial.printf("{\"ok\":true,\"damage\":%d,\"max\":%d,\"sets\":%d,\"ms\":%d}\n", (int)m[0], (int)m[1], sets,
                  sets ? sets * 50 - 10 : 0);
  } else if (!strcmp(line, "hbstat")) {
    for (int p = 0; p < PLAYERS; p++)
      Serial.printf("{\"player\":%d,\"ack_ok\":%u,\"ack_fail\":%u,\"send_err\":%u,\"last_err\":\"0x%x\"}\n", p + 1,
                    dbgOk[p], dbgFail[p], dbgSendErr[p], dbgLastErr[p]);
  } else if (!strcmp(line, "players")) {
    playersPrint();
  } else if (!strcmp(line, "list")) {
    sendText(BROADCAST, "id");
  } else if (!strncmp(line, "all ", 4) && line[4]) {
    // never a broadcast: a unit that isn't a player gets nothing
    if (!strcmp(line + 4, "stop"))
      for (int p = 0; p < PLAYERS; p++) cancelSets(p, "stop");
    for (int p = 0; p < PLAYERS; p++)
      if (playerMac(p)) sendText(playerMac(p), line + 4);
  } else if (sscanf(line, "player %u %n", &m[0], &used) == 1 && used && line[used]) {
    if (m[0] < 1 || m[0] > PLAYERS || !playerMac(m[0] - 1))
      Serial.println("{\"ok\":false,\"err\":\"no unit in that player slot\"}");
    else
      toUnit(playerMac(m[0] - 1), line + used);
  } else if (sscanf(line, "to %x:%x:%x:%x:%x:%x %n", &m[0], &m[1], &m[2], &m[3], &m[4], &m[5], &used) == 6 &&
             used && line[used]) {
    uint8_t mac[6];
    for (int i = 0; i < 6; i++) mac[i] = (uint8_t)m[i];
    if (playerOf(mac) < 0 && strcmp(line + used, "id") && strcmp(line + used, "status"))
      Serial.println("{\"ok\":false,\"err\":\"not a player's unit: id and status only\"}");
    else
      toUnit(mac, line + used);
  } else {
    Serial.println("{\"ok\":false,\"err\":\"master commands: mac, list, players, to <MAC> <command>, "
                   "player <n> <command>, all <command>, panel, roll, curve <D> <MAX>\"}");
  }
}

void setup() {
  Serial.begin(115200);
  panelBegin();
  playersBegin();

  radioQueue = xQueueCreate(16, sizeof(RadioMsg));
  sentKinds = xQueueCreate(32, 1);
  WiFi.mode(WIFI_STA);
  esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);
  bool radioOk = esp_now_init() == ESP_OK;
  if (radioOk) {
    esp_now_register_recv_cb(onRadio);
    esp_now_register_send_cb(onSent);
    ensurePeer(BROADCAST);
  }

  Serial.printf("{\"boot\":\"dmbox-master\",\"ver\":6,\"mac\":\"%s\",\"radio\":%s,\"wombats\":%d,\"displays\":%d}\n",
                WiFi.macAddress().c_str(), radioOk ? "true" : "false", panelWombats(), panelDisplays());
}

void loop() {
  static char line[160];
  static size_t len = 0;
  static uint32_t lastHeartbeatMs = 0;

  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\r') continue;
    if (ch == '\n') {
      line[len] = 0;
      if (len) handle(line);
      len = 0;
    } else if (len < sizeof(line) - 1) {
      line[len++] = ch;
    }
  }

  RadioMsg msg;
  while (xQueueReceive(radioQueue, &msg, 0) == pdTRUE) {
    Serial.printf("%02X:%02X:%02X:%02X:%02X:%02X %s\n", msg.mac[0], msg.mac[1], msg.mac[2], msg.mac[3],
                  msg.mac[4], msg.mac[5], msg.text);
  }

  // One heartbeat per slot, the broadcast then each player, spread over the second. Sent all at
  // once, the retries to units that are switched off filled ESP-NOW's queue and the later players'
  // sends were refused (ESP_ERR_ESPNOW_NO_MEM, 13 of 14 for player 4, 2026-11-08 bring-up).
  static int hbSlot = 0;
  if (millis() - lastHeartbeatMs >= HEARTBEAT_MS / (PLAYERS + 1)) {
    lastHeartbeatMs = millis();
    if (hbSlot == 0) sendRaw(BROADCAST, "hb", 1);
    else if (playerMac(hbSlot - 1)) sendRaw(playerMac(hbSlot - 1), "hb", 1);
    hbSlot = (hbSlot + 1) % (PLAYERS + 1);
  }

  pollHits();
  pollSets();
  panelPoll();
  playersPoll();
}
