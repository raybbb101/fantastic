"""Renders the dreamlike dandelion meadow as a 360° equirectangular panorama (Cycles).

  ../bvenv/bin/python blender/build_field.py <width> <samples>

Writes blender/build/field_raw.exr (RGB = linear beauty, A = mist) and then
post-processes it (haze, bloom, grade) into assets/field.jpg.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402
import dlib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "build")
CAM_H = 0.8
MODE = os.environ.get("FIELD_MODE", "")
SUNF = MODE == "sunsky"  # sunflower summer backdrop
SKY = MODE in ("sky", "sunsky")  # backdrop only: nothing closer than NEAR_CUT
SUN_ROT = math.radians(150) if SUNF else math.radians(-30)
NEAR_CUT = 24.0
if SKY:
    CAM_H = 1.5
rng = random.Random(2024)


def noise2(x, y, seed=0, octaves=4):
    v, amp, f, tot = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        v += amp * math.sin(x * f * 0.9 + seed + 1.7 * o) * math.cos(y * f * 1.1 - seed * 0.7 + o)
        tot += amp
        amp *= 0.5
        f *= 2.03
    return v / tot


def terrain_z(x, y):
    r = math.hypot(x, y)
    a = math.atan2(y, x)
    near = 0.10 * noise2(x * 0.15, y * 0.15, 1.0) + 0.04 * noise2(x * 0.7, y * 0.7, 3.0)
    hills = (min(1, max(0, (r - 70) / 260)) ** 1.5) * (28 + 22 * noise2(math.cos(a) * 3, math.sin(a) * 3, 5.0, 5))
    return near + hills - 0.02 * max(0, 6 - r)


def move_tree(root, coll):
    def rec(o):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        for ch in o.children:
            rec(ch)
    rec(root)


def ground(m):
    rings = []
    r = 0.0
    radii = [0.0]
    while r < 900:
        r += max(0.08, r * 0.045)
        radii.append(r)
    seg = 256
    verts, faces = [(0, 0, terrain_z(0, 0))], []
    for ri, rr in enumerate(radii[1:]):
        for k in range(seg):
            a = 2 * math.pi * k / seg
            x, y = rr * math.cos(a), rr * math.sin(a)
            verts.append((x, y, terrain_z(x, y)))
    for k in range(seg):
        faces.append((0, 1 + k, 1 + (k + 1) % seg))
    for ri in range(len(radii) - 2):
        b0, b1 = 1 + ri * seg, 1 + (ri + 1) * seg
        for k in range(seg):
            k2 = (k + 1) % seg
            faces.append((b0 + k, b1 + k, b1 + k2, b0 + k2))
    me = bpy.data.meshes.new("Ground")
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    g = bpy.data.objects.new("Ground", me)
    bpy.context.scene.collection.objects.link(g)
    # vertex group for the grass (dense near the camera)
    vg = g.vertex_groups.new(name="grass")
    for i, v in enumerate(me.vertices):
        d = math.hypot(v.co.x, v.co.y)
        w = 1.0 if d < 6 else max(0.0, 1 - (d - 6) / 14)
        if w > 0:
            vg.add([i], w, "REPLACE")
    # ground material: meadow colour with procedural yellow/white flower specks far away
    mat = bpy.data.materials.new("Meadow")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.9
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.08
    n1.inputs["Detail"].default_value = 8
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.035, 0.09, 0.015, 1)
    ramp.color_ramp.elements[1].color = (0.13, 0.22, 0.04, 1)
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    # specks
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 9.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    sp = nt.nodes.new("ShaderNodeMath")
    sp.operation = "LESS_THAN"
    sp.inputs[1].default_value = 0.11
    nt.links.new(vor.outputs["Distance"], sp.inputs[0])
    colmix = nt.nodes.new("ShaderNodeMix")
    colmix.data_type = "RGBA"
    nt.links.new(sp.outputs[0], colmix.inputs[0])
    nt.links.new(ramp.outputs["Color"], colmix.inputs[6])
    pick = nt.nodes.new("ShaderNodeMix")
    pick.data_type = "RGBA"
    pick.inputs[6].default_value = (0.9, 0.55, 0.02, 1)
    pick.inputs[7].default_value = (0.8, 0.78, 0.7, 1)
    nt.links.new(vor.outputs["Color"], pick.inputs[0])
    nt.links.new(pick.outputs[2], colmix.inputs[7])
    nt.links.new(colmix.outputs[2], bsdf.inputs["Base Color"])
    g.data.materials.append(mat)
    # grass hair material
    gm = bpy.data.materials.new("Grass")
    gm.use_nodes = True
    nt = gm.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Subsurface Weight"].default_value = 0.0
    info = nt.nodes.new("ShaderNodeHairInfo")
    r1 = nt.nodes.new("ShaderNodeValToRGB")
    r1.color_ramp.elements[0].color = (0.05, 0.14, 0.02, 1)
    r1.color_ramp.elements[1].color = (0.30, 0.42, 0.06, 1)
    nt.links.new(info.outputs["Random"], r1.inputs["Fac"])
    dark = nt.nodes.new("ShaderNodeMix")
    dark.data_type = "RGBA"
    dark.blend_type = "MULTIPLY"
    nt.links.new(r1.outputs["Color"], dark.inputs[6])
    r2 = nt.nodes.new("ShaderNodeValToRGB")
    r2.color_ramp.elements[0].color = (0.25, 0.25, 0.25, 1)
    r2.color_ramp.elements[1].color = (1.15, 1.15, 0.9, 1)
    nt.links.new(info.outputs["Intercept"], r2.inputs["Fac"])
    nt.links.new(r2.outputs["Color"], dark.inputs[7])
    dark.inputs[0].default_value = 1.0
    nt.links.new(dark.outputs[2], b.inputs["Base Color"])
    b.inputs["Transmission Weight"].default_value = 0.15
    g.data.materials.append(gm)
    if SKY:
        return g
    mod = g.modifiers.new("grass", "PARTICLE_SYSTEM")
    ps = g.particle_systems[0]
    ps.vertex_group_density = "grass"
    p = ps.settings
    p.type = "HAIR"
    p.count = 220000
    p.hair_length = 0.15
    p.use_advanced_hair = True
    p.material = 2
    p.child_type = "INTERPOLATED"
    p.child_percent = 2
    p.rendered_child_count = 7
    p.child_length = 0.85
    p.child_length_threshold = 0.4
    p.clump_factor = 0.05
    p.roughness_1 = 0.03
    p.roughness_endpoint = 0.06
    p.roughness_2 = 0.04
    p.kink = "NO"
    p.factor_random = 0.15
    p.tangent_factor = 0.1
    p.root_radius = 1.0
    p.tip_radius = 0.0
    p.radius_scale = 0.0022
    p.display_step = 3
    p.render_step = 3
    ps.seed = 3
    return g


def make_variants(m):
    """Builds instanceable collections of flowering and seeding dandelions."""
    seed_me = dlib.seed_mesh(m, "SeedR")
    flowers, clocks = [], []
    for i in range(3):
        c = bpy.data.collections.new(f"VFlower{i}")
        root = dlib.build_dandelion(m, random.Random(100 + i), seeds="none", stage="flower",
                                    H=rng.uniform(0.13, 0.2), prefix=f"F{i}_", n_leaves=7)
        move_tree(root, c)
        flowers.append(c)
    for i in range(3):
        c = bpy.data.collections.new(f"VClock{i}")
        root = dlib.build_dandelion(m, random.Random(200 + i), seeds="mesh", seed_me=seed_me, stage="clock",
                                    H=rng.uniform(0.17, 0.24), prefix=f"C{i}_", n_leaves=6)
        inv = bpy.data.objects[f"C{i}_Involucre"]
        inv.data.shape_keys.key_blocks["Reflexed"].value = 1.0
        move_tree(root, c)
        clocks.append(c)
    return flowers, clocks, seed_me


def instance(coll, loc, yaw, scale, name):
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = coll
    e.location = loc
    e.rotation_euler = (rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06), yaw)
    e.scale = (scale, scale, scale)
    bpy.context.scene.collection.objects.link(e)
    return e


def scatter(flowers, clocks):
    n = 0
    # hero plants close to the viewer, scaled up for the dream feel
    hero = [(1.1, 20, "c", 3.2), (1.5, 75, "f", 3.0), (1.3, 150, "c", 3.4), (1.8, 210, "f", 2.8),
            (1.2, 260, "c", 3.0), (2.0, 320, "c", 3.6), (2.4, 110, "c", 3.3), (2.6, 185, "f", 3.1),
            (2.2, 290, "f", 2.9), (2.9, 40, "c", 3.5)]
    for d, ang, kind, s in ([] if SKY else hero):
        a = math.radians(ang)
        x, y = d * math.cos(a), d * math.sin(a)
        coll = rng.choice(clocks if kind == "c" else flowers)
        instance(coll, (x, y, terrain_z(x, y)), rng.uniform(0, 6.28), s, f"H{n}")
        n += 1
    # meadow: Poisson-ish random scatter with distance-dependent density
    for i in range(9000):
        d = 0.9 + 70 * (rng.random() ** 2.3)
        a = rng.uniform(0, 2 * math.pi)
        x, y = d * math.cos(a), d * math.sin(a)
        if d < 3.0 and rng.random() < 0.5:
            continue
        if SKY and d < NEAR_CUT:
            continue
        clock = rng.random() < 0.58
        coll = rng.choice(clocks if clock else flowers)
        s = rng.uniform(1.5, 2.6) if d < 12 else rng.uniform(1.8, 3.0)
        instance(coll, (x, y, terrain_z(x, y) - 0.01), rng.uniform(0, 6.28), s, f"M{n}")
        n += 1
    if SKY:
        for i in range(16000):
            d = NEAR_CUT + 110 * (rng.random() ** 1.4)
            a = rng.uniform(0, 2 * math.pi)
            x, y = d * math.cos(a), d * math.sin(a)
            coll = rng.choice(clocks if rng.random() < 0.55 else flowers)
            instance(coll, (x, y, terrain_z(x, y) - 0.01), rng.uniform(0, 6.28), rng.uniform(2.4, 3.4), f"S{n}")
            n += 1
    print("instances", n)


def floating_seeds(seed_me, m):
    glow = bpy.data.materials.new("PappusGlow")
    glow.use_nodes = True
    nt = glow.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = dlib.image("pappus.png")
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 0.6
    fl_me = seed_me.copy()
    fl_me.name = "SeedFloat"
    fl_me.materials[2] = glow
    for i in range(650):
        d = 0.6 + 14 * rng.random() ** 1.6
        if SKY:
            d = NEAR_CUT + 30 * rng.random()
        a = rng.uniform(0, 2 * math.pi)
        z = CAM_H + rng.uniform(-0.25, 1.2) + d * rng.uniform(-0.03, 0.25)
        o = bpy.data.objects.new(f"Float{i}", fl_me)
        o.location = (d * math.cos(a), d * math.sin(a), max(0.25, z))
        o.rotation_mode = "XYZ"
        o.rotation_euler = (rng.gauss(0, 0.35), rng.gauss(0, 0.35), rng.uniform(0, 6.28))
        s = rng.uniform(2.2, 3.6)
        o.scale = (s, s, s)
        bpy.context.scene.collection.objects.link(o)


def sunflower_field():
    import sflib
    sm = sflib.mats()
    cols = []
    for i in range(2):
        c = bpy.data.collections.new(f"VSun{i}")
        root = sflib.build_sunflower(sm, random.Random(300 + i), lod=True, n_leaves=7, prefix=f"S{i}_")
        move_tree(root, c)
        cols.append(c)
    face = math.pi - SUN_ROT  # head faces -Y locally; turn it towards the sun
    n = 0
    for i in range(14000):
        d = NEAR_CUT + 110 * (rng.random() ** 1.3)
        a = rng.uniform(0, 2 * math.pi)
        x, y = d * math.cos(a), d * math.sin(a)
        instance(rng.choice(cols), (x, y, terrain_z(x, y) - 0.01), face + rng.uniform(-0.35, 0.35), rng.uniform(3.0, 3.8), f"SF{n}")
        n += 1
    print("sunflowers", n)


def world():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("Sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "MULTIPLE_SCATTERING"
    except Exception:
        sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(36 if SUNF else 13)
    sky.sun_rotation = SUN_ROT
    sky.sun_size = math.radians(2.5)
    sky.altitude = 200
    sky.air_density = 1.2
    sky.aerosol_density = 3.0 if hasattr(sky, "aerosol_density") else 0
    try:
        sky.dust_density = 3.0
    except Exception:
        pass
    sky.ozone_density = 2.0
    # soft drifting clouds layered over the sky (dreamy pastel)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.2
    noise.inputs["Detail"].default_value = 10
    noise.inputs["Roughness"].default_value = 0.62
    mapn = nt.nodes.new("ShaderNodeMapping")
    mapn.inputs["Scale"].default_value = (1.0, 1.0, 3.5)
    nt.links.new(tc.outputs["Generated"], mapn.inputs["Vector"])
    nt.links.new(mapn.outputs["Vector"], noise.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    # clouds only above the horizon
    hmask = nt.nodes.new("ShaderNodeMapRange")
    hmask.inputs["From Min"].default_value = 0.02
    hmask.inputs["From Max"].default_value = 0.35
    nt.links.new(sep.outputs["Z"], hmask.inputs["Value"])
    cr = nt.nodes.new("ShaderNodeMapRange")
    cr.inputs["From Min"].default_value = 0.52
    cr.inputs["From Max"].default_value = 0.72
    nt.links.new(noise.outputs["Fac"], cr.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(cr.outputs["Result"], mul.inputs[0])
    nt.links.new(hmask.outputs["Result"], mul.inputs[1])
    cloud = nt.nodes.new("ShaderNodeMix")
    cloud.data_type = "RGBA"
    nt.links.new(mul.outputs[0], cloud.inputs[0])
    nt.links.new(sky.outputs[0], cloud.inputs[6])
    cloud.inputs[7].default_value = (3.2, 3.1, 3.0, 1) if SUNF else (2.2, 1.45, 1.35, 1)  # cloud colour
    nt.links.new(cloud.outputs[2], bg.inputs[0])
    bg.inputs[1].default_value = 1.0
    return sky


def camera():
    c = bpy.data.cameras.new("Pano")
    c.type = "PANO"
    c.panorama_type = "EQUIRECTANGULAR"
    c.clip_start = 0.02
    c.clip_end = 3000
    o = bpy.data.objects.new("Pano", c)
    bpy.context.scene.collection.objects.link(o)
    o.location = (0, 0, CAM_H + terrain_z(0, 0))
    # equirect camera looking along +X at the horizon; Y up in the image
    o.rotation_euler = (math.radians(90), 0, math.radians(-90))
    bpy.context.scene.camera = o
    return o


def compositor():
    sc = bpy.context.scene
    sc.view_layers[0].use_pass_mist = True
    sc.world.mist_settings.start = 2.0
    sc.world.mist_settings.depth = 250.0
    sc.world.mist_settings.falloff = "QUADRATIC"
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = ng
    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.scene = sc
    sa = ng.nodes.new("CompositorNodeSetAlpha")
    sa.inputs["Type"].default_value = "Replace Alpha"
    out = ng.nodes.new("NodeGroupOutput")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    ng.links.new(rl.outputs["Image"], sa.inputs[0])
    ng.links.new(rl.outputs["Mist"], sa.inputs[1])
    ng.links.new(sa.outputs[0], out.inputs[0])


def render(width, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.transmission_bounces = 4
    sc.cycles.transparent_max_bounces = 48
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 1.0
    sc.cycles.use_auto_tile = True
    sc.render.threads_mode = "AUTO"
    sc.render.resolution_x = width
    sc.render.resolution_y = width // 2
    sc.render.film_transparent = False
    sc.render.hair_type = "STRIP"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "16"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.filepath = os.path.join(BUILD, MODE + "_raw.exr" if SKY else "field_raw.exr")
    bpy.ops.render.render(write_still=True)


def main():
    width = int(sys.argv[-2])
    samples = int(sys.argv[-1])
    dlib.reset()
    m = dlib.mats()
    ground(m)
    if SUNF:
        sunflower_field()
    else:
        flowers, clocks, seed_me = make_variants(m)
        scatter(flowers, clocks)
        floating_seeds(seed_me, m)
    world()
    camera()
    compositor()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BUILD, "field.blend"))
    render(width, samples)


if __name__ == "__main__":
    main()
