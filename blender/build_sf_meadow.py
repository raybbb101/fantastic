"""Sunflower dream-field assets: assets/sf_meadow.glb (SunflowerPlant) and assets/sf_billboards.png."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
import dlib  # noqa: E402
import sflib  # noqa: E402
from build_meadow import merge  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets")


def export():
    dlib.reset()
    m = sflib.mats()
    root = sflib.build_sunflower(m, random.Random(31), lod=True, n_leaves=8)
    plant = merge(root, "SunflowerPlant")
    plant.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "sf_meadow.glb"), export_format="GLB", use_selection=True,
                              export_yup=True, export_image_format="AUTO", export_morph=False)
    print("SunflowerPlant", len(plant.data.polygons), "faces", os.path.getsize(os.path.join(OUT, "sf_meadow.glb")) // 1024, "KB")


def billboards():
    cells = []
    for seed in (41, 42):
        for side in ("front", "back"):
            dlib.reset()
            m = sflib.mats()
            sflib.build_sunflower(m, random.Random(seed), lod=False, n_leaves=9)
            sc = bpy.context.scene
            sc.render.engine = "CYCLES"
            sc.cycles.samples = 24
            sc.cycles.use_denoising = True
            sc.render.film_transparent = True
            sc.render.resolution_x, sc.render.resolution_y = 512, 1024
            sc.view_settings.view_transform = "Standard"
            sc.view_settings.exposure = -0.8
            w = bpy.data.worlds.new("W")
            sc.world = w
            w.use_nodes = True
            sky = w.node_tree.nodes.new("ShaderNodeTexSky")
            try:
                sky.sky_type = "MULTIPLE_SCATTERING"
            except Exception:
                pass
            sky.sun_elevation = math.radians(36)
            sky.sun_rotation = math.radians(180)  # sun in front of the flower (-Y)
            w.node_tree.links.new(sky.outputs[0], w.node_tree.nodes["Background"].inputs[0])
            w.node_tree.nodes["Background"].inputs[1].default_value = 0.12
            cam = bpy.data.cameras.new("C")
            cam.type = "ORTHO"
            cam.ortho_scale = 0.72
            co = bpy.data.objects.new("C", cam)
            sc.collection.objects.link(co)
            y = -2.0 if side == "front" else 2.0
            co.location = (0.0, y, 0.36)
            co.rotation_euler = (math.radians(90), 0, 0 if side == "front" else math.radians(180))
            sc.camera = co
            p = os.path.join(HERE, "build", f"sfbb_{seed}_{side}.png")
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            cells.append(p)
    atlas = Image.new("RGBA", (512 * 4, 1024), (0, 0, 0, 0))
    for i, p in enumerate(cells):
        im = Image.open(p).convert("RGBA")
        rgb, a = im.convert("RGB"), im.getchannel("A")
        bleed = rgb.filter(ImageFilter.MaxFilter(5))
        rgb = Image.composite(rgb, bleed, a.point(lambda v: 255 if v > 8 else 0))
        rgb.putalpha(a)
        atlas.paste(rgb, (512 * i, 0))
    atlas.save(os.path.join(OUT, "sf_billboards.png"), optimize=True)
    print("sf_billboards.png", os.path.getsize(os.path.join(OUT, "sf_billboards.png")) // 1024, "KB")


if __name__ == "__main__":
    export()
    if "nobb" not in sys.argv:
        billboards()
