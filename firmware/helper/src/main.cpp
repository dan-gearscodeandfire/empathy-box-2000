// DM damage box player unit ("voluntary-helper"): test firmware.
//
// Takes one command per line and answers with one JSON line, over either of two links:
//   - ESP-NOW from the master (firmware/master). The unit runs on its own battery with no
//     cable to anything, which is the only way it may be worn.
//   - USB serial at 115200 baud. BENCH USE ONLY: a resistor on the jack, never pads on a
//     person while USB is connected.
//
// Pins follow pcb/design.py. The output stage is OFF whenever GATE is high (R4 pulls it high
// with the ESP32 in reset), and the 50 V boost is off whenever EN_HV is low (R42 pulls it low).
#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include <stdarg.h>

static const int PIN_DAC = 25;    // sets the pulse current
static const int PIN_GATE = 27;   // LOW = output on
static const int PIN_EN_HV = 32;  // HIGH = 50 V boost running
static const int PIN_LED = 33;    // lit while the master's heartbeat is being heard
static const int PIN_VBAT = 34;   // battery through 100k / 33k
static const int PIN_SENSE = 35;  // optional jumper wire from the SENSE test pad (TP2)

static const uint8_t ESPNOW_CHANNEL = 11;  // must match firmware/master

// DAC full scale 3.3 V, divided 10k / 3.3k, across the 10 ohm sense resistor
static const float MA_PER_COUNT = 3300.0f / 255.0f * (3.3f / 13.3f) / 10.0f;
static const float SENSE_OHMS = 10.0f;
static const float VBAT_DIVIDER = 133.0f / 33.0f;

static const uint32_t MAX_WIDTH_US = 1000;
static const uint32_t MAX_HZ = 1000;  // 100 until 2026-11-03, 200 until 2026-11-04: more pulses per hit, narrower
// a burst may keep the output on at most this share of the time: 1000 us at 200 Hz, the strongest train felt
// before 2026-11-04, so a faster rate buys more pulses only with narrower ones (500 us at 400 Hz, 200 us at 1 kHz)
static const uint32_t MAX_DUTY_PCT = 20;
static const uint32_t MAX_BURST = 2000;
static const float MAX_MA = 82.0f;
static const uint32_t DEADMAN_MS = 60000;   // armed with no command for this long = everything off
static const uint32_t LINK_LOST_MS = 3000;  // armed by radio and no heartbeat for this long = everything off
// disarmed, no heartbeat and no command for this long = deep sleep until the slide switch is cycled
// (v0.2 has no wake button). Saves a pack that was left switched on after the session.
static const uint32_t IDLE_SLEEP_MS = 10UL * 60 * 1000;
static const uint32_t CPU_MHZ = 80;  // lowest clock the radio runs at; the helper's work is tiny

struct RadioMsg {
  uint8_t mac[6];
  char text[251];
};
static QueueHandle_t radioQueue;
static volatile uint32_t lastHeartbeatMs = 0;
static volatile bool heardMaster = false;

static portMUX_TYPE pulseMux = portMUX_INITIALIZER_UNLOCKED;

static bool armed = false;
static bool armedByRadio = false;
static bool hvOn = false;
static uint8_t dacCount = 0;
static uint32_t lastCommandMs = 0;
static uint32_t lastLocalMs = 0;  // last command of any kind, radio or serial (heartbeats are tracked apart)
static const char *offWhy = "boot";  // what last turned everything off: boot, stop, link or deadman

// survives a brownout or software reset (not a power cycle), so status can show a reboot happened
RTC_NOINIT_ATTR static uint32_t bootMagic;
RTC_NOINIT_ATTR static uint32_t bootCount;

static uint32_t burstLeft = 0;
static uint32_t burstPeriodUs = 0;
static uint32_t burstWidthUs = 0;
static uint32_t burstNextUs = 0;

// where the reply to the command being handled goes
static bool replyByRadio = false;
static uint8_t replyMac[6];

static void ensurePeer(const uint8_t *mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = 0;  // current channel
  peer.ifidx = WIFI_IF_STA;
  esp_now_add_peer(&peer);
}

static void emit(const char *fmt, ...) {
  char buf[250];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  if (replyByRadio) {
    ensurePeer(replyMac);
    esp_now_send(replyMac, (const uint8_t *)buf, strlen(buf));
  } else {
    Serial.println(buf);
  }
}

static void setDac(uint8_t count) {
  dacCount = count;
  if (count == 0) {
    // the DAC cannot reach 0 V, so park the pin as a plain low output instead
    dacDisable(PIN_DAC);
    pinMode(PIN_DAC, OUTPUT);
    digitalWrite(PIN_DAC, LOW);
  } else {
    dacWrite(PIN_DAC, count);
  }
}

// Switching the boost straight on browns out the ESP32 (seen 2026-10-21: the 50 V caps charging
// from 0 sag the battery rail under the 5 V regulator). So charge them in short enable bursts that
// grow from HV_RAMP_FIRST_US to the full period, about HV_RAMP_STEPS * HV_RAMP_PERIOD_US in all.
static const uint32_t HV_RAMP_STEPS = 100;
static const uint32_t HV_RAMP_PERIOD_US = 1500;
static const uint32_t HV_RAMP_FIRST_US = 20;

static void setHv(bool on) {
  if (on && !hvOn) {
    for (uint32_t i = 0; i < HV_RAMP_STEPS; i++) {
      uint32_t onUs = HV_RAMP_FIRST_US + (HV_RAMP_PERIOD_US - HV_RAMP_FIRST_US) * i / HV_RAMP_STEPS;
      digitalWrite(PIN_EN_HV, HIGH);
      delayMicroseconds(onUs);
      digitalWrite(PIN_EN_HV, LOW);
      delayMicroseconds(HV_RAMP_PERIOD_US - onUs);
    }
  }
  hvOn = on;
  digitalWrite(PIN_EN_HV, on ? HIGH : LOW);
}

static void allOff(const char *why) {
  offWhy = why;
  digitalWrite(PIN_GATE, HIGH);
  burstLeft = 0;
  setHv(false);
  setDac(0);
  armed = false;
  armedByRadio = false;
}

// Everything off, then deep sleep with no wake source: only a power cycle (or EN) restarts it.
// In deep sleep the pins float like in reset, so R4 holds GATE high and R42 holds EN_HV low.
static void sleepUntilPowerCycle() {
  allOff("sleep");
  digitalWrite(PIN_LED, LOW);
  Serial.println("{\"event\":\"idle sleep\",\"armed\":false}");
  Serial.flush();
  esp_now_deinit();
  esp_wifi_stop();
  esp_deep_sleep_start();
}

static void firePulse(uint32_t widthUs) {
  portENTER_CRITICAL(&pulseMux);
  digitalWrite(PIN_GATE, LOW);
  delayMicroseconds(widthUs);
  digitalWrite(PIN_GATE, HIGH);
  portEXIT_CRITICAL(&pulseMux);
}

static float readVbat() {
  uint32_t sum = 0;
  for (int i = 0; i < 16; i++) sum += analogReadMilliVolts(PIN_VBAT);
  return sum / 16.0f * VBAT_DIVIDER / 1000.0f;
}

static void fail(const char *why) { emit("{\"ok\":false,\"err\":\"%s\"}", why); }

static void emitStatus() {
  emit("{\"ok\":true,\"armed\":%s,\"hv\":%s,\"dac\":%u,\"ma\":%.1f,\"vbat\":%.2f,\"burst_left\":%u,"
       "\"off\":\"%s\",\"boots\":%u,\"reset\":%d,\"up_s\":%u,\"mhz\":%u}",
       armed ? "true" : "false", hvOn ? "true" : "false", dacCount, dacCount * MA_PER_COUNT, readVbat(),
       burstLeft, offWhy, bootCount, (int)esp_reset_reason(), millis() / 1000, getCpuFrequencyMhz());
}

static bool widthOk(uint32_t w) { return w >= 20 && w <= MAX_WIDTH_US; }

static void handle(char *line) {
  unsigned a = 0, b = 0, c = 0;
  float f = 0;

  lastLocalMs = millis();  // any command, status included, keeps the unit awake

  // id and status are what a console polls with, so they must not hold the deadman off
  if (!strcmp(line, "id")) {
    emit("{\"ok\":true,\"fw\":\"dmbox-helper\",\"ver\":6,\"mac\":\"%s\"}", WiFi.macAddress().c_str());
    return;
  }
  if (!strcmp(line, "status")) {
    emitStatus();
    return;
  }
  lastCommandMs = millis();

  if (!strcmp(line, "arm")) {
    armed = true;
    armedByRadio = replyByRadio;
    emitStatus();
  } else if (!strcmp(line, "stop")) {
    allOff("stop");
    emitStatus();
  } else if (!strcmp(line, "vbat")) {
    emit("{\"ok\":true,\"vbat\":%.2f}", readVbat());
  } else if (sscanf(line, "adc %u", &a) == 1) {
    if (a != 34 && a != 35 && a != 36 && a != 39) return fail("adc pin must be 34, 35, 36 or 39");
    emit("{\"ok\":true,\"pin\":%u,\"mv\":%u}", a, analogReadMilliVolts(a));
  } else if (sscanf(line, "hv %u", &a) == 1) {
    if (a && !armed) return fail("not armed");
    setHv(a != 0);
    emitStatus();
  } else if (sscanf(line, "dac %u", &a) == 1) {
    if (a > 255) return fail("dac is 0 to 255");
    if (a && !armed) return fail("not armed");
    setDac(a);
    emitStatus();
  } else if (sscanf(line, "ma %f", &f) == 1) {
    if (f < 0 || f > MAX_MA) return fail("ma is 0 to 82");
    if (f > 0 && !armed) return fail("not armed");
    setDac((uint8_t)lroundf(f / MA_PER_COUNT));
    emitStatus();
  } else if (sscanf(line, "pulse %u", &a) == 1) {
    if (!armed) return fail("not armed");
    if (!widthOk(a)) return fail("width is 20 to 1000 us");
    firePulse(a);
    emit("{\"ok\":true,\"width_us\":%u}", a);
  } else if (sscanf(line, "burst %u %u %u", &a, &b, &c) == 3) {
    if (!armed) return fail("not armed");
    if (a < 1 || a > MAX_BURST) return fail("count is 1 to 2000");
    if (b < 1 || b > MAX_HZ) return fail("rate is 1 to 1000 Hz");
    if (!widthOk(c)) return fail("width is 20 to 1000 us");
    if ((uint64_t)c * b > MAX_DUTY_PCT * 10000ULL) return fail("width x rate is over 20% on time");
    burstLeft = a;
    burstPeriodUs = 1000000UL / b;
    burstWidthUs = c;
    burstNextUs = micros();
    emit("{\"ok\":true,\"count\":%u,\"hz\":%u,\"width_us\":%u}", a, b, c);
  } else if (sscanf(line, "sense %u", &a) == 1) {
    // one pulse, sampling the SENSE jumper on D35 while the output is on
    if (!armed) return fail("not armed");
    if (a < 300 || a > MAX_WIDTH_US) return fail("sense width is 300 to 1000 us");
    uint32_t mv[16];
    int n = 0;
    uint32_t t0 = micros();
    digitalWrite(PIN_GATE, LOW);
    delayMicroseconds(100);  // let the current loop settle before the first sample
    while (n < 16 && micros() - t0 < a) mv[n++] = analogReadMilliVolts(PIN_SENSE);
    digitalWrite(PIN_GATE, HIGH);
    uint32_t actual = micros() - t0;
    uint32_t sum = 0;
    for (int i = 0; i < n; i++) sum += mv[i];
    float mean = n ? (float)sum / n : 0;
    char samples[100] = "";
    size_t used = 0;
    for (int i = 0; i < n && used < sizeof(samples) - 6; i++)
      used += snprintf(samples + used, sizeof(samples) - used, i ? ",%u" : "%u", mv[i]);
    emit("{\"ok\":true,\"width_us\":%u,\"set_ma\":%.1f,\"sense_mv\":%.0f,\"sense_ma\":%.1f,\"samples\":[%s]}",
         actual, dacCount * MA_PER_COUNT, mean, mean / SENSE_OHMS, samples);
  } else {
    fail("unknown command");
  }
}

// runs in the Wi-Fi task: only note the heartbeat or queue the text for loop()
static void onRadio(const uint8_t *mac, const uint8_t *data, int len) {
  if (len == 2 && data[0] == 'h' && data[1] == 'b') {
    lastHeartbeatMs = millis();
    heardMaster = true;
    return;
  }
  RadioMsg msg;
  memcpy(msg.mac, mac, 6);
  size_t n = len < (int)sizeof(msg.text) - 1 ? len : sizeof(msg.text) - 1;
  memcpy(msg.text, data, n);
  msg.text[n] = 0;
  xQueueSend(radioQueue, &msg, 0);
}

void setup() {
  // outputs to their safe levels before anything else
  digitalWrite(PIN_GATE, HIGH);
  pinMode(PIN_GATE, OUTPUT);
  digitalWrite(PIN_EN_HV, LOW);
  pinMode(PIN_EN_HV, OUTPUT);
  setDac(0);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  setCpuFrequencyMhz(CPU_MHZ);

  if (bootMagic != 0xD3B0B0D5) {
    bootMagic = 0xD3B0B0D5;
    bootCount = 0;
  }
  bootCount++;

  Serial.begin(115200);

  radioQueue = xQueueCreate(8, sizeof(RadioMsg));
  WiFi.mode(WIFI_STA);
  esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE);
  bool radioOk = esp_now_init() == ESP_OK;
  if (radioOk) esp_now_register_recv_cb(onRadio);

  Serial.printf("{\"boot\":\"dmbox-helper\",\"ver\":6,\"mac\":\"%s\",\"radio\":%s}\n", WiFi.macAddress().c_str(),
                radioOk ? "true" : "false");
}

void loop() {
  static char line[64];
  static size_t len = 0;

  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\r') continue;
    if (ch == '\n') {
      line[len] = 0;
      replyByRadio = false;
      if (len) handle(line);
      len = 0;
    } else if (len < sizeof(line) - 1) {
      line[len++] = ch;
    }
  }

  RadioMsg msg;
  while (xQueueReceive(radioQueue, &msg, 0) == pdTRUE) {
    replyByRadio = true;
    memcpy(replyMac, msg.mac, 6);
    handle(msg.text);
  }

  if (burstLeft && (int32_t)(micros() - burstNextUs) >= 0) {
    firePulse(burstWidthUs);
    burstNextUs += burstPeriodUs;
    burstLeft--;
  }

  // read the heartbeat stamp BEFORE millis(): the Wi-Fi task can stamp a newer time between the two reads,
  // and the unsigned subtraction then wraps to ~49 days and looks like a lost link (silent disarm, 2026-10-23)
  uint32_t heartbeatMs = lastHeartbeatMs;
  uint32_t now = millis();
  bool linked = heardMaster && now - heartbeatMs < LINK_LOST_MS;
  digitalWrite(PIN_LED, linked ? HIGH : LOW);

  if (armed && armedByRadio && !linked) {
    allOff("link");
    Serial.println("{\"event\":\"link lost\",\"armed\":false}");
  }
  if (armed && millis() - lastCommandMs > DEADMAN_MS) {
    allOff("deadman");
    emit("{\"event\":\"deadman\",\"armed\":false}");
  }

  // lastLocalMs starts at 0, so with no command at all this counts from boot
  uint32_t sinceHeard = heardMaster ? now - heartbeatMs : now;
  uint32_t sinceLocal = now - lastLocalMs;
  if (!armed && sinceHeard > IDLE_SLEEP_MS && sinceLocal > IDLE_SLEEP_MS) sleepUntilPowerCycle();
}
