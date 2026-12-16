import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
# (shot, sets, lo, hi, all sets acked)
R = [(27,40,40,40,1),(28,10,20,20,1),(29,3,1,1,1),(30,20,25,25,1),(31,6,5,5,0),(32,30,35,40,1),(33,15,10,15,0),
     (34,15,35,35,1),(35,20,40,40,0),(36,10,10,10,1),(37,6,5,5,1),(38,25,35,40,1),(39,12,20,20,1),(40,8,8,8,1),
     (41,1,1,1,1),(42,15,35,40,1),(43,20,35,35,1),(44,10,5,5,1),(45,13,10,10,1),(46,12,20,20,0),(47,14,15,15,1),
     (48,17,30,30,0),(49,16,25,25,0),(50,13,30,35,1)]
s0, k = 12.5, 3.4
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
C1, C2 = "#2a78d6", "#eb6834"
fig, ax = plt.subplots(figsize=(11, 6.6), dpi=150)
fig.patch.set_facecolor(SURF); ax.set_facecolor(SURF)
x = np.linspace(0.5, 41, 400); f = 40 / (1 + np.exp(-(x - s0) / k))
ax.fill_between(x, np.clip(f - 5.8, 0, 40), np.clip(f + 5.8, 0, 40), color=C2, alpha=0.12, lw=0, label="±5.8 HP (fit error = rating noise)")
ax.plot(x, f, color=C2, lw=2, label="Fit: HP = 40 / (1 + e^-(sets − 12.5)/3.4)")
# jitter repeats sideways so they don't hide each other
seen = {}
for shot, sx, lo, hi, ok in R:
    n = seen.get(sx, 0); seen[sx] = n + 1
    xx = sx + (n - 0.0) * 0.28
    y = (lo + hi) / 2
    if hi > lo: ax.plot([xx, xx], [lo, hi], color=C1, lw=2, solid_capstyle="round", zorder=3)
    ax.plot(xx, y, "o", ms=8, mfc=C1 if ok else SURF, mec=C1, mew=2, zorder=4)
ax.plot([], [], "o", ms=8, mfc=C1, mec=C1, label="Your rating (bar = a range you gave)")
ax.plot([], [], "o", ms=8, mfc=SURF, mec=C1, mew=2, label="Rating where some sets went unconfirmed")
ax.annotate("40 HP: your decision\n(40 sets, 1990 ms)", (40, 40), (33.5, 30.5), color=INK2, fontsize=10,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=1))
ax.annotate("half damage ≈ 12.5 sets", (12.5, 20), (17.5, 12), color=INK2, fontsize=10,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=1))
ticks = [1, 5, 10, 15, 20, 25, 30, 35, 40]
ax.set_xticks(ticks); ax.set_xticklabels([f"{t}\n{t*50-10} ms" for t in ticks])
ax.set_yticks(range(0, 41, 5)); ax.set_xlim(0, 42); ax.set_ylim(-1, 42)
ax.set_xlabel("Stimulus: number of sets (each set = 8 pulses of 82 mA × 1000 µs at 200 Hz, 10 ms gap)", color=INK2, fontsize=10)
ax.set_ylabel("Felt damage on a 40 HP character (HP)", color=INK2, fontsize=10)
ax.set_title("Empathy Box: felt damage vs. stimulus (Dan's forearm, 24 blind ratings, 2026-11-05)", color=INK, fontsize=13, loc="left", pad=12)
ax.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"): ax.spines[sp].set_color(GRID)
ax.tick_params(colors=INK2, labelsize=9)
leg = ax.legend(loc="lower right", frameon=False, fontsize=9.5, labelcolor=INK2)
fig.tight_layout(); fig.savefig(__file__.replace(".py", ".png"), facecolor=SURF)
print("ok")
