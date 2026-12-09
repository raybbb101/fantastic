"""Procedural texture painter for the dandelion assets.

Run with the Blender Python (bpy wheel venv). Writes PNGs into blender/build/tex/.
They are loaded by the Blender build scripts and packed into the .glb files.
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(__file__), "build", "tex")
os.makedirs(OUT, exist_ok=True)
rng = random.Random(7)


def save(img, name):
    path = os.path.join(OUT, name)
    img.save(path)
    return path


def fbm(h, w, octaves=5, seed=0, scale=4.0):
    """Tileless value-noise fBm in [0,1]."""
    r = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        gh, gw = int(scale * 2 ** o) + 2, int(scale * 2 ** o * w / h) + 2
        g = r.random((gh, gw)).astype(np.float32)
        img = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += amp * (np.asarray(img, np.float32) / 255.0)
        tot += amp
        amp *= 0.5
    return acc / tot


# ---------------------------------------------------------------- pappus
def pappus(size=1024, bristles=110):
    ss = 2
    S = size * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    for i in range(bristles):
        a0 = 2 * math.pi * i / bristles + rng.uniform(-0.03, 0.03)
        bend = rng.uniform(-0.12, 0.12)
        rmax = (0.47 + rng.uniform(-0.04, 0.03)) * S
        pts = []
        steps = 40
        for k in range(steps + 1):
            t = k / steps
            r = (0.015 * S) + t * (rmax - 0.015 * S)
            a = a0 + bend * t * t
            pts.append((c + r * math.cos(a), c + r * math.sin(a), t, a))
        # main filament: brighter and thicker near base, fading towards tip
        for k in range(steps):
            x0, y0, t, a = pts[k]
            x1, y1, _, _ = pts[k + 1]
            alpha = int(255 * (0.62 - 0.40 * t ** 1.4))
            w = max(1, int(round((2.0 - 1.2 * t) * ss)))
            col = (228, 225, 214, alpha)
            d.line([(x0, y0), (x1, y1)], fill=col, width=w)
        # fine barbs (the feathery side hairs)
        for k in range(6, steps, 1):
            x0, y0, t, a = pts[k]
            for side in (-1, 1):
                if rng.random() < 0.55:
                    continue
                L = (0.010 + 0.018 * rng.random()) * S * (0.6 + t)
                ab = a + side * rng.uniform(0.35, 0.7)
                x1 = x0 + L * math.cos(ab)
                y1 = y0 + L * math.sin(ab)
                d.line([(x0, y0), (x1, y1)], fill=(235, 233, 225, int(70 * (1 - 0.6 * t))), width=1)
    # bright knot in the middle
    d.ellipse([c - 0.022 * S, c - 0.022 * S, c + 0.022 * S, c + 0.022 * S], fill=(245, 240, 225, 255))
    img = img.resize((size, size), Image.LANCZOS)
    return save(img, "pappus.png")


# ---------------------------------------------------------------- ligule (ray floret)
def ligule(w=256, h=1024):
    ss = 2
    W, H = w * ss, h * ss
    y = np.linspace(0, 1, H)[:, None]  # 0 = base, 1 = tip
    x = np.linspace(0, 1, W)[None, :]
    # colour: warm yellow, orange towards base, paler at very base (tube)
    base = np.array([0.98, 0.62, 0.05])
    mid = np.array([1.0, 0.80, 0.08])
    tip = np.array([1.0, 0.86, 0.18])
    t = y
    col = np.where(t[..., None] < 0.35,
                   base + (mid - base) * (t[..., None] / 0.35),
                   mid + (tip - mid) * ((t[..., None] - 0.35) / 0.65))
    col = np.broadcast_to(col, (H, W, 3)).copy()
    tube = np.clip((0.12 - t) / 0.12, 0, 1)[..., None]
    col = col * (1 - tube) + np.array([0.95, 0.88, 0.55]) * tube
    # longitudinal veins
    veins = 0.5 + 0.5 * np.cos((x * 7.0) * 2 * math.pi)
    col *= (1 - 0.05 * veins[..., None] ** 4)
    n = fbm(H, W, 4, seed=3, scale=3)
    col *= (0.93 + 0.12 * n[..., None])
    col = np.clip(col, 0, 1)
    # alpha: strap with 5 teeth at the tip
    alpha = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(alpha)
    poly = []
    poly.append((0.30 * W, 0))
    poly.append((0.04 * W, 0.18 * H))
    poly.append((0.02 * W, 0.90 * H))
    teeth = 5
    for k in range(teeth):
        xl = 0.02 + 0.96 * k / teeth
        xr = 0.02 + 0.96 * (k + 1) / teeth
        poly.append((xl * W, 0.95 * H))
        poly.append(((xl + xr) / 2 * W, (0.99 + rng.uniform(-0.008, 0.008)) * H))
    poly.append((0.98 * W, 0.95 * H))
    poly.append((0.96 * W, 0.18 * H))
    poly.append((0.70 * W, 0))
    d.polygon(poly, fill=255)
    a = np.asarray(alpha.filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
    rgba = np.dstack([col, a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    img = img.transpose(Image.FLIP_TOP_BOTTOM)  # v=0 at bottom in Blender
    return save(img, "ligule.png")


# ---------------------------------------------------------------- runcinate leaf
def leaf_outline(n_lobes=6, seed=1):
    """Half outline (t along length 0..1, w half-width 0..1) with irregular backward-pointing lobes."""
    r = random.Random(seed)
    pts = [(0.0, 0.04), (0.05, 0.07)]
    edges = list(np.linspace(0.10, 0.70, n_lobes + 1))
    for k in range(1, n_lobes):
        edges[k] += r.uniform(-0.025, 0.025)
    for k in range(n_lobes):
        t0, t1 = edges[k], edges[k + 1]
        env = 0.30 + 0.70 * ((k + 1) / n_lobes) ** 0.8
        sinus_w = (0.13 + 0.10 * env) * r.uniform(0.8, 1.2)
        apex_w = (0.50 + 0.45 * env) * r.uniform(0.8, 1.08)
        back = r.uniform(0.01, 0.035)
        pts.append((t0, sinus_w))
        pts.append((t0 + 0.004, sinus_w + 0.35 * (apex_w - sinus_w)))
        pts.append((t0 - back, apex_w))  # apex points back towards the base
        # long upper edge with a couple of small secondary teeth
        n_sub = r.choice([1, 2, 2, 3])
        for j in range(1, n_sub + 1):
            u = j / (n_sub + 1)
            tt = t0 - back + u * (t1 - 0.02 - (t0 - back))
            ww = apex_w + u * (sinus_w * 1.1 - apex_w)
            pts.append((tt - 0.006, ww + 0.05 * r.uniform(0.5, 1.0)))
            pts.append((tt + 0.006, ww - 0.01))
        pts.append((t1 - 0.02, sinus_w * 1.05))
    # terminal lobe: broad, triangular, lightly toothed
    pts += [(0.72, 0.30), (0.70, 0.92), (0.76, 0.80), (0.78, 0.84), (0.84, 0.66), (0.86, 0.68), (0.93, 0.40), (1.0, 0.0)]
    return pts


def leaf(w=512, h=2048, seed=1, name="leaf.png", lobes=6, spatulate=False):
    ss = 2
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    if spatulate:
        half = []
        for k in range(41):
            t = k / 40
            wv = 0.12 + 0.88 * math.sin(math.pi * min(1, t * 1.15) * 0.5) ** 2 * (1 - max(0, t - 0.75) / 0.25 * 0.9)
            tooth = 0.07 * max(0, math.sin(t * math.pi * 7)) if 0.3 < t < 0.9 else 0
            half.append((t, max(0.0, wv - tooth)))
        half.append((1.0, 0.0))
    else:
        half = leaf_outline(lobes, seed)
    right = [((0.5 + 0.5 * wv * 0.96) * W, (1 - t) * H) for t, wv in half]
    left = [((0.5 - 0.5 * wv * 0.96) * W, (1 - t) * H) for t, wv in reversed(half)]
    d.polygon(right + left, fill=255)
    a = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.0)), np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]  # 1 at top (tip) in image coords flipped later
    xx = np.linspace(-1, 1, W)[None, :]
    green_dark = np.array([0.10, 0.27, 0.05])
    green = np.array([0.22, 0.45, 0.10])
    n = fbm(H, W, 5, seed=seed + 10, scale=3)
    n2 = fbm(H, W, 3, seed=seed + 20, scale=12)
    col = green_dark + (green - green_dark) * (0.35 + 0.65 * n[..., None])
    col = col * (0.92 + 0.16 * n2[..., None])
    # midrib (pale, reddish near base)
    mid = np.exp(-(xx / 0.035) ** 2)
    rib_col = np.array([0.70, 0.78, 0.45]) * (1 - (1 - yy) ** 8)[..., None] + np.array([0.62, 0.32, 0.26]) * ((1 - yy) ** 8)[..., None]
    col = col * (1 - 0.85 * mid[..., None]) + rib_col * 0.85 * mid[..., None]
    # lateral veins running obliquely to margins
    phase = (np.abs(xx) * 0.55 - yy) * 26.0
    lv = (0.5 + 0.5 * np.cos(phase * 2 * math.pi)) ** 30 * (np.abs(xx) > 0.03)
    col = col * (1 + 0.22 * lv[..., None])
    # slightly darker, yellowed margins
    edge = np.asarray(mask.filter(ImageFilter.GaussianBlur(10 * ss)), np.float32) / 255
    rim = np.clip(1 - edge, 0, 1) * a
    col = col * (1 - 0.25 * rim[..., None]) + np.array([0.35, 0.40, 0.08]) * 0.25 * rim[..., None]
    col = np.clip(col, 0, 1)
    rgba = np.dstack([col, a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    p = save(img, name)
    # normal map from vein height
    height = 1.0 * mid + 0.35 * lv - 0.15 * n2
    hgt = Image.fromarray((np.clip(height, 0, 1) * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
    hn = np.asarray(hgt, np.float32) / 255
    gy, gx = np.gradient(hn)
    s = 3.0
    nx, ny, nz = -gx * s, gy * s, np.ones_like(hn)
    l = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    nm = np.dstack([nx / l, ny / l, nz / l]) * 0.5 + 0.5
    nimg = Image.fromarray((nm * 255).astype(np.uint8), "RGB")
    save(nimg, name.replace(".png", "_n.png"))
    return p


# ---------------------------------------------------------------- bract
def bract(w=128, h=512):
    ss = 2
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    half = [(t / 30, 0.35 + 0.65 * math.sin(math.pi * min(1, t / 30 * 1.6) * 0.5) * (1 - (t / 30) ** 2.2)) for t in range(31)]
    right = [((0.5 + 0.5 * wv * 0.95) * W, (1 - t) * H) for t, wv in half]
    left = [((0.5 - 0.5 * wv * 0.95) * W, (1 - t) * H) for t, wv in reversed(half)]
    d.polygon(right + left, fill=255)
    a = np.asarray(mask.filter(ImageFilter.GaussianBlur(1)), np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]
    xx = np.linspace(-1, 1, W)[None, :]
    n = fbm(H, W, 4, seed=5, scale=3)
    base = np.array([0.30, 0.48, 0.16])
    tipc = np.array([0.16, 0.22, 0.07])
    col = base + (tipc - base) * (yy ** 3)[..., None]
    col = col * (0.9 + 0.2 * n[..., None])
    # pale membranous margin
    edge = np.asarray(mask.filter(ImageFilter.GaussianBlur(6 * ss)), np.float32) / 255
    rim = np.clip(1 - edge * 1.4, 0, 1)
    col = col * (1 - rim[..., None]) + np.array([0.62, 0.66, 0.42]) * rim[..., None]
    rgba = np.dstack([np.clip(col, 0, 1), a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    return save(img, "bract.png")


# ---------------------------------------------------------------- cotyledon
def cotyledon(w=256, h=512):
    ss = 2
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    half = []
    for k in range(41):
        t = k / 40
        wv = 0.18 + 0.82 * math.sin(math.pi * t) ** 0.7 if t > 0.12 else 0.18 + t * 2
        half.append((t, min(1, wv)))
    half[-1] = (1.0, 0.0)
    right = [((0.5 + 0.5 * wv * 0.95) * W, (1 - t) * H) for t, wv in half]
    left = [((0.5 - 0.5 * wv * 0.95) * W, (1 - t) * H) for t, wv in reversed(half)]
    d.polygon(right + left, fill=255)
    a = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255
    xx = np.linspace(-1, 1, W)[None, :]
    yy = np.linspace(1, 0, H)[:, None]
    n = fbm(H, W, 4, seed=9, scale=3)
    col = np.array([0.36, 0.60, 0.16]) * (0.9 + 0.15 * n[..., None])
    mid = np.exp(-(xx / 0.04) ** 2) * (1 - yy * 0.5)
    col = col * (1 - 0.4 * mid[..., None]) + np.array([0.75, 0.85, 0.5]) * 0.4 * mid[..., None]
    rgba = np.dstack([np.clip(col, 0, 1), a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    return save(img, "cotyledon.png")


# ---------------------------------------------------------------- stem
def stem(w=256, h=1024):
    yy = np.linspace(1, 0, h)[:, None]  # image top = stem top
    xx = np.linspace(0, 1, w)[None, :]
    n = fbm(h, w, 4, seed=11, scale=4)
    green = np.array([0.42, 0.58, 0.22])
    red = np.array([0.55, 0.25, 0.20])
    k = np.clip((0.25 - yy) / 0.25, 0, 1) ** 1.5
    col = green * (1 - k[..., None]) + red * k[..., None]
    stripes = 0.5 + 0.5 * np.cos(xx * 2 * math.pi * 14)
    col = col * (0.92 + 0.08 * stripes[..., None]) * (0.92 + 0.14 * n[..., None])
    # whitish tomentum just under the head
    top = np.clip((yy - 0.9) / 0.1, 0, 1)
    col = col * (1 - 0.25 * top[..., None]) + np.array([0.8, 0.82, 0.72]) * 0.25 * top[..., None]
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB")
    return save(img, "stem.png")


# ---------------------------------------------------------------- receptacle (pitted)
def receptacle(s=256):
    r = np.random.default_rng(4)
    pts = r.random((260, 2)) * s
    yy, xx = np.mgrid[0:s, 0:s]
    dmin = np.full((s, s), 1e9)
    for p in pts:
        for ox in (-s, 0, s):
            for oy in (-s, 0, s):
                dmin = np.minimum(dmin, (xx - p[0] - ox) ** 2 + (yy - p[1] - oy) ** 2)
    dmin = np.sqrt(dmin)
    pit = np.clip(dmin / 7.0, 0, 1)
    col = np.array([0.55, 0.47, 0.33]) * (0.55 + 0.45 * pit[..., None])
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB")
    return save(img, "receptacle.png")


def achene(w=128, h=256):
    yy = np.linspace(1, 0, h)[:, None]
    xx = np.linspace(0, 1, w)[None, :]
    n = fbm(h, w, 4, seed=21, scale=4)
    col = np.array([0.36, 0.27, 0.15]) * (0.8 + 0.3 * n[..., None])
    ribs = 0.5 + 0.5 * np.cos(xx * 2 * math.pi * 10)
    col = col * (0.85 + 0.25 * ribs[..., None])
    # spiny tubercles near the top
    sp = (r := np.random.default_rng(2)).random((h, w)) > 0.985
    sp = sp & (yy > 0.6)
    col[sp] *= 1.5
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB")
    return save(img, "achene.png")


def grass(w=64, h=512):
    ss = 2
    W, H = w * ss, h * ss
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    half = [(t / 40, 0.95 * (1 - (t / 40) ** 1.6)) for t in range(41)]
    right = [((0.5 + 0.5 * wv) * W, (1 - t) * H) for t, wv in half]
    left = [((0.5 - 0.5 * wv) * W, (1 - t) * H) for t, wv in reversed(half)]
    d.polygon(right + left, fill=255)
    a = np.asarray(mask.filter(ImageFilter.GaussianBlur(1)), np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]
    xx = np.linspace(-1, 1, W)[None, :]
    base = np.array([0.06, 0.16, 0.03])
    tip = np.array([0.42, 0.55, 0.14])
    col = base + (tip - base) * (yy ** 0.8)[..., None]
    col = col * (1 + 0.15 * np.exp(-(xx / 0.08) ** 2))[..., None]
    rgba = np.dstack([np.clip(col, 0, 1), a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    return save(img, "grass.png")


def ground(s=1024):
    from scipy.ndimage import gaussian_filter
    r = np.random.default_rng(31)
    acc = np.zeros((s, s), np.float32)
    for sig, amp in ((64, 1.0), (16, 0.5), (4, 0.3), (1, 0.2)):
        n = gaussian_filter(r.random((s, s)).astype(np.float32), sig, mode="wrap")
        n = (n - n.min()) / (n.max() - n.min() + 1e-6)
        acc += amp * n
    acc /= 2.0
    dark = np.array([0.05, 0.11, 0.025])
    light = np.array([0.20, 0.30, 0.07])
    col = dark + (light - dark) * acc[..., None]
    # little blades / clover dots
    dots = gaussian_filter((r.random((s, s)) > 0.997).astype(np.float32), 1.0, mode="wrap") * 6
    col = col + np.clip(dots, 0, 1)[..., None] * np.array([0.15, 0.2, 0.05])
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB")
    img.save(os.path.join(OUT, "ground.jpg"), quality=88)
    return os.path.join(OUT, "ground.jpg")


# ================================================================ sunflower
def outline_mask(W, H, half, blur=1.0):
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    right = [((0.5 + 0.5 * wv * 0.97) * W, (1 - t) * H) for t, wv in half]
    left = [((0.5 - 0.5 * wv * 0.97) * W, (1 - t) * H) for t, wv in reversed(half)]
    d.polygon(right + left, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(blur))


def sf_petal(w=256, h=1024):
    ss = 2
    W, H = w * ss, h * ss
    half = []
    for k in range(61):
        t = k / 60
        wv = math.sin(math.pi * min(1, t * 1.0)) ** 0.4 * (0.3 + 0.7 * min(1, t * 2.5))
        wv *= 1 - max(0, t - 0.8) / 0.2 * 0.75
        half.append((t, max(0.02, wv)))
    half[-1] = (1.0, 0.0)
    a = np.asarray(outline_mask(W, H, half, 1.2), np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]
    xx = np.linspace(-1, 1, W)[None, :]
    base = np.array([0.95, 0.48, 0.02])
    mid = np.array([1.0, 0.70, 0.04])
    tip = np.array([1.0, 0.78, 0.12])
    col = np.where(yy[..., None] < 0.3, base + (mid - base) * (yy[..., None] / 0.3), mid + (tip - mid) * ((yy[..., None] - 0.3) / 0.7))
    col = np.broadcast_to(col, (H, W, 3)).copy()
    # many fine parallel veins converging at the base
    xv = xx / (0.25 + 0.75 * np.clip(yy * 2, 0, 1))
    veins = (0.5 + 0.5 * np.cos(xv * math.pi * 9)) ** 3
    col *= (1 - 0.09 * veins[..., None])
    n = fbm(H, W, 4, seed=41, scale=3)
    col *= (0.92 + 0.14 * n[..., None])
    rgba = np.dstack([np.clip(col, 0, 1), a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    p = save(img, "sf_petal.png")
    # crinkle normal map
    hn = veins * 0.6 + n * 0.4
    gy, gx = np.gradient(np.asarray(Image.fromarray((hn * 255).astype(np.uint8)).resize((w, h)), np.float32) / 255)
    nx, ny = -gx * 4, gy * 4
    l = np.sqrt(nx ** 2 + ny ** 2 + 1)
    save(Image.fromarray(((np.dstack([nx / l, ny / l, 1 / l]) * 0.5 + 0.5) * 255).astype(np.uint8), "RGB"), "sf_petal_n.png")
    return p


def sf_leaf(w=1024, h=1024):
    ss = 2
    W, H = w * ss, h * ss
    r = random.Random(5)
    half = []
    for k in range(121):
        t = k / 120
        # cordate: rounded basal lobes, broad middle, acuminate tip
        wv = 0.95 * math.sin(math.pi * (0.12 + 0.88 * t)) ** 0.75 * (1 - 0.35 * t * t)
        wv += 0.33 * math.exp(-((t - 0.04) / 0.11) ** 2)
        tooth = 0.022 * ((k % 4) / 3.0) if 0.1 < t < 0.95 else 0
        half.append((t, max(0.0, min(1, wv - tooth))))
    half[-1] = (1.0, 0.0)
    mask = outline_mask(W, H, half, 1.0)
    # notch at the base where the petiole joins
    dm = ImageDraw.Draw(mask)
    dm.polygon([(W * 0.44, H), (W * 0.5, H * 0.93), (W * 0.56, H)], fill=0)
    a = np.asarray(mask, np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]
    xx = np.linspace(-1, 1, W)[None, :]
    n = fbm(H, W, 5, seed=51, scale=4)
    n2 = fbm(H, W, 3, seed=52, scale=20)
    col = np.array([0.10, 0.25, 0.05]) + np.array([0.12, 0.17, 0.05]) * n[..., None]
    col = col * (0.9 + 0.2 * n2[..., None])
    mid = np.exp(-(xx / 0.02) ** 2) * (yy < 0.97)
    # main laterals from the base + pinnate secondaries
    ang1 = np.exp(-((np.abs(xx) - (0.93 - yy) * 0.75) / 0.018) ** 2) * (yy < 0.75)
    sec = (0.5 + 0.5 * np.cos((np.abs(xx) * 0.8 - yy) * 2 * math.pi * 9)) ** 24 * (np.abs(xx) > 0.02)
    vein = np.clip(mid + 0.8 * ang1 + 0.45 * sec, 0, 1)
    col = col * (1 - 0.5 * vein[..., None]) + np.array([0.42, 0.55, 0.22]) * 0.5 * vein[..., None]
    rgba = np.dstack([np.clip(col, 0, 1), a])
    img = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS)
    p = save(img, "sf_leaf.png")
    hgt = np.clip(0.6 - vein * 0.6 + 0.25 * n2, 0, 1)  # veins sunken, rough blistered lamina
    hs = np.asarray(Image.fromarray((hgt * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS), np.float32) / 255
    gy, gx = np.gradient(hs)
    nx, ny = -gx * 5, gy * 5
    l = np.sqrt(nx ** 2 + ny ** 2 + 1)
    save(Image.fromarray(((np.dstack([nx / l, ny / l, 1 / l]) * 0.5 + 0.5) * 255).astype(np.uint8), "RGB"), "sf_leaf_n.png")
    return p


def sf_bract(w=128, h=512):
    ss = 2
    W, H = w * ss, h * ss
    half = []
    for k in range(41):
        t = k / 40
        wv = (0.7 + 0.3 * math.sin(math.pi * min(1, t * 2))) * (1 - t) ** 1.3 if t > 0.05 else 0.75
        half.append((t, wv))
    a = np.asarray(outline_mask(W, H, half, 1.0), np.float32) / 255
    yy = np.linspace(1, 0, H)[:, None]
    n = fbm(H, W, 4, seed=61, scale=3)
    col = np.array([0.16, 0.33, 0.07]) * (0.85 + 0.3 * n[..., None]) + np.array([0.05, 0.05, 0.0]) * yy[..., None]
    edge = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5 * ss)), np.float32) / 255
    rim = np.clip(1 - edge * 1.3, 0, 1)
    col = col * (1 - 0.4 * rim[..., None]) + np.array([0.55, 0.6, 0.45]) * 0.4 * rim[..., None]  # hairy pale edge
    rgba = np.dstack([np.clip(col, 0, 1), a])
    return save(Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").resize((w, h), Image.LANCZOS), "sf_bract.png")


def sf_disc(w=256, h=64):
    u = np.linspace(0, 1, w)[None, :]  # radius
    v = np.linspace(1, 0, h)[:, None]  # floret height (row 0 = tip)
    young = np.array([0.30, 0.36, 0.08])
    brown = np.array([0.16, 0.07, 0.025])
    dark = np.array([0.07, 0.035, 0.02])
    pollen = np.array([0.85, 0.55, 0.06])
    col = np.where(u[..., None] < 0.18, young + (brown - young) * (u[..., None] / 0.18),
                   np.where(u[..., None] < 0.78, brown + (dark - brown) * ((u[..., None] - 0.18) / 0.6),
                            dark + (pollen - dark) * np.clip((u[..., None] - 0.78) / 0.12, 0, 1)))
    col = np.broadcast_to(col, (h, w, 3)).copy()
    col = col * (0.6 + 0.6 * v[..., None])  # florets lighter at the tip
    return save(Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB"), "sf_disc.png")


def sf_seed(w=128, h=256):
    xx = np.linspace(0, 1, w)[None, :]
    yy = np.linspace(1, 0, h)[:, None]
    n = fbm(h, w, 3, seed=71, scale=4)
    stripes = (0.5 + 0.5 * np.cos(xx * 2 * math.pi * 6 + 1.5 * n)) ** 6
    col = np.array([0.04, 0.035, 0.03]) + np.array([0.70, 0.68, 0.62]) * stripes[..., None] * (0.6 + 0.4 * yy[..., None])
    return save(Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB"), "sf_seed.png")


def sf_stem(w=256, h=1024):
    r = np.random.default_rng(81)
    n = fbm(h, w, 4, seed=82, scale=5)
    col = np.array([0.22, 0.38, 0.09]) * (0.85 + 0.3 * n[..., None])
    hairs = r.random((h, w)) > 0.985
    col[hairs] = np.array([0.75, 0.78, 0.65])
    img = Image.fromarray((np.clip(col, 0, 1) * 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(0.6))
    return save(img, "sf_stem.png")


if __name__ == "__main__" and "sun" in sys.argv:
    for f in (sf_petal, sf_leaf, sf_bract, sf_disc, sf_seed, sf_stem):
        print(f())
    raise SystemExit


if __name__ == "__main__":
    print(grass()); print(ground())
    for f in (pappus, ligule, bract, cotyledon, stem, receptacle, achene):
        print(f())
    print(leaf(seed=1, name="leaf.png"))
    print(leaf(seed=2, name="leaf_b.png", lobes=5))
    print(leaf(w=256, h=768, seed=3, name="leaf_young.png", spatulate=True))
