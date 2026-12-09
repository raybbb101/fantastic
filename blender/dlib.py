"""Procedural dandelion (Taraxacum officinale) modelling library for Blender 5 (bpy).

All dimensions are real-world metres, Z up. Every part is generated from parametric
surfaces so the plant can be rebuilt with different seeds / sizes.
"""
import math
import os
import random

import bpy
import bmesh
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "build", "tex")
GOLDEN = math.pi * (3 - math.sqrt(5))
LOD = False  # low-poly variants for the 3D meadow


def q(hi, lo):
    return lo if LOD else hi


HZ = 0.011  # height of the receptacle above the stem tip (involucre sits below it)


# ------------------------------------------------------------------ scene utils
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _img_cache.clear()


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def empty(name, parent=None, loc=(0, 0, 0), rot=None, coll=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.01
    link(e, coll)
    e.location = loc
    if rot is not None:
        e.rotation_mode = "QUATERNION"
        e.rotation_quaternion = rot
    if parent:
        e.parent = parent
    return e


def obj_from(name, mesh, parent=None, coll=None):
    o = bpy.data.objects.new(name, mesh)
    link(o, coll)
    if parent:
        o.parent = parent
    return o


# ------------------------------------------------------------------ materials
_img_cache = {}


def image(name):
    if name not in _img_cache:
        _img_cache[name] = bpy.data.images.load(os.path.join(TEX, name))
    return _img_cache[name]


def material(name, tex=None, color=(0.8, 0.8, 0.8), rough=0.5, alpha=False, normal=None,
             sss=0.0, sheen=0.0, emission=None, spec=0.5, transmission=0.0, nonrecolor=False):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = spec
    if tex:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image(tex)
        t.interpolation = "Linear"
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha:
            nt.links.new(t.outputs["Alpha"], bsdf.inputs["Alpha"])
    else:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
    if normal:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = image(normal)
        n.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.6
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if sss:
        bsdf.inputs["Subsurface Weight"].default_value = sss
        bsdf.inputs["Subsurface Radius"].default_value = (0.002, 0.003, 0.001)
        bsdf.inputs["Subsurface Scale"].default_value = 0.5
    if transmission:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if sheen:
        bsdf.inputs["Sheen Weight"].default_value = sheen
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission[0], 1)
        bsdf.inputs["Emission Strength"].default_value = emission[1]
    if alpha:
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    m.use_backface_culling = False
    return m


def mats():
    return dict(
        ligule=material("Ligule", "ligule.png", rough=0.5, alpha=True, sss=0.08),
        stigma=material("Stigma", color=(0.95, 0.62, 0.03), rough=0.6),
        bract=material("Bract", "bract.png", rough=0.5, alpha=True),
        receptacle=material("Receptacle", "receptacle.png", rough=0.8),
        stem=material("Stem", "stem.png", rough=0.45, sss=0.15),
        leaf=material("Leaf", "leaf.png", rough=0.42, alpha=True, normal="leaf_n.png", sss=0.1),
        leaf_b=material("LeafB", "leaf_b.png", rough=0.42, alpha=True, normal="leaf_b_n.png", sss=0.1),
        leaf_young=material("LeafYoung", "leaf_young.png", rough=0.45, alpha=True, normal="leaf_young_n.png"),
        cotyledon=material("Cotyledon", "cotyledon.png", rough=0.4, alpha=True),
        achene=material("Achene", "achene.png", rough=0.65),
        beak=material("Beak", color=(0.86, 0.83, 0.74), rough=0.5),
        pappus=material("Pappus", "pappus.png", rough=0.7, alpha=True, sss=0.0),
        hypocotyl=material("Hypocotyl", color=(0.45, 0.52, 0.25), rough=0.5),
    )


# ------------------------------------------------------------------ mesh builders
class MB:
    """Tiny mesh accumulator with per-loop UVs and per-face material index."""

    def __init__(self):
        self.v, self.f, self.uv, self.mi = [], [], [], []

    def grid(self, P, nu, nv, mat=0, uvfn=None):
        """P(s in [-1,1], t in [0,1]) -> Vector. nu, nv = segments."""
        base = len(self.v)
        for j in range(nv + 1):
            t = j / nv
            for i in range(nu + 1):
                s = -1 + 2 * i / nu
                self.v.append(tuple(P(s, t)))
        uvs = {}
        for j in range(nv + 1):
            for i in range(nu + 1):
                s, t = -1 + 2 * i / nu, j / nv
                uvs[(i, j)] = uvfn(s, t) if uvfn else ((s + 1) / 2, t)
        for j in range(nv):
            for i in range(nu):
                a = base + j * (nu + 1) + i
                self.f.append((a, a + 1, a + nu + 2, a + nu + 1))
                self.uv.append((uvs[(i, j)], uvs[(i + 1, j)], uvs[(i + 1, j + 1)], uvs[(i, j + 1)]))
                self.mi.append(mat)
        return base

    def tube(self, C, R, n_around, n_along, mat=0, cap=False, v_scale=1.0):
        """Tube along curve C(t)->Vector with radius R(t)."""
        base = len(self.v)
        frames = []
        prev_n = None
        for j in range(n_along + 1):
            t = j / n_along
            p = C(t)
            dt = 1e-3
            tan = (C(min(1, t + dt)) - C(max(0, t - dt))).normalized()
            if prev_n is None:
                ref = Vector((1, 0, 0)) if abs(tan.x) < 0.9 else Vector((0, 1, 0))
                n = (ref - tan * ref.dot(tan)).normalized()
            else:
                n = (prev_n - tan * prev_n.dot(tan)).normalized()
            prev_n = n
            b = tan.cross(n)
            frames.append((p, n, b))
            for i in range(n_around):
                a = 2 * math.pi * i / n_around
                self.v.append(tuple(p + (n * math.cos(a) + b * math.sin(a)) * R(t)))
        for j in range(n_along):
            for i in range(n_around):
                i2 = (i + 1) % n_around
                a = base + j * n_around + i
                b_ = base + j * n_around + i2
                c = base + (j + 1) * n_around + i2
                d = base + (j + 1) * n_around + i
                self.f.append((a, b_, c, d))
                u0, u1 = i / n_around, (i + 1) / n_around
                v0, v1 = j / n_along * v_scale, (j + 1) / n_along * v_scale
                self.uv.append(((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
                self.mi.append(mat)
        if cap:
            tip = len(self.v)
            self.v.append(tuple(C(1.0)))
            j = n_along
            for i in range(n_around):
                i2 = (i + 1) % n_around
                self.f.append((base + j * n_around + i, base + j * n_around + i2, tip))
                self.uv.append(((0.5, 1), (0.5, 1), (0.5, 1)))
                self.mi.append(mat)
        return base

    def build(self, name, materials):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for poly, uvs, mi in zip(me.polygons, self.uv, self.mi):
            poly.material_index = mi
            poly.use_smooth = True
            for li, uv in zip(poly.loop_indices, uvs):
                uvl.data[li].uv = uv
        for m in materials:
            me.materials.append(m)
        return me


def add_shape_key(obj, name, coords):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis")
    sk = obj.shape_key_add(name=name, from_mix=False)
    sk.value = 0.0
    for i, c in enumerate(coords):
        sk.data[i].co = c
    return sk


# ------------------------------------------------------------------ parts
def ribbon(L, W, a0, bend, cup=0.15, twist=0.0, droop_pow=1.3):
    """Strap-like organ in local frame: grows along +X, up = +Z, width along Y.
    a0 = elevation at base (rad), bend = extra elevation change by the tip."""
    N = 24

    def center(t):
        # integrate the centerline
        x = z = 0.0
        steps = max(1, int(t * N))
        for k in range(steps):
            tt = (k + 0.5) / N
            a = a0 + bend * tt ** droop_pow
            x += math.cos(a) * L / N
            z += math.sin(a) * L / N
        rem = t * N - steps
        a = a0 + bend * t ** droop_pow
        x += math.cos(a) * L / N * rem
        z += math.sin(a) * L / N * rem
        return x, z, a

    def P(s, t):
        x, z, a = center(t)
        half = W / 2
        y = s * half
        # cross-section cup (normal direction = perpendicular to tangent in XZ plane)
        nx, nz = -math.sin(a), math.cos(a)
        c = cup * half * (s * s)
        tw = twist * t * s * half
        return Vector((x + nx * (c + tw), y, z + nz * (c + tw)))

    return P


def place(P, origin, yaw, roll=0.0):
    rot = Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(roll, 4, "X")
    o = Vector(origin)
    return lambda s, t: o + (rot @ P(s, t).to_4d()).to_3d()


def flower_head(m, rng, n=190, R=0.0058, Lmax=0.0148, Lmin=0.0045):
    """Capitulum: ray florets + stigmas. Returns object with shape key 'Closed'."""
    n = q(n, 120)
    open_mb, closed_mb = MB(), MB()
    for i in range(n):
        rn = math.sqrt((i + 0.5) / n)
        ang = i * GOLDEN + rng.uniform(-0.04, 0.04)
        L = (Lmin + (Lmax - Lmin) * rn ** 1.3) * rng.uniform(0.9, 1.08)
        W = 0.0018 + 0.0012 * rn
        h0 = HZ + 0.0026 * (1 - rn * rn)
        r0 = rn * R * 0.92
        a0 = math.radians(78 - 72 * rn ** 1.1) + rng.uniform(-0.06, 0.06)
        bend = math.radians(14 - 32 * rn) + rng.uniform(-0.08, 0.08)
        twist = rng.uniform(-0.3, 0.3)
        Po = place(ribbon(L, W, a0, bend, cup=0.25, twist=twist), (r0 * math.cos(ang), r0 * math.sin(ang), h0), ang)
        Pc = place(ribbon(L * 0.6, W * 0.6, math.radians(84 + 6 * (1 - rn)), math.radians(8), cup=0.4),
                   (r0 * 0.32 * math.cos(ang), r0 * 0.32 * math.sin(ang), h0 - 0.0085), ang)
        open_mb.grid(Po, q(2, 1), q(8, 4), 0)
        closed_mb.grid(Pc, q(2, 1), q(8, 4), 0)
        # stigmas on the inner 65% of florets: split, curling style arms
        if rn < 0.8 and not LOD:
            sl = 0.0022 + 0.001 * (1 - rn)
            base_o = Vector((r0 * math.cos(ang), r0 * math.sin(ang), h0))
            base_c = Vector((r0 * 0.32 * math.cos(ang), r0 * 0.32 * math.sin(ang), h0 - 0.0085))
            dir_o = Vector((math.cos(ang) * math.cos(a0 + 0.25), math.sin(ang) * math.cos(a0 + 0.25), math.sin(a0 + 0.25)))
            dir_c = Vector((math.cos(ang) * 0.1, math.sin(ang) * 0.1, 1)).normalized()
            for mb, b0, d in ((open_mb, base_o, dir_o), (closed_mb, base_c, dir_c)):
                side = Vector((-math.sin(ang), math.cos(ang), 0))
                for arm in (-1, 1):
                    def C(t, b0=b0, d=d, arm=arm, side=side):
                        curl = max(0, t - 0.55) / 0.45
                        return b0 + d * (sl * t) + side * arm * (0.0005 * curl * curl)
                    mb.tube(C, lambda t: 0.00011 * (1 - 0.5 * t), 4, 4, 1, cap=True)
    me = open_mb.build("FlowerHead", [m["ligule"], m["stigma"]])
    o = obj_from("FlowerHead", me)
    add_shape_key(o, "Closed", closed_mb.v)
    return o


def involucre(m, rng):
    """Inner + outer bracts. Shape keys: Closed (bud), Reflexed (seed stage)."""
    states = {"open": MB(), "closed": MB(), "reflexed": MB()}
    n_in, n_out = 18, 13
    for i in range(n_in):
        ang = 2 * math.pi * i / n_in + rng.uniform(-0.05, 0.05)
        L = 0.0125 * rng.uniform(0.92, 1.06)
        W = 0.0034
        r0 = 0.0024
        cfg = {
            "open": (math.radians(78), math.radians(-4), r0, L, HZ - 0.0105),
            "closed": (math.radians(87), math.radians(22), r0 * 0.95, L * 1.3, HZ - 0.0105),
            "reflexed": (math.radians(-55), math.radians(-35), r0 * 1.5, L, HZ - 0.0035),
        }
        for k, (a0, bend, rr, LL, z0) in cfg.items():
            P = place(ribbon(LL, W * (1.35 if k == "closed" else 1.0), a0, bend, cup=-0.5), (rr * math.cos(ang), rr * math.sin(ang), z0), ang)
            states[k].grid(P, q(2, 1), q(8, 3), 0)
    for i in range(n_out):
        ang = 2 * math.pi * (i + 0.5) / n_out + rng.uniform(-0.1, 0.1)
        L = 0.0075 * rng.uniform(0.8, 1.15)
        W = 0.0024
        r0, z0 = 0.0026, HZ - 0.0095
        cfg = {
            "open": (math.radians(-30), math.radians(-60), r0),
            "closed": (math.radians(35), math.radians(-35), r0),
            "reflexed": (math.radians(-80), math.radians(-20), r0 * 0.9),
        }
        for k, (a0, bend, rr) in cfg.items():
            P = place(ribbon(L, W, a0, bend, cup=-0.4), (rr * math.cos(ang), rr * math.sin(ang), z0), ang)
            states[k].grid(P, q(2, 1), q(6, 3), 0)
    # small conical base joining stem and bracts
    for mb in states.values():
        mb.tube(lambda t: Vector((0, 0, -0.002 + (HZ - 0.0085) * t)), lambda t: 0.0016 + 0.0011 * t ** 2, q(14, 7), q(5, 2), 1)
    me = states["open"].build("Involucre", [m["bract"], m["stem"]])
    o = obj_from("Involucre", me)
    add_shape_key(o, "Closed", states["closed"].v)
    add_shape_key(o, "Reflexed", states["reflexed"].v)
    return o


def receptacle(m):
    mb = MB()
    mb.tube(lambda t: Vector((0, 0, HZ - 0.004 + 0.0045 * t)), lambda t: 0.0047 * math.sqrt(max(0.0, 1 - t ** 2.2)) + 1e-5, q(20, 8), q(8, 3), 0, cap=True, v_scale=1)
    return obj_from("Receptacle", mb.build("Receptacle", [m["receptacle"]]))


def seed_mesh(m, name="Seed", pappus_elev=(10, 26, 44), radius=0.0068, beak=0.0088):
    """One achene + beak + pappus parachute. Origin at achene base, axis +Z."""
    mb = MB()
    AL, AR = 0.0036, 0.00047

    def achR(t):
        return AR * (math.sin(math.pi * min(1, t * 1.05)) ** 0.7) * (1 - 0.35 * t) + 0.00005

    def achC(t):
        return Vector((0, 0, AL * t))

    na, nl = q(10, 4), q(12, 3)
    base = mb.tube(achC, achR, na, nl, 0)
    # ribs: push alternate vertices outward
    for j in range(nl + 1):
        for i in range(na):
            idx = base + j * na + i
            v = Vector(mb.v[idx])
            k = 1.18 if i % 2 == 0 else 0.92
            mb.v[idx] = (v.x * k, v.y * k, v.z)
    # beak
    mb.tube(lambda t: Vector((0, 0, AL + beak * t)), lambda t: 0.00009 + 0.00006 * (1 - t), q(5, 3), q(6, 1), 1)
    top = AL + beak
    # pappus: three cone layers sharing the radial filament texture
    for li, elev in enumerate(pappus_elev if not LOD else (14, 36)):
        e = math.radians(elev)
        rot_uv = li * 2 * math.pi / 3 + 0.4

        def P(s, t, e=e):
            # s -> angle, t -> radius
            a = (s + 1) * math.pi
            r = radius * (0.02 + 0.98 * t)
            z = top + r * math.tan(e) + 0.25 * radius * t * t * math.sin(e + 0.3)
            return Vector((r * math.cos(a), r * math.sin(a), z))

        def uvf(s, t, rot_uv=rot_uv):
            a = (s + 1) * math.pi + rot_uv
            rr = 0.5 * (0.02 + 0.98 * t) * 0.97
            return (0.5 + rr * math.cos(a), 0.5 + rr * math.sin(a))

        mb.grid(P, q(24, 10), q(4, 2), 2, uvfn=uvf)
    me = mb.build(name, [m["achene"], m["beak"], m["pappus"]])
    return me


def fib_dirs(n, max_polar_deg=150, rng=None):
    out = []
    cmax = math.cos(math.radians(max_polar_deg))
    for i in range(n):
        z = 1 - (i + 0.5) / n * (1 - cmax)
        r = math.sqrt(max(0, 1 - z * z))
        a = i * GOLDEN
        d = Vector((r * math.cos(a), r * math.sin(a), z))
        if rng:
            d = (d + Vector((rng.gauss(0, 0.03), rng.gauss(0, 0.03), rng.gauss(0, 0.03)))).normalized()
        out.append(d)
    return out


def seed_points(n=170, rng=None):
    """(location, quaternion) for each seed in an open clock, relative to the head origin."""
    res = []
    for d in fib_dirs(n, 152, rng):
        loc = Vector((d.x * 0.0040, d.y * 0.0040, HZ - 0.0002 + d.z * 0.0034))
        q = Vector((0, 0, 1)).rotation_difference(d)
        q = q @ Quaternion((0, 0, 1), rng.uniform(0, 6.28) if rng else 0)
        res.append((loc, q))
    return res


def stem(m, H=0.16, bend=0.012, r0=0.0021, r1=0.0016, name="Stem"):
    mb = MB()
    C = lambda t: Vector((bend * t * t, 0, H * t))
    mb.tube(C, lambda t: r0 + (r1 - r0) * t, q(12, 6), q(28, 10), 0)
    o = obj_from(name, mb.build(name, [m["stem"]]))
    tip = C(1.0)
    tan = (C(1.0) - C(0.98)).normalized()
    return o, tip, Vector((0, 0, 1)).rotation_difference(tan)


def leaf_obj(m, name, L, W, yaw, rng, mat_key="leaf", e0=None, droop=None):
    e0 = e0 if e0 is not None else math.radians(rng.uniform(28, 48))
    droop = droop if droop is not None else -math.radians(rng.uniform(40, 62))
    phase = rng.uniform(0, 6.28)
    base = ribbon(L, W, e0, droop, cup=0.0, droop_pow=1.1)

    def P(s, t):
        p = base(s, t)
        half = W / 2
        # V-fold along the midrib and a gentle wave along the margin
        fold = 0.28 * half * abs(s) * (1 - 0.6 * t)
        wave = 0.10 * half * math.sin(t * math.pi * 7 + phase + s) * abs(s) ** 1.5
        return Vector((p.x, p.y, p.z + fold + wave))

    mb = MB()
    mb.grid(place(P, (0, 0, 0.0015), yaw), q(6, 2), q(36, 14), 0)
    return obj_from(name, mb.build(name, [m[mat_key]]))


# ------------------------------------------------------------------ assemblies
def build_dandelion(m, rng, seeds="empties", seed_me=None, H=0.16, coll=None, prefix="",
                    n_leaves=8, leaf_len=0.085, stage="all"):
    """Returns the root empty. seeds: 'empties' (export), 'mesh' (render), 'none'."""
    root = empty(prefix + "Dandelion", coll=coll)
    ros = empty(prefix + "Rosette", root, coll=coll)
    for i in range(n_leaves):
        yaw = i * GOLDEN * 1.0 + rng.uniform(-0.2, 0.2)
        L = leaf_len * rng.uniform(0.7, 1.1) * (0.75 + 0.25 * (i % 3) / 2)
        lf = leaf_obj(m, prefix + f"Leaf_{i}", L, L * 0.26, yaw, rng, "leaf" if i % 2 == 0 else "leaf_b")
        if coll:
            bpy.context.scene.collection.objects.unlink(lf) if lf.name in bpy.context.scene.collection.objects else None
            coll.objects.link(lf) if lf.name not in coll.objects else None
        lf.parent = ros
    st, tip, q = stem(m, H=H, name=prefix + "Stem")
    st.parent = root
    head = empty(prefix + "Head", root, loc=tip, rot=q, coll=coll)
    stip = empty(prefix + "StemTip", root, loc=tip, coll=coll)
    if stage in ("all", "flower"):
        fh = flower_head(m, rng)
        fh.name = prefix + "FlowerHead"
        fh.parent = head
    inv = involucre(m, rng)
    inv.name = prefix + "Involucre"
    inv.parent = head
    rc = receptacle(m)
    rc.name = prefix + "Receptacle"
    rc.parent = head
    if seeds != "none":
        sh = empty(prefix + "SeedHead", head, coll=coll)
        for i, (loc, q2) in enumerate(seed_points(170, rng)):
            if seeds == "empties":
                e = empty(prefix + f"SeedPt_{i:03d}", sh, loc=loc, rot=q2, coll=coll)
            else:
                e = obj_from(prefix + f"Seed_{i:03d}", seed_me, sh, coll=coll)
                e.location = loc
                e.rotation_mode = "QUATERNION"
                e.rotation_quaternion = q2
    return root


def build_sprout(m, rng):
    root = empty("Sprout")
    hyp = MB()
    hyp.tube(lambda t: Vector((0.0006 * t * t, 0, 0.007 * t)), lambda t: 0.00042 - 0.0001 * t, 8, 8, 0, cap=True)
    h = obj_from("Hypocotyl", hyp.build("Hypocotyl", [m["hypocotyl"]]), root)
    top = (0.0006, 0, 0.007)
    for i, yaw in enumerate((0.15, math.pi + 0.15)):
        mb = MB()
        mb.grid(place(ribbon(0.0085, 0.0048, math.radians(32), math.radians(-25), cup=0.35), top, yaw), 4, 10, 0)
        obj_from(f"Cotyledon_{i}", mb.build(f"Cotyledon_{i}", [m["cotyledon"]]), root)
    for i, yaw in enumerate((math.pi / 2 + 0.3, -math.pi / 2 + 0.1)):
        L = 0.0105 if i == 0 else 0.0075
        mb = MB()
        mb.grid(place(ribbon(L, L * 0.42, math.radians(62), math.radians(-40), cup=0.3), (top[0], top[1], top[2] + 0.0003), yaw), 4, 14, 0)
        obj_from(f"TrueLeaf_{i}", mb.build(f"TrueLeaf_{i}", [m["leaf_young"]]), root)
    return root


def export_glb(path, objs_root, extra=None):
    bpy.ops.object.select_all(action="DESELECT")

    def sel(o):
        o.select_set(True)
        for c in o.children:
            sel(c)

    sel(objs_root)
    bpy.context.view_layer.objects.active = objs_root
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_morph=True,
        export_morph_normal=True,
        export_yup=True,
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_extras=False,
    )
