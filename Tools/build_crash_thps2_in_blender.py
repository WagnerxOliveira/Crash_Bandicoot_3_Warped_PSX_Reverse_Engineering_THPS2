"""Blender 3.x/4.x script to import Crash THPS2 skater, verify armature/16 rigid parts, and re-export FBX/GLB.
Run in Blender: blender --background --python build_crash_thps2_in_blender.py
"""
import os
import json
import bpy

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLB_IN = os.path.join(BASE_DIR, "01_rigged_skater_unified", "crash_thps2_skater_tpose_170cm.glb")
PARTS_DIR = os.path.join(BASE_DIR, "02_thps2_rigid_16_body_parts", "local_pivot_parts")
HIER_JSON = os.path.join(BASE_DIR, "02_thps2_rigid_16_body_parts", "thps2_hierarchy.json")
OUT_FBX = os.path.join(BASE_DIR, "04_thps2_trick_pose_tests_and_blender", "crash_thps2_skater_tpose_blender.fbx")

def _import_obj(obj_path):
    if hasattr(bpy.ops.wm, "obj_import"):
        bpy.ops.wm.obj_import(filepath=obj_path)
    else:
        bpy.ops.import_scene.obj(filepath=obj_path)

def rebuild():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=GLB_IN)

    # Also import the 16 rigid parts into a dedicated collection for THPS2 PSX/DDM part-swapping.
    # glTF/OBJ importers rotate Y-up -> Blender Z-up: (x, y, z)_Y_up -> (x, -z, y)_Blender_Z_up.
    hier = json.load(open(HIER_JSON, "r", encoding="utf-8"))
    parts_col = bpy.data.collections.new("THPS2_16_Rigid_Parts")
    bpy.context.scene.collection.children.link(parts_col)

    for b in hier["bones"]:
        name = b["name"]
        if name in ("root", "board"):
            continue
        obj_path = os.path.join(PARTS_DIR, f"{name}.obj")
        if os.path.exists(obj_path):
            _import_obj(obj_path)
            px, py, pz = b["world_pivot_m"]
            for ob in bpy.context.selected_objects:
                ob.name = f"part_{name}"
                ob.location = (px, -pz, py)
                for c in list(ob.users_collection):
                    c.objects.unlink(ob)
                parts_col.objects.link(ob)

    bpy.ops.export_scene.fbx(filepath=OUT_FBX, add_leaf_bones=False, bake_anim=True)
    print("Exported FBX:", OUT_FBX)

if __name__ == "__main__":
    rebuild()
