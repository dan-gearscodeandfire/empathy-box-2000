"""Render the DM box (top plate v5 + walls v1 + bottom v1, no trim) from the printed STLs.
Small software renderer: orthographic, z-buffer, flat shading, dark lines on creases and outlines."""
import os, sys
import numpy as np
from PIL import Image

ENC = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
OUT = sys.argv[1]
W, D, T, H = 240.0, 150.0, 6.0, 60.0
SS = 2                      # supersample
PW, PH = 1920 * SS, 1080 * SS
BG = np.array([20, 22, 26], dtype=np.float32) / 255
BLUE = np.array([0.33, 0.55, 0.88], dtype=np.float32)   # the test print was blue PLA


def read_stl(path):
    raw = open(path, "rb").read()
    n = int(np.frombuffer(raw[80:84], "<u4")[0])
    rec = np.frombuffer(raw[84:84 + 50 * n], dtype=[("n", "<f4", 3), ("a", "<f4", 3), ("b", "<f4", 3),
                                                     ("c", "<f4", 3), ("attr", "<u2")])
    return np.stack([rec["a"], rec["b"], rec["c"]], axis=1).astype(np.float64)


top = read_stl(os.path.join(ENC, "dmbox_top_v5.stl"))
top = np.stack([top[..., 0], D - top[..., 1], T - top[..., 2]], axis=-1)   # undo face_down (a 180 deg turn)
walls = read_stl(os.path.join(ENC, "dmbox_walls_v1.stl"))
bottom = read_stl(os.path.join(ENC, "dmbox_bottom_v1.stl"))
bottom[..., 2] -= T


def render(path, parts, elev, azim, margin=0.08, alpha=False):
    tris = np.concatenate(parts)
    e, a = np.radians(elev), np.radians(azim)
    cam = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])     # toward the camera
    right = np.cross([0, 0, 1.0], cam); right /= np.linalg.norm(right)
    up = np.cross(cam, right)
    light = 0.55 * cam + 0.75 * up - 0.45 * right; light /= np.linalg.norm(light)

    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1)
    keep = ln > 1e-9
    tris, n = tris[keep], n[keep] / ln[keep, None]
    flip = (n @ cam) < 0
    n[flip] *= -1                                                                  # two-sided
    x, y, z = tris @ right, tris @ up, tris @ cam
    sc = min(PW * (1 - 2 * margin) / (x.max() - x.min()), PH * (1 - 2 * margin) / (y.max() - y.min()))
    px = (x - (x.max() + x.min()) / 2) * sc + PW / 2
    py = PH / 2 - (y - (y.max() + y.min()) / 2) * sc
    k = 0.30 + 0.70 * np.clip(n @ light, 0, 1)

    zbuf = np.full((PH, PW), -1e18, dtype=np.float64)
    shade = np.zeros((PH, PW), dtype=np.float32)
    nid = np.zeros((PH, PW, 3), dtype=np.float32)
    hit = np.zeros((PH, PW), dtype=bool)
    for i in range(len(tris)):
        x0, x1, x2 = px[i]; y0, y1, y2 = py[i]
        xa, xb = max(int(np.floor(min(x0, x1, x2))), 0), min(int(np.ceil(max(x0, x1, x2))), PW - 1)
        ya, yb = max(int(np.floor(min(y0, y1, y2))), 0), min(int(np.ceil(max(y0, y1, y2))), PH - 1)
        if xa > xb or ya > yb:
            continue
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            continue
        gx = np.arange(xa, xb + 1) + 0.5
        gy = np.arange(ya, yb + 1)[:, None] + 0.5
        w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        w2 = 1 - w0 - w1
        zz = w0 * z[i, 0] + w1 * z[i, 1] + w2 * z[i, 2]
        sub = zbuf[ya:yb + 1, xa:xb + 1]
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (zz > sub)
        if not m.any():
            continue
        sub[m] = zz[m]
        shade[ya:yb + 1, xa:xb + 1][m] = k[i]
        nid[ya:yb + 1, xa:xb + 1][m] = n[i]
        hit[ya:yb + 1, xa:xb + 1][m] = True

    img = np.where(hit[..., None], shade[..., None] * BLUE, BG).astype(np.float32)
    # lines: where the facing direction changes, where depth jumps, and on the silhouette
    zb = np.where(hit, zbuf, zbuf[hit].min() - 50)
    edge = np.zeros((PH, PW), dtype=bool)
    for ax in (0, 1):
        dn = np.abs(np.diff(nid, axis=ax)).sum(axis=2) > 0.25
        dz = np.abs(np.diff(zb, axis=ax)) > 1.2
        dh = np.diff(hit.astype(np.int8), axis=ax) != 0
        ed = dn | dz | dh
        if ax == 0:
            edge[:-1, :] |= ed; edge[1:, :] |= ed
        else:
            edge[:, :-1] |= ed; edge[:, 1:] |= ed
    img[edge] = img[edge] * 0.25 + np.array([0.02, 0.03, 0.05], dtype=np.float32)
    if alpha:                                   # transparent background, cropped to the model
        a = hit.astype(np.float32)
        pre = (img * a[..., None]).reshape(PH // SS, SS, PW // SS, SS, 3).mean(axis=(1, 3))
        al = a.reshape(PH // SS, SS, PW // SS, SS).mean(axis=(1, 3))
        rgb = pre / np.maximum(al[..., None], 1e-6)
        out = (np.clip(np.dstack([rgb, al]), 0, 1) * 255).astype(np.uint8)
        ys, xs = np.where(al > 0)
        m = 8
        out = out[max(ys.min() - m, 0):ys.max() + m + 1, max(xs.min() - m, 0):xs.max() + m + 1]
        Image.fromarray(out, "RGBA").save(path)
        print("wrote", path, out.shape[1], "x", out.shape[0])
        return
    small = img.reshape(PH // SS, SS, PW // SS, SS, 3).mean(axis=(1, 3))
    Image.fromarray((np.clip(small, 0, 1) * 255).astype(np.uint8)).save(path)
    print("wrote", path)


os.makedirs(OUT, exist_ok=True)
asm = [bottom, walls, top + [0, 0, H]]
exp = [bottom + [0, 0, -50], walls, top + [0, 0, H + 60]]
if "--alpha" in sys.argv:
    render(os.path.join(OUT, "dmbox_stl_exploded_alpha.png"), exp, 26, -118, alpha=True)
else:
    render(os.path.join(OUT, "dmbox_stl_assembled_dm_side.png"), asm, 38, -112)
    render(os.path.join(OUT, "dmbox_stl_assembled_top.png"), asm, 62, -90)
    render(os.path.join(OUT, "dmbox_stl_exploded.png"), exp, 26, -118)
