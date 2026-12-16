// The four player slots: each toggle and LED belongs to one known helper MAC. See players.cpp.
#pragma once

#include <stdint.h>

static const int PLAYERS = 4;

void playersBegin();                   // switches and LEDs
void playersPoll();                    // call from loop(): drive the LEDs
int playerOf(const uint8_t *mac);      // 0 to 3, or -1 for a unit that isn't in the table
const uint8_t *playerMac(int p);       // nullptr for an empty slot
void playerHeard(int p);               // the unit answered or acked: it is connected
bool playerConnected(int p);
bool playerSwitchOn(int p);
void playersPrint();                   // one JSON line: every slot's MAC, switch and link
int playersTargets(char *out, int size);  // "[1,3]": the connected players whose switch is on
