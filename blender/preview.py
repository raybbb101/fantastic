"""Cycles preview renders of the assets for visual checking.  Usage: preview.py <which> [res]"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import dlib  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build", "preview")
os.makedirs(OUT, exist_ok=True)


def setup(res=640, samples=48):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.transparent_max_bounces = 64
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.exposure = -0.7
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "MULTIPLE_SCATTERING"
    except Exception:
        pass
    sky.sun_elevation = math.radians(35)
    sky.sun_rotation = math.radians(140)
    nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.12
    # ground card
    bpy.ops.mesh.primitive_plane_add(size=4)
    g = bpy.context.object
    gm = bpy.data.materials.new("Ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.17, 0.14, 1)
    g.data.materials.append(gm)
    return sc


def cam(target, dist, elev=20, az=-60, lens=85):
    c = bpy.data.cameras.new("C")
    c.lens = lens
    c.clip_start = 0.001
    o = bpy.data.objects.new("C", c)
    bpy.context.scene.collection.objects.link(o)
    t = Vector(target)
    e, a = math.radians(elev), math.radians(az)
    o.location = t + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist
    o.rotation_euler = (t - o.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = o


def render(name):
    p = os.path.join(OUT, name + ".png")
    bpy.context.scene.render.filepath = p
    bpy.ops.render.render(write_still=True)
    print("wrote", p)


def set_key(obj_name, key, val):
    o = bpy.data.objects[obj_name]
    o.data.shape_keys.key_blocks[key].value = val


def main():
    which = sys.argv[-2] if len(sys.argv) > 2 and sys.argv[-1].isdigit() else sys.argv[-1]
    res = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 640
    dlib.reset()
    m = dlib.mats()
    setup(res)
    if which == "seed":
        me = dlib.seed_mesh(m)
        o = dlib.obj_from("Seed", me)
        o.location = (0, 0, 0.002)
        cam((0, 0, 0.012), 0.06, 12, -60, 85)
    elif which == "sprout":
        dlib.build_sprout(m, random.Random(3))
        cam((0, 0, 0.007), 0.07, 30, -70, 85)
    elif which in ("flower", "bud", "clock", "flowerclose", "clockclose", "budclose"):
        seed_me = dlib.seed_mesh(m)
        stage = "flower" if which in ("flower", "bud", "flowerclose", "budclose") else "clock"
        dlib.build_dandelion(m, random.Random(11), seeds="mesh" if stage == "clock" else "none", seed_me=seed_me, stage=stage)
        tip = bpy.data.objects["StemTip"].location
        if stage == "flower":
            if which.startswith("bud"):
                set_key("FlowerHead", "Closed", 1)
                set_key("Involucre", "Closed", 1)
            bpy.data.objects["Receptacle"].hide_render = True
        else:
            set_key("Involucre", "Reflexed", 1)
        if which.endswith("close"):
            cam(tip + Vector((0, 0, 0.011)), 0.13, 22, -60, 85)
        else:
            cam((0, 0, 0.08), 0.55, 18, -60, 60)
    render(which)


if __name__ == "__main__":
    main()
