"""Builds the real-time glTF assets used by the AR app.

  ../bvenv/bin/python blender/build_assets.py

Outputs assets/seed.glb, assets/sprout.glb, assets/dandelion.glb
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import dlib  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
os.makedirs(OUT, exist_ok=True)


def main():
    # --- seed
    dlib.reset()
    m = dlib.mats()
    me = dlib.seed_mesh(m, "Seed")
    root = dlib.empty("SeedRoot")
    s = dlib.obj_from("Seed", me, root)
    dlib.export_glb(os.path.join(OUT, "seed.glb"), root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(__file__), "build", "seed.blend"))

    # --- sprout
    dlib.reset()
    m = dlib.mats()
    root = dlib.build_sprout(m, random.Random(3))
    dlib.export_glb(os.path.join(OUT, "sprout.glb"), root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(__file__), "build", "sprout.blend"))

    # --- full plant (seed positions as empties; the app instances seed.glb on them)
    dlib.reset()
    m = dlib.mats()
    root = dlib.build_dandelion(m, random.Random(11), seeds="empties")
    dlib.export_glb(os.path.join(OUT, "dandelion.glb"), root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(__file__), "build", "dandelion.blend"))
    for f in ("seed.glb", "sprout.glb", "dandelion.glb"):
        p = os.path.join(OUT, f)
        print(f, os.path.getsize(p) // 1024, "KB")


if __name__ == "__main__":
    main()
