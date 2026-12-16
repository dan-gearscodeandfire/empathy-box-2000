# Sets sweep, 2026-11-04 night (player one, helper v5 on battery, master v4 via console :8790)

| # | time | setting | his words |
|---|---|---|---|
| 15 | 23:39:09 | 82 mA x 1000 us, 1 x 40 @ 200 Hz (196 ms); control = the 11-03 "40 HP" hit | "Not sure, we haven't hit really 40 hp yet" |
| 16 | 23:44:01 | 82 mA x 1000 us, 1 x 100 @ 200 Hz (500 ms) | "that was good" |
| 17 | 23:44:41 | 82 mA x 1000 us, 1 x 150 @ 200 Hz (750 ms) | "better. go more." |
| 18 | 23:45:02 | 82 mA x 1000 us, 1 x 200 @ 200 Hz (1 s) | (not rated; asked "Is it just going longer durations?") |
| 19 | 23:46:30 | 82 mA x 1000 us, 3 x 30 @ 200 Hz, 25 ms gaps (90 pulses, 500 ms; sets sent at 1/179/350 ms) | "Last one felt zestier. Keep going with that." |
| 20 | 23:47:50 | 82 mA x 1000 us, 5 x 16 @ 200 Hz, 20 ms gaps (80 pulses, 480 ms; sets at 1/100/200/300/400 ms) | "good one. we might be platoing unless you have more ideas to push it." |
| 21 | 23:53:25 | 82 mA x 1000 us, 8 x 16 @ 200 Hz, 20 ms gaps (128 pulses, 780 ms; master v5; sets every 100 ms 0-700) | "That was solid. Can you do any higher in a similar amount of time?" |
| 22 | 23:54:34 | 82 mA x 1000 us, 10 x 12 @ 200 Hz, 20 ms gaps (120 pulses, 780 ms; sets every 80 ms 1-720) | "better" (than #21) |

Helper v6 flashed to board #1 at ~23:56 (COM4, verified ver 6; 1001 Hz and >20% on time refused). Master sets now take up to 1000 Hz with the same 20% rule (reflashed ~23:58, verified).
| 23 | 00:00:11 (11-05) | 82 mA x 500 us, 10 x 24 @ 400 Hz, 20 ms gaps (240 pulses, 780 ms; helper v6; sets every 80 ms 0-720) | "Same if not less than last stimuli" (vs #22) |
| 24 | 00:02:29 | 82 mA x 1000 us, 16 x 8 @ 200 Hz, 10 ms gaps (128 pulses, 790 ms; master 20-set cap; sets every 50 ms 0-750) | "that was GOOD. Can  you make it more!" |
| 25 | 00:03:22 | 82 mA x 1000 us, 20 x 8 @ 200 Hz, 10 ms gaps (160 pulses, 990 ms; sets every 50 ms, set 11 at 509) | "That was great" |
| 26 | 00:06:11 | 82 mA x 1000 us, 30 x 8 @ 200 Hz, 10 ms gaps (240 pulses, 1490 ms; master 40-set/2000 ms caps; all 30 sets acked) | "Yes, that was awesome, might be near full hp. How much more can you go?" |
| (skin) | ~00:08 | after #26: checked under the pads | "Skin is totally fine, non-blemished, non-blanching." |
| 27 | 00:07:48 | 82 mA x 1000 us, 40 x 8 @ 200 Hz, 10 ms gaps (320 pulses, 1990 ms; 40/40 sets, steps 45-55 ms) | **40 HP, DECIDED:** "We have now established the signal for 40 hp on a 40 hp character. I do not wish to go higher." |

## Curve, 2026-11-05 (fixed shape: 82 mA x 1000 us, 8 pulses @ 200 Hz per set, 10 ms gaps = one set every 50 ms; only the number of sets varies; blind, shuffled, repeats as controls)

| # | time | sets | pulses / ms | his HP |
|---|---|---|---|---|
| 28 | 00:10:33 | 10 | 80 / 490 | "i dunno, 20?" |
| 29 | 00:11:18 | 3 | 24 / 140 | "1?" |
| 30 | 00:11:32 | 20 | 160 / 990 | "25?" |
| 31 | 00:11:44 | 6 (set 6 ack MISSING: 5 or 6 delivered) | 48 / 290 | "5?" |
| 32 | 00:12:08 | 30 | 240 / 1490 | "35-40?" |
| 33 | 00:12:25 | 15 (acks only for sets 1-7: 7 to 15 delivered, UNKNOWN) | 120 / 740 | "10-15?" |
| 34 | 00:14:16 | 15 (repeat of #33; all 15 acked) | 120 / 740 | "35?" |
| 35 | 00:14:28 | 20 (repeat of #30; 15 of 20 acked) | 160 / 990 | "40?" |
| 36 | 00:14:44 | 10 (repeat of #28; all acked) | 80 / 490 | "10?" |
| 37 | 00:14:59 | 6 (repeat of #31; all 6 acked) | 48 / 290 | "5?" |
| 38 | 00:15:10 | 25 (all acked) | 200 / 1240 | "35-40?" |
| 39 | 00:15:25 | 12 (all acked) | 96 / 590 | "20?" |
| 40 | 00:15:36 | 8 (all acked) | 64 / 390 | "8?" |
| 41 | 00:15:50 | 1 (acked) | 8 / 40 | "1?" |
| 42 | 00:16:01 | 15 (third try; all acked) | 120 / 740 | "35-40?" |
| 43 | 00:16:16 | 20 (third try; all acked) | 160 / 990 | "35?" |
| 44 | 00:16:31 | 10 (third try; all acked) | 80 / 490 | "5?" |
| 45 | 00:16:43 | 13 (all acked) | 104 / 640 | "10?" |
| 46 | 00:16:55 | 12 (repeat; 10 of 12 acked) | 96 / 590 | "20?" |
| 47 | 00:17:06 | 14 (all acked) | 112 / 690 | "15?" |
| 48 | 00:17:22 | 17 (13 of 17 acked) | 136 / 840 | "30?" |
| 49 | 00:17:36 | 16 (9 of 16 acked) | 128 / 790 | "25?" |
| 50 | 00:18:01 | 13 (repeat of #45; all acked) | 104 / 640 | "30-35?" |

Stopped by Dan at ~00:19 ("stop testing"). Helper left disarmed, HV off.

### Fit (24 ratings, ranges as midpoints)
Logistic HP = 40 / (1 + exp(-(sets - 12.5) / 3.4)), RMSE 5.8 HP (= his rating noise, about +/-5 to 6).
Mid-range repeats spread 15 to 25 HP (10 sets: 20/10/5; 13 sets: 10/30-35), so single shots can't sharpen it.

| HP | 1 | 5 | 10 | 15 | 20 | 25 | 30 | 35 | 38 | 40 |
|---|---|---|---|---|---|---|---|---|---|---|
| sets | 1 | 6 | 9 | 11 | 12-13 | 14 | 16 | 19 | 22 | 40 (his decision) |

Top is flat: 20 to 30 sets all rated 35-40. Shots with missing helper acks (33, 35, 46, 48, 49) are kept by his rule: "trust if i am entering a number, i felt it."
