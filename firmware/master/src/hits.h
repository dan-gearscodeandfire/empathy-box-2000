// A roll's hit on the players: damage / MAX -> a number of sets -> one timed hit per player unit.
#pragma once

int hitSets(int damage, int max);  // 0 (no hit) or 1 to 40 sets, from the 2026-11-05 curve
int hitPlayers(int sets);          // start that hit on every targeted player; returns how many
