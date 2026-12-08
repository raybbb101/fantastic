"""Renders the app icon (a dandelion clock against a warm evening sky) with Cycles.

  ../bvenv/bin/python blender/build_icon.py
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402
import dlib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    dlib.reset()
    m = dlib.mats()
    seed_me = dlib.seed_mesh(m)
    dlib.build_dandelion(m, random.Random(11), seeds="mesh", seed_me=seed_me, stage="clock", n_leaves=0)
    bpy.data.objects["Involucre"].data.shape_keys.key_blocks["Reflexed"].value = 1
    tip = bpy.data.objects["StemTip"].location.copy()
    head = tip + Vector((0, 0, dlib.HZ))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 40
    sc.cycles.use_denoising = True
    sc.cycles.transparent_max_bounces = 64
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.exposure = -0.3
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    sky = w.node_tree.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "MULTIPLE_SCATTERING"
    except Exception:
        pass
    sky.sun_elevation = math.radians(12)
    sky.sun_rotation = math.radians(200)
    w.node_tree.links.new(sky.outputs[0], w.node_tree.nodes["Background"].inputs[0])
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.15
    c = bpy.data.cameras.new("C")
    c.lens = 100
    c.clip_start = 0.001
    o = bpy.data.objects.new("C", c)
    sc.collection.objects.link(o)
    o.location = head + Vector((0.0, -0.17, 0.0))
    o.rotation_euler = (head - o.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = o
    out = os.path.join(HERE, "build", "icon_raw.png")
    sc.render.filepath = out
    bpy.ops.render.render(write_still=True)

    fg = Image.open(out).convert("RGBA")
    S = 1024

    def background():
        bg = Image.new("RGB", (S, S))
        px = bg.load()
        for y in range(S):
            t = y / (S - 1)
            top = (52, 86, 140)
            mid = (240, 170, 120)
            bot = (60, 92, 34)
            if t < 0.62:
                k = t / 0.62
                col = tuple(int(top[i] + (mid[i] - top[i]) * k ** 1.4) for i in range(3))
            else:
                k = (t - 0.62) / 0.38
                col = tuple(int(mid[i] + (bot[i] - mid[i]) * min(1, k * 2.5)) for i in range(3))
            for x in range(S):
                px[x, y] = col
        glow = Image.new("L", (S, S), 0)
        ImageDraw.Draw(glow).ellipse([S * 0.18, S * 0.12, S * 0.82, S * 0.76], fill=150)
        glow = glow.filter(ImageFilter.GaussianBlur(S * 0.08))
        bg = Image.composite(Image.new("RGB", (S, S), (255, 232, 180)), bg, glow)
        return bg.convert("RGBA")

    def compose(scale, name, size):
        bg = background()
        f = fg.resize((int(S * scale), int(S * scale)), Image.LANCZOS)
        off = ((S - f.width) // 2, (S - f.height) // 2 + int(S * 0.02))
        bg.alpha_composite(f, off)
        im = bg.convert("RGB").resize((size, size), Image.LANCZOS)
        im.save(os.path.join(ROOT, "icons", name), optimize=True)

    os.makedirs(os.path.join(ROOT, "icons"), exist_ok=True)
    compose(1.0, "icon-512.png", 512)
    compose(1.0, "icon-192.png", 192)
    compose(0.74, "maskable-512.png", 512)
    print("icons written")


if __name__ == "__main__":
    main()
