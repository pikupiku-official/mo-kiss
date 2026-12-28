"""Blender pass for a single held frame. The handset matte includes finger occlusion."""
from pathlib import Path
import bpy

scene = bpy.context.scene
root = Path(bpy.data.filepath).parent
folder = root / "hand-test"
folder.mkdir(exist_ok=True)
hand = bpy.data.collections['01   Grip']
body = bpy.data.collections['02   F501i']
assert scene.render.resolution_x == 640 and scene.render.resolution_y == 480
scene.render.film_transparent = True
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.file_format = 'PNG'
scene.render.resolution_percentage = 200

def render(stem):
    scene.render.filepath = str(folder / (stem + ".png"))
    bpy.ops.render.render(write_still=True)

render("grip-guide")
scene.render.resolution_percentage = 100
for obj in hand.objects:
    if not obj.hide_render:
        obj.is_holdout = True
render("phone-mask")
hand.hide_render = True
render("phone-only")
