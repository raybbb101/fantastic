"""Procedural sunflower (Helianthus annuus) for Blender 5. Metres, Z up.

The flower head faces +Z in its own frame; the plant places it on top of the stem
turned to face the viewer (+Y in Blender = -Z in glTF / three.js).
"""
import math
import random

import bpy
from mathutils import Matrix, Quaternion, Vector

import dlib
from dlib import MB, GOLDEN, place, ribbon, obj_from, empty, material

R_DISC = 0.06


def mats():
    return dict(
        petal=material("SfPetal", "sf_petal.png", rough=0.5, alpha=True, normal="sf_petal_n.png", sss=0.08),
        disc=material("SfDisc", "sf_disc.png", rough=0.75),
        bract=material("SfBract", "sf_bract.png", rough=0.6, alpha=True),
        leaf=material("SfLeaf", "sf_leaf.png", rough=0.6, alpha=True, normal="sf_leaf_n.png"),
        stem=material("SfStem", "sf_stem.png", rough=0.7),
        seed=material("SfSeed", "sf_seed.png", rough=0.45),
        cotyledon=dlib.material("Cotyledon", "cotyledon.png", rough=0.4, alpha=True),
        hypocotyl=material("SfHypocotyl", color=(0.55, 0.42, 0.32), rough=0.5),
    )


def disc(m, n=900, lod=False):
    """Domed disc of florets in Fibonacci spirals (the famous 34/55 pattern)."""
    mb = MB()
    if lod:
        # textured dome only
        def P(s, t):
            a = (s + 1) * math.pi
            r = R_DISC * t
            return Vector((r * math.cos(a), r * math.sin(a), 0.008 * (1 - t * t)))
        mb.grid(P, 24, 6, 0, uvfn=lambda s, t: (t, 0.5))
        return obj_from("Disc", mb.build("Disc", [m["disc"]]))
    for i in range(n):
        rn = math.sqrt((i + 0.5) / n)
        a = i * GOLDEN
        r = rn * R_DISC
        z = 0.008 * (1 - rn * rn)
        fr = 0.0011 + 0.0006 * rn
        fh = 0.0022 + 0.0014 * rn + (0.001 if rn > 0.8 else 0)
        c = Vector((r * math.cos(a), r * math.sin(a), z))
        k = 5
        base = len(mb.v)
        for j in range(k):
            b = 2 * math.pi * j / k + a
            mb.v.append(tuple(c + Vector((fr * math.cos(b), fr * math.sin(b), 0))))
        for j in range(k):
            b = 2 * math.pi * j / k + a
            mb.v.append(tuple(c + Vector((fr * 0.8 * math.cos(b), fr * 0.8 * math.sin(b), fh * 0.75))))
        tip = len(mb.v)
        mb.v.append(tuple(c + Vector((0, 0, fh))))
        for j in range(k):
            j2 = (j + 1) % k
            mb.f.append((base + j, base + j2, base + k + j2, base + k + j))
            mb.uv.append(((rn, 0.05), (rn, 0.05), (rn, 0.7), (rn, 0.7)))
            mb.mi.append(0)
            mb.f.append((base + k + j, base + k + j2, tip))
            mb.uv.append(((rn, 0.7), (rn, 0.7), (rn, 0.98)))
            mb.mi.append(0)
    # floor between florets
    def P(s, t):
        a = (s + 1) * math.pi
        r = R_DISC * t
        return Vector((r * math.cos(a), r * math.sin(a), 0.008 * (1 - t * t) - 0.0002))
    mb.grid(P, 32, 6, 0, uvfn=lambda s, t: (t, 0.02))
    return obj_from("Disc", mb.build("Disc", [m["disc"]]))


def petals(m, rng, lod=False):
    """Two whorls of ray florets with a 'Closed' shape key (bud)."""
    o_mb, c_mb = MB(), MB()
    rows = ((34, 0.0, 0.074, math.radians(-4)), (21, 0.5, 0.066, math.radians(8)))
    for n, off, Lb, el in rows:
        for i in range(n):
            ang = 2 * math.pi * (i + off) / n + rng.uniform(-0.03, 0.03)
            L = Lb * rng.uniform(0.9, 1.08)
            W = 0.021 * rng.uniform(0.9, 1.1)
            a0 = el + rng.uniform(-0.08, 0.08)
            bend = math.radians(rng.uniform(-18, 6))
            twist = rng.uniform(-0.5, 0.5)
            org = (R_DISC * 0.96 * math.cos(ang), R_DISC * 0.96 * math.sin(ang), 0.001)
            o_mb.grid(place(ribbon(L, W, a0, bend, cup=0.35, twist=twist), org, ang), q(2, 1, lod), q(8, 4, lod), 0)
            org_c = (R_DISC * 0.8 * math.cos(ang), R_DISC * 0.8 * math.sin(ang), -0.004)
            c_mb.grid(place(ribbon(L * 0.5, W * 0.6, math.radians(118), math.radians(50), cup=0.5), org_c, ang), q(2, 1, lod), q(8, 4, lod), 0)
    o = obj_from("Petals", o_mb.build("Petals", [m["petal"]]))
    dlib.add_shape_key(o, "Closed", c_mb.v)
    return o


def q(hi, lo, lod):
    return lo if lod else hi


def bracts(m, rng, lod=False):
    o_mb, c_mb = MB(), MB()
    for row, (n, rr, z, L, el_o, el_c) in enumerate(((26, 1.0, -0.006, 0.034, -15, 112), (22, 0.88, -0.014, 0.03, -35, 104), (18, 0.7, -0.022, 0.026, -60, 92))):
        for i in range(n):
            ang = 2 * math.pi * (i + 0.5 * row) / n + rng.uniform(-0.05, 0.05)
            r0 = R_DISC * rr
            W = 0.011
            bend = math.radians(rng.uniform(15, 40))
            org = (r0 * math.cos(ang), r0 * math.sin(ang), z)
            o_mb.grid(place(ribbon(L, W, math.radians(el_o), bend, cup=-0.4), org, ang), 1, q(6, 3, lod), 0)
            org_c = (r0 * 0.85 * math.cos(ang), r0 * 0.85 * math.sin(ang), z)
            c_mb.grid(place(ribbon(L * 1.7, W * 1.5, math.radians(el_c), math.radians(75), cup=-0.4), org_c, ang), 1, q(6, 3, lod), 0)
    o = obj_from("Bracts", o_mb.build("Bracts", [m["bract"]]))
    dlib.add_shape_key(o, "Closed", c_mb.v)
    return o


def back(m, lod=False):
    """Green receptacle behind the head, narrowing into the neck."""
    mb = MB()
    mb.tube(lambda t: Vector((0, 0, -0.05 + 0.05 * t)), lambda t: 0.0065 + (R_DISC * 1.0 - 0.0065) * t ** 3.2,
            q(28, 12, lod), q(10, 5, lod), 0)
    return obj_from("Back", mb.build("Back", [m["stem"]]))


def head(m, rng, lod=False, parent=None):
    h = empty("Head", parent)
    for o in (disc(m, lod=lod), petals(m, rng, lod), bracts(m, rng, lod), back(m, lod)):
        o.parent = h
    return h


def leaf(m, name, L, yaw, h, rng, lod=False):
    """Petiole + broad cordate blade, drooping."""
    mb = MB()
    pl = L * 0.45
    e = math.radians(rng.uniform(35, 55))
    rot = Matrix.Rotation(yaw, 4, "Z")
    pts = []
    for k in range(9):
        t = k / 8
        a = e * (1 - 0.6 * t)
        pts.append(Vector((pl * t * math.cos(a), 0, pl * t * math.sin(a) * 0.9)))

    def Cp(t):
        f = t * 8
        i = min(7, int(f))
        p = pts[i].lerp(pts[i + 1], f - i)
        return (rot @ p.to_4d()).to_3d() + Vector((0, 0, h))

    mb.tube(Cp, lambda t: 0.0028 - 0.0012 * t, q(6, 4, lod), q(6, 2, lod), 1)
    tip = pts[-1]
    W = L * 0.95
    droop = -math.radians(rng.uniform(40, 70))
    base = ribbon(L, W, math.radians(rng.uniform(-5, 15)), droop, cup=0.0, droop_pow=1.4)
    phase = rng.uniform(0, 6)

    def P(s, t):
        p = base(s, t)
        half = W / 2
        fold = 0.18 * half * abs(s)
        wave = 0.06 * half * math.sin(t * 9 + phase + s * 2) * abs(s) ** 1.5
        return Vector((p.x, p.y, p.z + fold + wave))

    mb.grid(place(P, (rot @ tip.to_4d()).to_3d() + Vector((0, 0, h)), yaw), q(6, 3, lod), q(16, 8, lod), 0)
    return obj_from(name, mb.build(name, [m["leaf"], m["stem"]]))


def build_sunflower(m, rng, H=0.52, lod=False, n_leaves=10, prefix=""):
    root = empty(prefix + "Sunflower")
    mb = MB()
    C = lambda t: Vector((0.01 * math.sin(t * 2.2), 0.008 * t * t, H * t))
    mb.tube(C, lambda t: 0.0075 - 0.0025 * t, q(14, 6, lod), q(30, 10, lod), 0)
    st = obj_from(prefix + "Stem", mb.build(prefix + "Stem", [m["stem"]]), root)
    for i in range(n_leaves):
        f = 0.08 + 0.8 * i / max(1, n_leaves - 1)
        p = C(f)
        L = 0.15 * (1.0 - 0.55 * f) * rng.uniform(0.9, 1.1)
        lf = leaf(m, prefix + f"Leaf_{i}", L, i * GOLDEN * 1.0 + rng.uniform(-0.2, 0.2), 0.0, rng, lod)
        lf.parent = root
        lf.location = p
    tip = C(1.0)
    # head faces -Y in Blender (= +Z in three.js, towards the viewer), nodding slightly
    q_face = Quaternion((1, 0, 0), math.radians(100))
    hd = head(m, rng, lod)
    hd.name = prefix + "Head"
    hd.parent = root
    hd.location = tip
    hd.rotation_mode = "QUATERNION"
    hd.rotation_quaternion = q_face
    # the head's local origin is the disc centre; push it forward so the neck meets the stem
    for c in hd.children:
        c.location = (0, 0, 0.05)
    empty(prefix + "StemTip", root, loc=tip)
    return root


def seed_mesh(m, name="SfSeedMesh"):
    """Sunflower achene: flattened teardrop, striped black and grey."""
    mb = MB()
    L = 0.011

    def R(t):
        return 0.0028 * math.sin(math.pi * min(1, t * 1.02)) ** 0.6 * (1 - 0.45 * t) + 0.0002

    base = mb.tube(lambda t: Vector((0, 0, L * t)), R, 16, 12, 0, cap=True)
    for i in range(base, len(mb.v)):
        x, y, z = mb.v[i]
        mb.v[i] = (x, y * 0.55, z)  # flatten
    return mb.build(name, [m["seed"]])


def build_sprout(m, rng):
    root = empty("SfSprout")
    hyp = MB()
    hyp.tube(lambda t: Vector((0.002 * t * t, 0, 0.026 * t)), lambda t: 0.0016 - 0.0003 * t, 10, 10, 0, cap=True)
    obj_from("Hypocotyl", hyp.build("SfHypocotyl", [m["stem"]]), root)
    top = (0.002, 0, 0.026)
    for i, yaw in enumerate((0.1, math.pi + 0.1)):
        mb = MB()
        mb.grid(place(ribbon(0.024, 0.011, math.radians(38), math.radians(-30), cup=0.3), top, yaw), 4, 10, 0)
        obj_from(f"SfCotyledon_{i}", mb.build(f"SfCotyledon_{i}", [m["cotyledon"]]), root)
    for i, yaw in enumerate((math.pi / 2, -math.pi / 2)):
        mb = MB()
        mb.grid(place(ribbon(0.016, 0.014, math.radians(65), math.radians(-35), cup=0.2), (top[0], top[1], top[2] + 0.001), yaw), 4, 8, 0)
        obj_from(f"SfTrueLeaf_{i}", mb.build(f"SfTrueLeaf_{i}", [m["leaf"]]), root)
    # the empty seed husk still caught on a cotyledon tip – a classic sunflower seedling look
    husk = obj_from("Husk", seed_mesh(m, "SfHusk"), root)
    husk.location = (0.022, 0.0, 0.036)
    husk.rotation_euler = (0, math.radians(115), 0)
    husk.scale = (0.9, 0.9, 0.9)
    return root
