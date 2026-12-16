// The DM's panel: the four knobs (X, Y, Z, MAX) and the five displays. See panel.cpp.
#pragma once

void panelBegin();     // start the displays and the encoders, show the defaults
void panelPoll();      // call from loop(): read the knobs, redraw what changed
int panelWombats();    // Wombat chips that answered at boot (2 on a working board)
int panelDisplays();   // displays that started (5 on a working board)
void panelPrint();     // one JSON line with the current values
void panelRoll();      // roll XdY + Z onto DAMAGE (the ROLL button does the same)
