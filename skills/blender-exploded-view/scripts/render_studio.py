"""Cycles product studio, invoked from Blender on the original model.blend.
See references/studio.md. Units in Blender are metres. No network or preferences writes.
"""
import argparse
import json
import math
import shutil
import sys
from pathlib import Path

import bpy
from mathutils import Vector

parser = argparse.ArgumentParser()
parser.add_argument("out", type=Path)
parser.add_argument("views", nargs="*", default=["iso", "exploded"])
parser.add_argument("--samples", type=int, default=128)
parser.add_argument("--size", type=int, default=2000)
parser.add_argument("--height", type=int)
parser.add_argument("--hdri", type=Path)
parser.add_argument("--rotation", type=float, default=65)
parser.add_argument("--exposure", type=float, default=0)
parser.add_argument("--theme", choices=["slate", "pearl"], default="slate")
parser.add_argument("--transparent", action="store_true")
parser.add_argument("--save", action="store_true")
parser.add_argument("--cpu", action="store_true")
parser.add_argument("--hide", default="", help="Comma-separated part IDs to remove for cutaways")
parser.add_argument("--label", default="studio")
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
folder = args.out.resolve()
meta = json.loads((folder / "parts.json").read_text(encoding="utf-8"))
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.render.resolution_x = args.size
sc.render.resolution_y = args.height or args.size
sc.render.resolution_percentage = 100
sc.render.film_transparent = args.transparent
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA" if args.transparent else "RGB"
sc.render.use_persistent_data = True
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = args.exposure
cy = sc.cycles
cy.device = "CPU"
if not args.cpu:
    pref = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            pref.compute_device_type = backend
            pref.refresh_devices()
        except (TypeError, RuntimeError):
            continue
        if any(d.type == backend for d in pref.devices):
            for device in pref.devices:
                device.use = device.type == backend
            cy.device = "GPU"
            print("STUDIO", backend, [d.name for d in pref.devices if d.use])
            break
cy.samples = args.samples
cy.use_adaptive_sampling = True
cy.adaptive_min_samples = min(16, args.samples)
cy.adaptive_threshold = .012 if args.samples >= 64 else .045
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
cy.denoising_prefilter = "ACCURATE"
cy.max_bounces = 9
cy.diffuse_bounces = 4
cy.glossy_bounces = 5
cy.sample_clamp_indirect = 8

def node(tree, kind, x, y):
    n = tree.nodes.new("ShaderNode" + kind)
    n.location = (x, y)
    return n

def finish(mat, kind):
    # Vary roughness and relief at different physical wavelengths. Keep paint pigment intact.
    if kind not in ("machined", "enamel", "rubber", "cast"):
        return
    tree = mat.node_tree
    bs = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bs or bs.inputs["Normal"].is_linked or bs.inputs["Roughness"].is_linked:
        return
    polished = kind == "machined"
    tex = node(tree, "TexCoord", -1250, 0)
    vec = tex.outputs["Object"]
    if polished:
        scale = node(tree, "VectorMath", -1040, -260)
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = (1, .09, .09)
        tree.links.new(vec, scale.inputs[0])
        vec = scale.outputs[0]
    grain = node(tree, "TexNoise", -810, -320)
    tree.links.new(vec, grain.inputs["Vector"])
    grain.inputs["Scale"].default_value = dict(machined=5600, enamel=1150, cast=880, rubber=2400)[kind]
    grain.inputs["Detail"].default_value = 2.5
    bump = node(tree, "Bump", -490, -350)
    bump.inputs["Distance"].default_value = dict(machined=.000009, enamel=.00019, cast=.00025, rubber=.000045)[kind]
    bump.inputs["Strength"].default_value = .28
    tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    variation = node(tree, "TexNoise", -810, 120)
    tree.links.new(tex.outputs["Object"], variation.inputs["Vector"])
    variation.inputs["Scale"].default_value = 85 if polished else 160
    variation.inputs["Detail"].default_value = 4
    spread = node(tree, "MapRange", -490, 100)
    r = bs.inputs["Roughness"].default_value
    spread.inputs["To Min"].default_value = max(.045, r-.115)
    spread.inputs["To Max"].default_value = min(1, r+.115)
    tree.links.new(variation.outputs["Fac"], spread.inputs[0])
    tree.links.new(spread.outputs[0], bs.inputs["Roughness"])

for mat in bpy.data.materials:
    if mat.node_tree:
        finish(mat, meta.get("materials", {}).get(mat.name, {}).get("finish"))

world = sc.world = bpy.data.worlds.new("Studio environment")
world.use_nodes = True
tree = world.node_tree
bg = next(n for n in tree.nodes if n.type == "BACKGROUND")
env = args.hdri or next((Path(s.path) for s in bpy.context.preferences.studio_lights if s.name == "studio.exr"), None)
if args.hdri and not env.is_file():
    raise FileNotFoundError(env)
if env and env.is_file():
    t = node(tree,"TexEnvironment",-380,0)
    t.image = bpy.data.images.load(str(env.resolve()))
    t.image.pack()
    # Only redistribute Blender's bundled CC0 studio, never a custom environment.
    if args.hdri is None:
        shutil.copyfile(env, folder / "studio-light.exr")
    # Preserve the loader's scene-linear radiance color space.
    coord = node(tree, "TexCoord", -940, 0)
    mapping = node(tree, "Mapping", -690, 0)
    mapping.inputs["Rotation"].default_value.z = math.radians(args.rotation)
    tree.links.new(coord.outputs["Generated"], mapping.inputs[0])
    tree.links.new(mapping.outputs[0], t.inputs[0])
    tree.links.new(t.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = .29
else:
    print("STUDIO no bundled HDRI, using softboxes and neutral ambient")
    bg.inputs["Color"].default_value = (.14,.16,.20,1)

parts = {p["id"]: sc.objects[p["id"]] for p in meta["parts"]}
home = {k:o.location.copy() for k,o in parts.items()}
delta = {p["id"]:Vector((x,-z,y))*.001 for p in meta["parts"] for x,y,z in [p["explode"]]}
for k in filter(None, args.hide.split(",")):
    parts[k].hide_render = True
visible = [o for o in parts.values() if not o.hide_render]
if not visible:
    raise ValueError("No visible components")
def bounds():
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in visible for c in o.bound_box]
    a, b = [Vector([op(v[i] for v in pts) for i in range(3)]) for op in (min,max)]
    return pts, a, b

# Remove the HDR panorama from direct camera rays at very low viewing angles.
output = next(n for n in tree.nodes if n.type == "OUTPUT_WORLD")
output.location = (720,0)
path = node(tree, "LightPath", 0, 330)
mix = node(tree, "MixShader", 490, 0)
wall = node(tree, "Background", 230, -180)
wall.inputs[0].default_value = (.009,.012,.017,1) if args.theme=="slate" else (.36,.38,.42,1)
tree.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
tree.links.new(bg.outputs[0], mix.inputs[1])
tree.links.new(wall.outputs[0], mix.inputs[2])
tree.links.new(mix.outputs[0], output.inputs[0])

def item(name, data):
    o = bpy.data.objects.new(name, data)
    sc.collection.objects.link(o)
    return o
cam = sc.camera = item("Product camera", bpy.data.cameras.new("Studio 78mm"))
cam.data.lens = 78
cam.data.sensor_fit = "HORIZONTAL"
lights = []
for name, offset, width, height, power, tint in [
    ("Large key", (-.55,-.66,1.05), 1.1,.73, 18,(1,.924,.844)),
    ("Edge strip", (.20,.70,.69), 1.28,.19, 23,(.75,.86,1)),
    ("Right card", (1.0,-.17,.38), .32,.78, 7,(.88,.94,1)),
    ("Left edge", (-1,.28,.29), .16,.77, 6,(.72,.83,1)),
    ("Front fill", (0,-1.24,.21), 1.22,.43, 3,(1,.95,.9))]:
    lamp = bpy.data.lights.new(name,"AREA")
    lamp.shape, lamp.color = "RECTANGLE", tint
    lights.append((item(name,lamp),Vector(offset),width,height,power))
bpy.ops.mesh.primitive_plane_add(size=1)
floor = bpy.context.object
floor.name = "Seamless studio floor"
floor.is_shadow_catcher = args.transparent
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True
fb = next(n for n in fm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
fb.inputs["Base Color"].default_value = (.031,.042,.058,1) if args.theme=="slate" else (.65,.685,.74,1)
fb.inputs["Roughness"].default_value = .55 if args.theme=="slate" else .65
floor.data.materials.append(fm)
view_angles = dict(iso=(35,22), exploded=(28,19), front=(0,8), back=(180,15), side=(90,8), top=(0,89))
for key in args.views:
    exploded = key=="exploded" or key.startswith("exploded:")
    for k,o in parts.items():
        o.location = home[k] + delta[k] * int(exploded)
    pts, low, high = bounds()
    scale = max(high-low)
    center = (high+low)/2
    floor.scale = (scale*250,)*3
    floor.location = (center.x,center.y,low.z-scale*.0001)
    for light,offset,w,h,energy in lights:
        light.location = center+offset*scale
        light.rotation_euler = (-offset).to_track_quat('-Z','Y').to_euler()
        light.data.size,light.data.size_y = scale*w,scale*h
        light.data.energy = energy*scale**2
    angles = view_angles[key] if key in view_angles else map(float,key.split(":")[-1].split(","))
    az,el = map(math.radians,angles)
    direction = Vector((math.sin(az)*math.cos(el),-math.cos(az)*math.cos(el),math.sin(el)))
    rot = (-direction).to_track_quat("-Z","Y")
    # Fit every projected corner, with positive depth margin for near-side parts.
    u,v = rot @ Vector((1,0,0)), rot @ Vector((0,1,0))
    aspect = sc.render.resolution_x / sc.render.resolution_y
    tan_x = cam.data.sensor_width/(2*cam.data.lens)
    local = [p-center for p in pts]
    dist = max(p.dot(direction) + 1.095*max(abs(p.dot(u)),aspect*abs(p.dot(v)))/tan_x for p in local)
    cam.location = center + direction*dist
    cam.rotation_euler = rot.to_euler()
    cam.data.clip_start,cam.data.clip_end = scale*.001, dist+scale*150
    stem = folder / (args.label+"_"+key.replace(":","_").replace(",","_"))
    sc.render.filepath = str(stem)+".png"
    if args.save:
        bpy.ops.object.select_all(action='DESELECT')
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == 'VIEW_3D':
                    view = area.spaces.active
                    view.clip_start = scale * .001
                    view.overlay.show_overlays = False
                    view.region_3d.view_perspective = "CAMERA"
                    view.region_3d.view_location = center
                    view.region_3d.view_distance = dist
        bpy.ops.wm.save_as_mainfile(filepath=str(stem)+".blend",copy=True)
    bpy.ops.render.render(write_still=True)
    print("STUDIO",sc.render.filepath)
