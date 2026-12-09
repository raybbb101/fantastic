"""Sunflower assets: assets/sf_seed.glb, sf_sprout.glb, sunflower.glb (+ preview renders).

  ../bvenv/bin/python blender/build_sunflower.py [preview]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import dlib  # noqa: E402
import sflib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets")


def export(path, root):
    dlib.export_glb(path, root)
    print(os.path.basename(path), os.path.getsize(path) // 1024, "KB")


def main():
    dlib.reset()
    m = sflib.mats()
    root = dlib.empty("SfSeedRoot")
    s = dlib.obj_from("SfSeed", sflib.seed_mesh(m), root)
    export(os.path.join(OUT, "sf_seed.glb"), root)

    dlib.reset()
    m = sflib.mats()
    export(os.path.join(OUT, "sf_sprout.glb"), sflib.build_sprout(m, random.Random(3)))

    dlib.reset()
    m = sflib.mats()
    root = sflib.build_sunflower(m, random.Random(9))
    export(os.path.join(OUT, "sunflower.glb"), root)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "build", "sunflower.blend"))


def preview(which):
    sys.argv = [sys.argv[0], which]
    import preview as pv
    dlib.reset()
    m = sflib.mats()
    pv.setup(560, 32)
    if which == "sf":
        sflib.build_sunflower(m, random.Random(9))
        pv.cam((0, 0, 0.3), 1.2, 12, -100, 60)
    elif which == "sfhead":
        sflib.build_sunflower(m, random.Random(9))
        tip = bpy.data.objects["StemTip"].location
        pv.cam(tip + Vector((0, -0.04, 0)), 0.42, 10, -110, 85)
    elif which == "sfbud":
        sflib.build_sunflower(m, random.Random(9))
        for n in ("Petals", "Bracts"):
            bpy.data.objects[n].data.shape_keys.key_blocks["Closed"].value = 1
        tip = bpy.data.objects["StemTip"].location
        pv.cam(tip + Vector((0, -0.04, 0)), 0.42, 10, -110, 85)
    elif which == "sfsprout":
        sflib.build_sprout(m, random.Random(3))
        pv.cam((0, 0, 0.025), 0.16, 25, -70, 85)
    pv.render(which)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[-1].startswith("sf"):
        preview(sys.argv[-1])
    else:
        main()
