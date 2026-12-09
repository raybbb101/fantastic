"""Real-time 3D dream meadow assets (low-poly plants, grass, billboards).

  ../bvenv/bin/python blender/build_meadow.py

Outputs assets/meadow.glb (ClockPlant, FlowerPlant, Rosette, GrassClump),
assets/billboards.png (far plants, rendered in Cycles) and assets/ground.jpg.
"""
import math
import os
import random
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from PIL import Image  # noqa: E402
import dlib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets")


def tree(o):
    yield o
    for c in o.children:
        yield from tree(c)


def merge(root, name):
    """Bake a hierarchy (with current shape-key mix) into one mesh object."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    inv = root.matrix_world.inverted()
    bm = bmesh.new()
    mats, index = [], {}
    for o in tree(root):
        if o.type != "MESH":
            continue
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(inv @ o.matrix_world)
        for p in me.polygons:
            mname = me.materials[p.material_index].name
            if mname not in index:
                index[mname] = len(mats)
                mats.append(bpy.data.materials[mname])
            p.material_index = index[mname]
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    out = bpy.data.meshes.new(name)
    bm.to_mesh(out)
    bm.free()
    for m in mats:
        out.materials.append(m)
    for p in out.polygons:
        p.use_smooth = True
    for o in list(tree(root)):
        bpy.data.objects.remove(o)
    ob = bpy.data.objects.new(name, out)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def grass_clump(m, rng):
    mat = dlib.material("Grass", "grass.png", rough=0.5, alpha=True)
    mb = dlib.MB()
    for i in range(16):
        L = rng.uniform(0.10, 0.26)
        W = rng.uniform(0.004, 0.007)
        yaw = rng.uniform(0, 6.28)
        r = rng.uniform(0, 0.03)
        a0 = math.radians(rng.uniform(62, 86))
        bend = -math.radians(rng.uniform(15, 55))
        P = dlib.place(dlib.ribbon(L, W, a0, bend, cup=0.3, twist=rng.uniform(-0.6, 0.6)),
                       (r * math.cos(yaw), r * math.sin(yaw), 0), yaw)
        mb.grid(P, 1, 5, 0)
    ob = bpy.data.objects.new("GrassClump", mb.build("GrassClump", [mat]))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rosette(m, rng):
    root = dlib.empty("RosetteRoot")
    for i in range(6):
        yaw = i * dlib.GOLDEN + rng.uniform(-0.2, 0.2)
        L = 0.085 * rng.uniform(0.75, 1.1)
        lf = dlib.leaf_obj(m, f"RL{i}", L, L * 0.26, yaw, rng, "leaf" if i % 2 == 0 else "leaf_b")
        lf.parent = root
    return merge(root, "Rosette")


def export():
    dlib.reset()
    dlib.LOD = True
    m = dlib.mats()
    seed_me = dlib.seed_mesh(m, "SeedLow")
    c = dlib.build_dandelion(m, random.Random(5), seeds="mesh", seed_me=seed_me, stage="clock", n_leaves=0, H=0.18)
    bpy.data.objects["Involucre"].data.shape_keys.key_blocks["Reflexed"].value = 1
    clock = merge(c, "ClockPlant")
    f = dlib.build_dandelion(m, random.Random(6), seeds="none", stage="flower", n_leaves=0, H=0.15)
    bpy.data.objects["Receptacle"].hide_set(True)
    bpy.data.objects.remove(bpy.data.objects["Receptacle"])
    flower = merge(f, "FlowerPlant")
    ros = rosette(m, random.Random(7))
    grass = grass_clump(m, random.Random(8))
    for o in (clock, flower, ros, grass):
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "meadow.glb"), export_format="GLB", use_selection=True,
                              export_yup=True, export_image_format="AUTO", export_morph=False)
    for o in (clock, flower, ros, grass):
        print(o.name, len(o.data.polygons), "faces")
    print("meadow.glb", os.path.getsize(os.path.join(OUT, "meadow.glb")) // 1024, "KB")
    shutil.copy(os.path.join(dlib.TEX, "ground.jpg"), os.path.join(OUT, "ground.jpg"))


def billboards():
    """Side views of a seed clock and a flower, used as camera-facing cards in the distance."""
    cells = []
    for kind, yaw, seed in (("clock", 0, 21), ("clock", 70, 22), ("flower", 0, 23), ("flower", 50, 24)):
        dlib.reset()
        dlib.LOD = False
        m = dlib.mats()
        seed_me = dlib.seed_mesh(m)
        root = dlib.build_dandelion(m, random.Random(seed), seeds="mesh" if kind == "clock" else "none",
                                    seed_me=seed_me, stage="clock" if kind == "clock" else "flower", n_leaves=0,
                                    H=0.18 if kind == "clock" else 0.15)
        if kind == "clock":
            bpy.data.objects["Involucre"].data.shape_keys.key_blocks["Reflexed"].value = 1
            # thinner fluff so the card stays see-through like a real clock
            nt = bpy.data.materials["Pappus"].node_tree
            tex = [n for n in nt.nodes if n.type == "TEX_IMAGE"][0]
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = 0.45
            nt.links.new(tex.outputs["Alpha"], mul.inputs[0])
            nt.links.new(mul.outputs[0], nt.nodes["Principled BSDF"].inputs["Alpha"])
        else:
            bpy.data.objects["Receptacle"].hide_render = True
        root.rotation_euler = (0, 0, math.radians(yaw))
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 24
        sc.cycles.use_denoising = True
        sc.cycles.transparent_max_bounces = 48
        sc.render.film_transparent = True
        sc.render.resolution_x, sc.render.resolution_y = 384, 1024
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.exposure = -0.6
        w = bpy.data.worlds.new("W")
        sc.world = w
        w.use_nodes = True
        sky = w.node_tree.nodes.new("ShaderNodeTexSky")
        try:
            sky.sky_type = "MULTIPLE_SCATTERING"
        except Exception:
            pass
        sky.sun_elevation = math.radians(20)
        sky.sun_rotation = math.radians(120)
        w.node_tree.links.new(sky.outputs[0], w.node_tree.nodes["Background"].inputs[0])
        w.node_tree.nodes["Background"].inputs[1].default_value = 0.14
        cam = bpy.data.cameras.new("C")
        cam.type = "ORTHO"
        cam.ortho_scale = 0.235
        co = bpy.data.objects.new("C", cam)
        sc.collection.objects.link(co)
        co.location = (0.006, -1.0, 0.1175)
        co.rotation_euler = (math.radians(90), 0, 0)
        sc.camera = co
        p = os.path.join(HERE, "build", f"bb_{kind}_{yaw}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        cells.append(p)
    atlas = Image.new("RGBA", (384 * 4, 1024), (0, 0, 0, 0))
    for i, p in enumerate(cells):
        im = Image.open(p).convert("RGBA")
        # bleed colour into transparent pixels so mipmaps don't get dark fringes
        rgb = im.convert("RGB")
        a = im.getchannel("A")
        from PIL import ImageFilter
        bleed = rgb.filter(ImageFilter.MaxFilter(5))
        rgb = Image.composite(rgb, bleed, a.point(lambda v: 255 if v > 8 else 0))
        rgb.putalpha(a)
        atlas.paste(rgb, (384 * i, 0))
    atlas.save(os.path.join(OUT, "billboards.png"), optimize=True)
    print("billboards.png", os.path.getsize(os.path.join(OUT, "billboards.png")) // 1024, "KB")


if __name__ == "__main__":
    export()
    if "nobb" not in sys.argv:
        billboards()
