"""Export the /city hero view from the current scene file (v09): a culled, AO-baked raw glb plus hero_props.json.

Run it headless (the default and the only tested way; see README "Hero export"):
    node -e '<see README: writes build/hero/plan_blimps.json>'     (once per plan change; Blender has no node)
    flatpak run --command=blender org.blender.Blender --factory-startup -b ../Atlantian_plaza_blockout-v12.blend \
      --python-expr 'G="'$PWD'/"; exec(open(G+"export_hero.py").read(), {"__name__":"eh","__file__":G+"export_hero.py","OUT_DIR":G+"build/hero/"})'

A run inside the live Blender session (exec through the Blender MCP) is unverified: a related temp_override
pattern segfaulted Blender 5.2, and a crash loses unsaved work. run() refuses it unless the exec globals carry
"ALLOW_LIVE": True, which should only be passed after the user has saved and opted in.

The opened .blend must be BLEND (default Atlantian_plaza_blockout-v12.blend, compared by file name); export
another with the exec global "BLEND" or the env var HERO_BLEND, e.g. HERO_BLEND=Atlantian_plaza_blockout-v05.blend.

Writes OUT_DIR/hero_raw.glb, hero_props.json and export_report.json. Never saves the .blend and never edits
the user's scene: everything it builds lives in a scratch scene HERO_EXPORT_SCENE (collection HERO_EXPORT,
world, camera, action, meshes, materials, every ID tagged `hero_export`) that is deleted at the end,
even on error. The user scene's current frame is restored.

Stages
  cameras()    Camera.001 world matrices for frames 1-250; cull samples every FRAME_STEP (hero_geom).
  safe frame   base vfov (16:9) and safe-frame half tangents: f250 from the `Text` bounds, f1 from the
               avenue frontage where it starts, both clamped to the 16:9 half width.
  collect()    every visible mesh instance of the evaluated depsgraph (meshes, GN and collection instances),
               skipping render-hidden objects/collections and SKIP_COLLECTIONS.
  cull         frustum: an instance (or, for non-trees, each TILE x TILE chunk of it, split by face
               centroid so city-wide meshes like SKYWALKS shrink to what is in view) is kept if its AABB is
               in any frustum over sample frames x cull aspects (margin CULL_MARGIN). Occlusion: rays from
               OCCLUSION_SAMPLES camera positions to the 8 AABB corners + centre against a BVH of the
               kept non-tree chunks; dropped only if every ray hits another chunk first.
  realise      everything goes to world-space meshes in HERO_EXPORT, joined per material per tile
               (near NEAR_TILE, mid MID_TILE, far FAR_TILE) by distance band (NEAR_DIST, FAR_DIST); near is
               joined too, for the draw-call budget, but keeps full detail. Plain HERO_ materials share one
               palette material per roughness/metallic class (HERO_PAL_R<r>_M<m>, white base colour): their
               base colours ride in the corner colour, multiplied into the AO (palettise / apply_base), so
               v06's many vernacular colours cost one draw call per tile, not one each.
               Mid, and linked buildings at any distance: faces facing away from every sample camera are dropped. Far: Decimate (collapse).
               Named, never joined: `Text` (pale PBR), the Lantern (LANTERN_PREFIXES), the well ring
               lights (WELL_RING_LIGHTS), HERO_well_water. Trees (KIT_PlantD_*, asset_Plant_* parts)
               become linked duplicates of one mesh per species part, for glTF-Transform instancing.
  AO           near/mid meshes are subdivided (edges > SUBDIV_NEAR / SUBDIV_MID) and Cycles-baked to a
               byte corner colour attribute `AO`; far, water, trees and lamps get white.
  night        NIGHT_* materials carry custom property night_emissive -> glTF extras. The Lantern's
               MAT_AP_Cyan and MAT_AP_Glow (its cyan heart) faces both go to NIGHT_MAT_AP_Cyan.
  lamps        lamp posts every LAMP_AVENUE_SPACING m on both avenue pavements and every
               LAMP_RING_STEP_DEG round the plaza ring (clear of the camera and of the avenue mouth),
               linked duplicates.
  camera       HeroCamera, no parent, world matrix keyed every frame 1-250 (linear), action `Hero`.
  props        sun (dir: from the scene toward the sun), Lantern, blimp orbit (radius searched for the
               visible sky above the frontage), walk paths (the avenue pavements, cut where they pass
               within WALK_CAMERA_CLEARANCE of the camera path; no walkers circle the plaza), well water node, night material names and
               night_nodes (the nodes allowed NIGHT_MAT_AP_Cyan / NIGHT_WellRing). glTF space: (x, z, -y).
  robot routes robot_routes(): before the lamps, lines across the view on the ring avenues and cross streets that
               cross the hero avenue (cross lines walkable ROUTE_MIN_REACH both ways), trimmed to ROUTE_PAD past what
               the 16:9 sample views see; no lamp stands on one (props "robot_routes").
  idle spots   idle_spots(): ledge edges to sit on and walls/railings to lean on (with the wall top, for a forward
               lean), from an IDLE_GRID height map of the kept scene within IDLE_RANGE of the camera, refined with
               sideways rays; clear of the camera, the walk paths, the robot routes and water, IDLE_SPACING apart,
               in view (props "idle_spots").
  talk spots   talk_spots(): open flat discs of the same height map for conversation circles, clear of walls, the
               camera, walk paths, robot routes and idle spots, in view (props "talk_spots").

Pure cull geometry lives in hero_geom.py (tested). Tuning knobs are the constants below.
"""
import bpy, bmesh, importlib, json, math, os, struct, sys, time, zlib
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

_g = globals()
OUT_DIR = _g.get("OUT_DIR") or None
_here = (_g.get("GEN_DIR") or (os.path.dirname(_g["__file__"]) if _g.get("__file__") else None)
         or (os.path.normpath(os.path.join(OUT_DIR, "..", "..")) if OUT_DIR else "."))
OUT_DIR = OUT_DIR or os.path.join(_here, "build", "hero")
sys.path.insert(0, _here)
import hero_geom as hg  # noqa: E402
importlib.reload(hg)
import avenue  # noqa: E402
import well  # noqa: E402
import building_kit as bk  # noqa: E402
import far_atlas  # noqa: E402
importlib.reload(far_atlas)

# The scene file the hero comes from (README "Hero export"); run() refuses any other unless told.
BLEND = _g.get("BLEND") or os.environ.get("HERO_BLEND") or "Atlantian_plaza_blockout-v12.blend"

# ---------------------------------------------------------------- constants
CAMERA = "Camera.001"
FPS = 24
RENDER_W, RENDER_H = 1280, 720
SKIP_COLLECTIONS = {"05_TEMPLE"}
TAG = "hero_export"                     # custom property on every ID this script creates
NAME_SUFFIX = "@hero"                   # copies named like scene objects (Text...) get this; stripped in the glb

CULL_MARGIN = 0.03                      # radians added to both FOVs (hero_geom.frustum_planes)
OCCLUSION_SAMPLES = 5                   # camera positions the occlusion rays start from
RAY_EPS = 0.05                          # m: hits this close to the target point don't block it
TILE = 100.0                            # m: chunk size for culling city-wide meshes
CAST_MAX_HOPS = 16                      # cast(): skipped hits before giving up
CAST_NUDGE = 0.01                       # m: cast() restarts this far past a skipped hit
NEAR_DIST, FAR_DIST = 150.0, 700.0      # m from the nearest sample camera: near < NEAR_DIST < mid < FAR_DIST < far
# m: join tiles per band. Near is joined per material per tile too (not kept as modelled, as the plan first
# said): per-object near meshes would blow the 300 draw-call budget. Near keeps its full detail (no
# back-face drop, no decimate) and the finest AO subdivision.
NEAR_TILE, MID_TILE, FAR_TILE = 200.0, 200.0, 800.0
FAR_DECIMATE = 0.25                     # Decimate (collapse) ratio for far meshes
SUBDIV_NEAR, SUBDIV_MID = 4.0, 12.0     # m: split edges longer than this before the AO bake
SUBDIV_MAX_EDGE = 200.0                 # m: faces with longer edges (sea, ground sheets) are not split
SUBDIV_MAX_PASSES = 6
SMOOTH_ANGLE_DEG = 30.0                  # smooth by angle: edges between faces closer than this shade smooth
AO_SAMPLES, AO_DISTANCE = 32, 8.0
BURIED_AO = 1.5 / 255                   # drop_buried(): a vertex this dark in the bake sees nothing within AO_DISTANCE
BURIED_AREA = 0.25                      # m2: drop_buried() leaves smaller faces: petals and leaves hide one another only in part
BURIED_EYES = 26                        # drop_buried(): camera positions it looks from
AO_SMOOTH_PASSES = 2                    # neighbour-averaging passes over the baked AO (smooth_ao)
BUILDING_ATTR = "HERO_BUILDING"         # vertices of linked buildings: modelled finely, so their AO is not averaged
BUILDING_AO_FLOOR = 0.2                 # darkest AO there: 0 becomes this, 1 stays 1
NO_AO_MATERIALS = {"MAT_AP_Water"}      # water gets white AO and no subdivision
PALETTE_PREFIX = "HERO_PAL_"            # shared palette materials for joined tile meshes (palette_name)
BASE_ATTR = "HERO_BASE"                 # corner base colour of a palette mesh; multiplied into AO, then removed

TREE_OBJECT_PREFIXES = ("KIT_PlantD_",)
TREE_COLLECTION_PREFIXES = ("asset_Plant_",)
LANTERN_PREFIXES = ("KIT_Temple_lantern", "NBHD_core_lantern")   # v05's Lantern is NBHD_core_lantern
LANTERN_OBJECT = "NBHD_core_lantern"     # citygen's plain one: hidden since v10, it still marks the place
LANTERN_TOWER, LANTERN_HEART = "LANTERN_tower", "LANTERN_tower_heart"     # lantern.py's, and its glass (a part of its own)
LANTERN_PAL = "HERO_LANTERN"             # its body's own palettes: the page lights them from the heart (lanternBeam.ts)
WELL_OBJECT = "KIT_Walkway_well_collar"
WELL_RING_LIGHTS = ("KIT_Walkway_inlay0", "KIT_Walkway_gallery_inlay")
WELL_PARTS = {f"{well.NAME}_{p}": p for p in well.SPECIAL}      # well.py's: the page draws them (tideGarden.ts)
TEXT_OBJECT = "Text"
TEXT_DECIMATE = 0.45                    # its curves carry far more triangles than their outline needs
TEXT_COLOR, TEXT_ROUGHNESS = (0.92, 0.9, 0.85), 0.5
WATER_MATERIAL = "MAT_AP_Water"
WELL_WATER_NAME = "HERO_well_water"
WELL_WATER_LIFT = 0.05                  # m above the sea plane it covers
WELL_WATER_PAD = 0.5                    # m added to the widest water hit seen through the well
WELL_PROBE_N, WELL_PROBE_STEP, WELL_PROBE_DIST = 12, 0.5, 200.0   # frame-250 rays: (2N+1)^2 grid, m apart
WELL_WATER_SEGMENTS = 48
PAVE_PROBE_STEP = 0.25                  # m between downward probes across the pavement

NIGHT_WINDOWS = ("MAT_AP_Void",)
NIGHT_BANDS = ("MAT_AP_Glow", "MAT_AP_Clerestory")
NIGHT_BUILDINGS = {"MAT_BK_Lantern": "lantern", "MAT_BK_Clerestory": "blue", "MAT_BK_WinWarm": "warm", "MAT_BK_Room": "room",
                   "MAT_BK_PetalFrame": "petal", "MAT_BK_Vein": "vein", "MAT_BK_VeinDk": "vein", "MAT_BK_Hall": "room", "MAT_BK_HallLt": "room", "MAT_BK_Flame": "flame"}
                                         # front buildings (front_buildings.py): lanterns, blue attic bands, amber windows, shop rooms
NIGHT_CYAN = "NIGHT_MAT_AP_Cyan"        # Lantern only: its MAT_AP_Cyan faces and its MAT_AP_Glow heart, which
                                        # is the Lantern's cyan heart (README), so it glows cyan, not as a band
NIGHT_WELL = "NIGHT_WellRing"
NIGHT_LAMP = "NIGHT_Lamp"
NIGHT_FESTOON = "NIGHT_Festoon"          # the light bulbs strung between the avenue lamps
# Plain walls far off get windows drawn by the page (cityLight.ts), found by this material name.
FACADE = "HERO_FACADE"
FACADE_OBJECTS = ("NBHD_", "MID_", "AVN_")
FACADE_MATERIALS = ("MAT_AP_Stone", "MAT_AP_StoneWell", "MAT_AP_Ashlar", "MAT_AV_v")
FACADE_NOT = ("MAT_AV_vLeaf", "MAT_AV_vPanel", "MAT_AV_vPaver", "MAT_AV_vWin", "MAT_AV_vVoid", "MAT_AV_vCler", "MAT_AV_vTurf",
              "MAT_AV_vPlanter", "MAT_AV_vVine", "MAT_AV_vBlossom", "MAT_AV_vGold", "MAT_AV_vIron", "MAT_AV_vGlass", "MAT_AV_vSoil", "MAT_AV_vBark")
FACADE_WALLS = "MAT_BK_Facade"           # kit colours (mid_buildings.py) whose walls always get them
FACADE_UP = 0.35                         # |normal z| below this is a wall
# The white towers' stone, tinted per building (linear multipliers): pearl most often, then shell, sand, sage, sky, lilac, coral
TINTS = ((1, 0.98, 0.95), (1, 0.86, 0.76), (1, 0.98, 0.95), (1, 0.88, 0.68), (0.8, 0.93, 0.8), (1, 0.98, 0.95), (0.76, 0.88, 1), (0.9, 0.84, 1), (0.98, 0.7, 0.56))
TINTED = ("NBHD_", ("MAT_AP_Stone", "MAT_AP_StoneWell"))
# Beyond FAR_DIST they take hero_geom.TOWER_COLORS instead. TONE_TOP: how far up a tower its second wall colour starts
TONED = ("MAT_AP_Stone", "MAT_AP_StoneWell", "MAT_AP_StoneLip", "MAT_BK_Slate", "MAT_BK_Shade")
SKYLINE = "NBHD_core_"                  # Old Town's towers keep every face
TONE_TOP = (0.62, 0.78, 2.0, 0.7, 0.5)
# The walkway lifts' plain shafts in the generated SKYWALKS mesh: avenue.py models lifts in their place.
LIFT_BOX = ("SKYWALKS", "MAT_AP_Cyan", (20.8, -1156.0), (25.5, -1151.5))      # object, material, low and high (|x|, y)
# The same mesh's plain deck, rails and posts along the avenue: skywalk.py models them.
SKYWALK_BOX = ("SKYWALKS", (17.5, -1225.5), (22.0, -894.7))                    # object, low and high (|x|, y)
TRAM = "AVENUE_tram"                     # kept apart as HERO_tram_* nodes: the page drives it
FAR_WALL = "MAT_BK_FarWall"              # the far shells' walls (far_atlas.py), exported as NIGHT_FARBLOCKS with its two pictures
NIGHT_FARBLOCKS = "NIGHT_FarBlocks"
TREES_OUT = (("KIT_Plant_fruit", 14.0, -1197.9),)   # left out (species, x, y of the middle): this one hid the near house on the right
WIDEST = 4.0                             # the widest window whose edges still show a whole city (32:9 with the browser's bars)
TREE_OUT_NEAR = 1.5                      # m
TREE_CARD_DIST = 100.0                   # m from the camera: further trees are flat cards, all in one mesh
TREE_CARDS = "HERO_TreeCards"
CARD_NORMAL = (0.0, -0.5, 0.87)          # cards are lit like a crown seen from the street, not like a wall
CARD_VARIANTS = 2                        # pictures per species, turned and with another blossom
FLOWERS = ((0.86, 0.36, 0.48), (0.93, 0.78, 0.8), (0.9, 0.5, 0.42))   # blossom trees: pink, near white, coral
PLANT_COLORS = {"MAT_AP_LeafD": (0.17, 0.27, 0.06), "MAT_AP_Fruit": (0.85, 0.3, 0.04)}
NIGHT_EMISSIVE = {"vein": [0.06, 0.72, 0.95, 1.7], "flame": [0.5, 0.95, 1, 1.0], "petal": [1.0, 0.72, 0.38, 0.35], "window": [1.0, 0.78, 0.5, 2.0], "band": [1, 0.9, 0.7, 1.5], "cyan": [0.3, 0.9, 1, 4],
                  "lamp": [1, 0.85, 0.6, 3], "lantern": [1, 0.42, 0.12, 2.2], "festoon": [1, 0.62, 0.26, 4.2],
                  "blue": [0.16, 0.42, 1, 1.6], "warm": [1, 0.5, 0.18, 1.7], "room": [1, 0.55, 0.22, 1.5],
                  "far_dim": [1, 0.52, 0.22, 1.2]}   # the far pictures only: the dim windows are lit there too

LAMP_POLE_H, LAMP_POLE_R, LAMP_HEAD_H, LAMP_HEAD_W = 5.0, 0.08, 0.6, 0.35
LAMP_POLE_COLOR = (0.12, 0.12, 0.12)
LAMP_HEAD_COLOR = (0.95, 0.9, 0.75)
LAMP_POLE_ROUGH, LAMP_POLE_METAL = 0.45, 0.6
LAMP_HEAD_ROUGH = 0.5
DEFAULT_COLOR, DEFAULT_ROUGH = (0.7, 0.7, 0.7), 0.6   # for source materials without a Principled BSDF
LAMP_AVENUE_SPACING = 18.0
LAMP_RING_STEP_DEG = 15.0
LAMP_ROAD_X = 12.7                      # m from the axis: the avenue lamps stand at the road's edge, clear in front of the trees
LAMP_SHIFT = 5.0                        # m a lamp may move along the avenue to stand between two trees
LAMP_AVENUE_H = 7.2                     # m: the avenue lamps' poles; the plaza's are LAMP_POLE_H
# Banners on every other avenue lamp: (cloth, emblem, emblem colour), linear; all in one mesh coloured by vertex
# The page's sun: degrees round from straight behind the camera towards the right, and above the horizon. Low and from
# the side for long shadows across the avenue, just high enough to clear the right-hand roofs.
SUN_ROUND, SUN_UP = 78.0, 37.0
LAMP_BANNERS = (((0.02, 0.28, 0.3), "wave", (0.85, 0.8, 0.68)), ((0.72, 0.17, 0.1), "sun", (0.95, 0.72, 0.35)), ((0.85, 0.78, 0.64), "leaf", (0.08, 0.3, 0.16)))
FESTOON_MAX = 32.0                      # m: longest string of bulbs between two lamps
FESTOON_SAG, FESTOON_STEP, FESTOON_BULB = 1.0, 0.95, 0.1
LAMP_CAMERA_CLEARANCE = 10.0            # m: no lamp this close (horizontally) to the camera path
AVENUE_PROFILE_END = -590.0              # y: as far up the avenue as its lamps go
AVENUE_PAVED = (-1196.0, -872.0)        # y: the stretch paved with KIT_Ave_* (the page draws its setts)
PLAZA_LAMP_R = 11.3                     # m round the well centre, on the walkway deck
WALK_CAMERA_CLEARANCE = 8.0             # m: walk path points this close to the camera path are dropped
WALK_LANES = (18.4, 20.5)                # m from the avenue's axis: clear of the skywalk's posts (19.6) and lifts (from 21)
WALK_CHEST_H = 1.3                      # m above the ground: where a walker is measured from the camera
AVENUE_START, AVENUE_LEN, AVENUE_STEP = 20.0, 600.0, 20.0   # m along the avenue from the well centre
WALK_MAX_STEP = 1.5                     # m a pavement path may rise or fall between two points
AVENUE_PROBE = 60.0                     # m along the avenue where the pavement is measured
PAVEMENT_OBJECT = "KIT_Ave_walk"
GROUND_TOP = 600.0                      # m: downward ground probes start here
FRONTAGE_RANGE = (20.0, 400.0)          # m along the avenue searched for where the frontage starts
FRONTAGE_STEP = 5.0                     # m between frontage probes
FRONTAGE_HEIGHT = 10.0                  # m above the camera's frame-1 height
FRONTAGE_SEARCH = 80.0                  # m sideways
FRONTAGE_SKIP = ("SKYWALK", "KIT_Sky", "KIT_Plant", "TREES_")   # not frontage: skywalks and trees
NOT_GROUND = FRONTAGE_SKIP + ("KIT_Care", "KIT_Street", "KIT_Facade", "Text")   # nor street furniture, facades

# Idle people (sitting on ledges, leaning on walls): candidate spots found by ray probes (idle_spots()).
IDLE_RANGE = 150.0                      # m: spots this far (3D) from the camera path at most, for a readable size
IDLE_GRID = 0.5                         # m between the downward probes of the idle height map
IDLE_SKIP = FRONTAGE_SKIP + ("Text", "AVENUE_tram")   # not seats or walls: skywalks, trees, the Text
IDLE_FLAT_NZ = 0.95                     # |normal z| of a level surface (ledge top, ground)
IDLE_WALL_NZ = 0.3                      # |normal z| below this: a vertical surface (riser, wall)
IDLE_TOL = 0.04                         # m: heights this close count as one level
SIT_DROP = (0.35, 0.6)                  # m: ledge top above the ground in front
SIT_BEHIND = (0.1, 0.25, 0.4)           # m behind the edge probed for a level seat
SIT_FRONT = (0.15, 0.3, 0.5)            # m in front of the edge probed for level ground under knees and feet
SIT_KNEE_CLEAR = 0.8                    # m in front of the knees that must be free
SIT_HEAD_CLEAR = 1.2                    # m above the seat that must be free
SIT_BACK_CLEAR = 0.3                    # m behind the seat edge free at back height (SIT_BACK_H)
SIT_BACK_H = 0.6
LEAN_CONTACT_HS = (0.9, 0.95, 1.0, 1.05, 1.1, 1.15, 1.2)   # m above the ground: where the back can rest
LEAN_LEG_HS = (0.3, 0.55, 0.75)         # m: nothing at leg height may stick out past the contact
LEAN_STICK_OUT = 0.05                   # m
LEAN_FRONT = (0.3, 0.6, 1.0)            # m in front of the wall probed for level standing ground
LEAN_CLEAR_HS, LEAN_CLEAR_D = (0.3, 1.0, 1.6), 1.0   # heights (m) of the rays that must run free out from the wall
LEAN_BODY_H, LEAN_BODY_D = 1.5, 0.3     # at shoulder height nothing sticks out past the contact either
IDLE_SIDE_D = 0.3                       # m either side of the body that must be free (rays) and level (seat, ground)
LEAN_SIDE_HS = (0.5, 1.0, 1.5)          # m above the ground: sideways rays from LEAN_BODY_D out of the wall
SIT_SIDE_HS = (0.15, 0.5, 0.9)          # m above the seat: sideways rays from SIT_SEAT_IN behind the edge
SIT_SEAT_IN = 0.15                      # m behind the edge: where the seat is probed sideways
IDLE_BODY_REACH = 0.4                   # m out along the facing: the body point also kept off the walk paths
IDLE_PATH_CLEARANCE = 1.2               # m from every walk path line
IDLE_LEVEL = 3.0                        # m: feet within this of the nearest walk path point's height (no roofs)
IDLE_SPACING = 1.0                      # m between spots at least
IDLE_MAX_SPOTS = 400                    # spots written at most (stride-picked per pose)
IDLE_VIEW_H = 0.8                       # m above the spot: the point that must be seen from a sample camera
WELL_AREA_R = 20.0                      # m round the well centre: area "well" (its walkway); along the avenue: "avenue"
AVENUE_AREA_PAD = 10.0                  # m past the outer pavement edge still counted as the avenue
LEAN_TOP_HS = tuple(round(0.9 + 0.05 * k, 2) for k in range(19))   # m: rays scanned up the wall for its top (to 1.8)
LEAN_TOP_REACH = 0.15                   # m past the contact surface the scan rays reach

# Robot routes: where the robot crosses the hero view, screen left to right or back, on the ring avenues and
# streets that cross the hero avenue (robot_routes()).
ROUTE_RANGE = (AVENUE_START, 500.0)     # m along the avenue searched for crossings
ROUTE_SCAN_STEP = 1.0                   # m along the avenue between the cross lines scanned
ROUTE_STEP = 2.0                        # m between route points (and between the probes across)
ROUTE_REACH = 90.0                      # m either side of the avenue axis a route may run
ROUTE_MIN_REACH = 60.0                  # m either side the ground must be walkable for a cross line to count: past
                                        # the avenue frontage (about 46 m out), so dead-end gaps between its buildings don't
ROUTE_MIN_W = 3.0                       # m of cross lines in a row: a crossing (the robot's width is checked per route)
ROBOT_STEP_MAX = 0.7                    # m: steps up to this (the avenue's 0.6 m pavement edge) are walkable
ROBOT_H, ROBOT_HALF_W = 4.5, 1.5        # m: room for the robot (4.06 m tall) above and to either side of a route
ROBOT_VIEW_H = 2.0                      # m above the route: the point that must be seen from a sample camera
ROBOT_CAMERA_CLEARANCE = 12.0           # m from the camera path to that point
ROUTE_TREE_CLEAR = 2.0                  # m from a tree's centre (its trunk) to the route line
ROUTE_PAD = 8.0                         # m a route runs on past what any sample camera sees, at both ends
ROUTE_LAMP_CLEAR = 3.0                  # m: no lamp post this close to a route
ROUTE_IDLE_CLEAR = 3.0                  # m: no idle spot (pos or body) or talk circle this close to a route
RING_LANES = (-0.25, 0.25)              # ring avenue routes: these fractions of the road width out from its radius
PLAN_JSON = "plan.json"                 # the plan (scene centre, ring avenue radii), next to this script

# Conversation circles: open flat ground where a few people stand and talk (talk_spots()).
TALK_RADII = (2.2, 1.9, 1.6)            # m of free flat ground round the centre; the largest that fits is kept
TALK_TOL = 0.06                         # m: every height-map cell of the disc within this of the centre's height
TALK_STRIDE = 2                         # height-map cells between the centres tried
TALK_CLEAR_HS = (0.3, 1.0, 1.7)         # m above the ground: rays out from the centre, free to the radius + 0.3
TALK_CLEAR_DIRS = 8
TALK_HEADROOM = 2.2                     # m above the centre and the disc's rim that must be free
TALK_IDLE_GAP = 1.0                     # m past the radius to the nearest idle spot
TALK_SPACING = 3.0                      # m between two circles' rims
TALK_MAX_SPOTS = 60                     # written at most (stride-picked)
TALK_NOT_GROUND = ("KIT_Ave_lane", "KIT_Ave_median", "KIT_Ave_tram", "KIT_Ave_plant", "RINGAVE_")   # roadway

# Delivery drones (drone_spots, drone_sky): where they drop parcels, and how high they must cruise
DRONE_SKY_CELL = 8.0                    # m: cells of the sky height grid (the highest surface or tree top in each)
DRONE_SKY_STEP = 2.0                    # m between the downward probes of the top height map
DRONE_SKY_AHEAD, DRONE_SKY_BACK = 640.0, 160.0   # m along the avenue from the camera the grid covers
DRONE_SKY_HALF_W = 260.0                # m either side of the avenue axis
DRONE_COLUMN_H = 120.0                  # m above a stop that must be free (rays straight up)
DRONE_COLUMN_R = 1.2                    # m out from the stop: the four extra column rays
DRONE_VIEW_H = 3.0                      # m above the stop: the point a sample camera must see (the hovering drone)
DRONE_PAD_R, DRONE_PAD_TOL = 0.7, 0.12  # m: the pad's reach, and how level it must lie
DRONE_PEOPLE_CLEAR = 1.7                # m from the pad to anyone who sits, leans, talks or walks a pavement
DRONE_MIN_FRAMES = 4                    # sample frames at least that see the drone over a stop
DRONE_SNAP = 1.5                        # m: how far a stop may move from where it was placed to fit
# The delivery stops, placed by hand: (name, x, y, kind), the height found by a ray. Clear of the carts' lanes and the
# strollers' (carts.ts, streetLife.ts). "roof" flies in lower: the skywalk landings and the roofs.
DRONE_STOPS = (("plaza left", -9.0, -1195.0, "ground"), ("plaza right", 9.0, -1195.0, "ground"),
               ("track end right", 4.0, -1181.0, "ground"), ("track end left", -4.0, -1177.0, "ground"),
               ("crossing left", -15.0, -1163.0, "ground"), ("kiosks right", 15.0, -1139.0, "ground"),
               ("pavement left", -23.0, -1137.0, "ground"), ("kiosks left", -14.0, -1105.0, "ground"),
               ("beds left", -14.0, -1079.0, "ground"), ("pavement far left", -23.0, -1090.0, "ground"),
               ("skywalk left", -19.0, -1166.0, "roof"), ("skywalk right", 19.0, -1145.0, "roof"),
               ("skywalk left 2", -19.0, -1138.0, "roof"), ("skywalk right 2", 19.0, -1120.0, "roof"),
               ("skywalk left 3", -19.0, -1108.0, "roof"),
               ("roof right", 31.0, -1096.0, "roof"), ("roof right 2", 25.0, -1059.0, "roof"))
DRONE_LANES = (5.0, 13.4, -1190.5)      # no pad between these x (m from the axis) beyond this y: the carts' and strollers' lanes
DRONE_STOPS_MIN = 13                    # fewer that fit than this is an error, not a quieter sky
# Doorways on the avenue's pavements (doors): people go in and come out
DOOR_Y0, DOOR_Y1, DOOR_STEP = -1184.0, -1045.0, 0.15    # the stretch searched, and how finely
DOOR_FROM_X, DOOR_REACH = 22.2, 7.0     # rays start here (m from the axis, at DOOR_HS over the pavement) and go this far out
DOOR_HS = (0.75, 1.2, 1.75)
DOOR_FRONT = 0.5                        # m a front is at least from where the rays start: nearer is the lifts' cage
DOORS_PLACED = ((-1, -1184.75), (-1, -1166.3), (1, -1181.0), (1, -1162.8))   # (side, y) of glazed shop doors no ray goes through
SIDE_STREET_W = (3.4, 14.0)             # m: gaps between buildings people turn into
SIDE_STREET_DEEP = 4.0                  # m into one where they are out of the camera's sight
DOOR_DEEP = 0.8                         # m behind the front around it: a way in, not a niche
DOOR_W = (0.85, 3.4)                    # m: widths taken for a doorway
DOOR_SILL = (-0.1, 0.62)                # m above the pavement: its floor

BLIMP_COUNT, BLIMP_PERIOD_S, BLIMP_ALTITUDE = 6, 240.0, 280.0
BLIMP_RADII = range(600, 1401, 50)
BLIMP_ORBIT_POINTS = 360
BLIMPS_JSON = "plan_blimps.json"        # CityGen.generate(plan).blimps, written by node (see README)


def gl(v):
    """Blender (Z up) -> glTF (Y up)."""
    return [round(float(v[0]), 4), round(float(v[2]), 4), round(float(-v[1]), 4)]


def tag(idb):
    idb[TAG] = 1
    return idb


# ---------------------------------------------------------------- cleanup
def cleanup():
    """Delete every ID this script created (tagged), in this or an earlier crashed run."""
    for coll in (bpy.data.scenes, bpy.data.objects, bpy.data.collections, bpy.data.cameras, bpy.data.actions,
                 bpy.data.worlds, bpy.data.meshes, bpy.data.materials):
        ids = [i for i in coll if i.get(TAG)]
        if ids:
            bpy.data.batch_remove(ids)


# ---------------------------------------------------------------- cameras + safe frame
def cameras(scene, cam):
    """{frame: Matrix} for every hero frame, and the cull samples [(frame, pos, fwd, up)]. The camera keeps Camera.001's
    path, but looks where that one looks later in the scroll (hg.aim_frame), so the Lantern comes into view sooner."""
    shot = {}
    for f in range(hg.FRAME_START, hg.FRAME_END + 1):
        scene.frame_set(f)
        shot[f] = cam.matrix_world.decompose()
    mats = {}
    for f, (loc, _r, scale) in shot.items():
        a = hg.aim_frame(f)
        lo = min(int(a), hg.FRAME_END - 1)
        mats[f] = Matrix.LocRotScale(loc, shot[lo][1].slerp(shot[lo + 1][1], a - lo), scale)
    samples = []
    for f in hg.sample_frames():
        m = mats[f].to_3x3().normalized()
        samples.append((f, tuple(mats[f].translation), tuple(-m.col[2]), tuple(m.col[1])))
    return mats, samples


def home_samples():
    """The home page's camera as more cull samples [(None, pos, fwd, up)]: it looks up at the words in the sky, tilts down to the
    city, walks to the well and dives in (updateCamera in src/lib/home/HomeScene.ts, whose numbers these are)."""
    eye, start, rim = 1.83, 15.0, 4.25
    way = [(start, 0.0, p) for p in (42, 34, 26, 18, 10, 2.5)] + [(out, 0.0, 2.5) for out in (11.0, 7.5, rim)] + [(rim, l, 2.5 - l) for l in (20, 40, 60, 80, 90)]
    out = []
    for d, lean, pitch in way:
        l, p = math.radians(lean), math.radians(pitch)
        pos = (well.CENTRE[0], well.CENTRE[1] - d + eye * math.sin(l), well.DECK + eye * math.cos(l))
        out.append((None, pos, (0.0, math.cos(p), math.sin(p)), (0.0, -math.sin(p), math.cos(p))))
    return out


def base_vfov(cam_data):
    if cam_data.sensor_fit == "VERTICAL":
        return 2 * math.atan(cam_data.sensor_height / 2 / cam_data.lens)
    half_h = cam_data.sensor_width / 2 / cam_data.lens
    return 2 * math.atan(half_h * RENDER_H / RENDER_W)


def cam_space(mat, p):
    """(x/-z, y/-z, depth) of world point p in the camera given by its world matrix."""
    q = mat.inverted() @ Vector(p)
    return q.x / -q.z, q.y / -q.z, -q.z


def safe_half_tans(scene, dg, mats, half16):
    """f250: the Text bounds at frame 250. f1: the avenue frontage where it first enters the 16:9 frame,
    seen from frame 1 (both sides inside the frame's half-width)."""
    text = bpy.data.objects[TEXT_OBJECT]
    corners = [text.matrix_world @ Vector(c) for c in text.bound_box]
    f250 = max(abs(cam_space(mats[hg.FRAME_END], c)[0]) for c in corners)
    m1 = mats[hg.FRAME_START]
    pos = m1.translation
    fwd = (-m1.to_3x3().normalized().col[2]).to_2d().normalized().to_3d()
    side = Vector((fwd.y, -fwd.x, 0))
    f1 = None
    for s in np.arange(FRONTAGE_RANGE[0], FRONTAGE_RANGE[1], FRONTAGE_STEP):
        o = pos + fwd * float(s) + Vector((0, 0, FRONTAGE_HEIGHT))
        hits = []
        for d in (side, -side):
            h = cast(lambda a, b, n: scene_ray(scene, dg, a, b, n), o, d, FRONTAGE_SEARCH, FRONTAGE_SKIP)
            if h is not None:
                hits.append(h[0])
        if len(hits) == 2:
            # Where the frontage first enters the 16:9 frame: nearer, it is still out past the edges.
            x = max(abs(cam_space(m1, h)[0]) for h in hits)
            if x <= half16:
                f1 = x
                break
    return min(f250, half16), min(f1 if f1 is not None else half16, half16)


def scene_ray(scene, dg, o, d, dist):
    r = scene.ray_cast(dg, o, d, distance=dist)
    return (r[1], r[4].name) if r[0] else None


def cast(ray, o, d, dist, skip):
    """(location, owner name) of the first hit along o + t d (t <= dist) whose owner name doesn't start
    with `skip`; None if none. `ray(o, d, dist)` returns (location, owner_name, ...) or None."""
    o, d = Vector(o), Vector(d)
    for _ in range(CAST_MAX_HOPS):
        h = ray(o, d, dist)
        if h is None:
            return None
        if not h[1].startswith(skip):
            return h[0], h[1]
        dist -= (h[0] - o).length + CAST_NUDGE
        o = h[0] + d * CAST_NUDGE
        if dist <= 0:
            return None
    return None


# ---------------------------------------------------------------- collect
def hidden_objects(view_layer):
    """Names of objects that don't render: hide_render, or linked only into hidden/excluded collections
    or SKIP_COLLECTIONS (an object also linked into a shown collection still renders)."""
    hidden, shown = set(), set()

    def walk(lc, off):
        off = off or lc.exclude or lc.hide_viewport or lc.collection.hide_render or lc.collection.name in SKIP_COLLECTIONS
        (hidden if off else shown).update(o.name for o in lc.collection.objects)
        for ch in lc.children:
            walk(ch, off)
    walk(view_layer.layer_collection, False)
    return (hidden - shown) | {o.name for o in bpy.data.objects if o.hide_render and not o.library}


# ---------------------------------------------------------------- linked files (../buildings/*.blend)
def file_of(idb):
    """The .blend an ID comes from, for messages."""
    return bpy.path.basename(idb.library.filepath if idb.library else bpy.data.filepath) or "(unsaved)"


def part_hidden(part):
    """True for a part of a linked file that is hidden from render there: by itself or by all its collections."""
    colls = part.users_collection
    return bool(part.library) and (part.hide_render or (bool(colls) and all(c.hide_render for c in colls)))


def unexported_parts(dg):
    """Parts of linked files that are not meshes (text, curves), so collect() leaves them out."""
    return sorted({f"{(i.parent or i.object).original.name}: {i.object.original.name} ({i.object.type})"
                   for i in dg.object_instances
                   if i.object.original.library and i.object.type in ("CURVE", "FONT", "SURFACE", "META", "CURVES")
                   and not part_hidden(i.object.original)})


def check_linked(insts):
    """Stop on a linked file or data-block that is missing, and on two files whose materials share a name but not
    their values (they are looked up by name, so one would silently replace the other)."""
    missing = sorted({f"{i.name} in {file_of(i)}" for coll in (bpy.data.collections, bpy.data.objects,
                      bpy.data.meshes, bpy.data.materials) for i in coll if i.library and i.is_missing})
    if missing:
        raise RuntimeError("export_hero: missing linked data: " + ", ".join(missing))
    mats = {m for it in insts for m in it.geo.mat_ids if m}
    entries = sorted(((m.name, file_of(m), pbr_values(m)) for m in mats), key=lambda e: e[:2])
    clashes = hg.material_clashes(entries)
    if clashes:
        raise RuntimeError("export_hero: different materials with one name: " +
                           ", ".join(f"{n} in {a} and {b}" for n, a, b in clashes))


def is_tree(obj_orig):
    return obj_orig.name.startswith(TREE_OBJECT_PREFIXES) or any(
        c.name.startswith(TREE_COLLECTION_PREFIXES) for c in obj_orig.users_collection)


class Geo:
    """World-free mesh arrays of one evaluated mesh (shared by all its instances)."""

    def __init__(self, obj):
        me = obj.data
        nv, npoly, nl = len(me.vertices), len(me.polygons), len(me.loops)
        self.co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", self.co)
        self.co = self.co.reshape(-1, 3).astype(np.float64)
        self.ls = np.empty(npoly, np.int64); me.polygons.foreach_get("loop_start", self.ls)
        self.lt = np.empty(npoly, np.int64); me.polygons.foreach_get("loop_total", self.lt)
        self.lv = np.empty(nl, np.int64); me.loops.foreach_get("vertex_index", self.lv)
        self.mi = np.empty(npoly, np.int64); me.polygons.foreach_get("material_index", self.mi)
        self.pn = np.empty(npoly * 3, np.float32); me.polygons.foreach_get("normal", self.pn)
        self.pn = self.pn.reshape(-1, 3).astype(np.float64)
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        self.tris = np.empty(nt * 3, np.int64); me.loop_triangles.foreach_get("vertices", self.tris)
        self.tris = self.tris.reshape(-1, 3)
        self.tri_poly = np.empty(nt, np.int64); me.loop_triangles.foreach_get("polygon_index", self.tri_poly)
        ids = [s.material for s in obj.material_slots] or list(me.materials)
        self.mat_ids = [m.original if m else None for m in ids] or [None]
        self.mats = [m.name if m else None for m in self.mat_ids]
        self.loop_poly = np.repeat(np.arange(npoly), self.lt)
        lo, hi = (self.co.min(0), self.co.max(0)) if nv else (np.zeros(3), np.zeros(3))
        self.corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])

    def mat_name(self, mi):
        return self.mats[min(int(mi), len(self.mats) - 1)]


class Inst:
    __slots__ = ("idx", "src", "coll", "geo", "M", "tree", "species", "special", "lo", "hi", "building", "obj")


def far_shells(insts):
    """Swap the parts of every linked building that has a hidden *_shell object for that shell.
    Returns (instances, the detailed parts of each such building, to photograph)."""
    shells = {o.library.filepath: o for o in bpy.data.objects if o.library and o.name.endswith(far_atlas.SHELL)}
    out, blocks, geos = [], {}, {}
    for it in insts:
        lib = it.obj.library
        shell = shells.get(lib.filepath) if lib else None
        if shell is None or it.tree:
            out.append(it)
            continue
        if it.src not in blocks:
            s = Inst()
            for k in Inst.__slots__:
                setattr(s, k, getattr(it, k))
            s.obj, s.species = shell, shell.name
            s.geo = geos.setdefault(shell.name, None) or Geo(shell)
            geos[shell.name] = s.geo
            s.M = it.M @ np.linalg.inv(np.array(it.obj.matrix_world)) @ np.array(shell.matrix_world)
            w = s.geo.corners @ s.M[:3, :3].T + s.M[:3, 3]
            s.lo, s.hi = w.min(0), w.max(0)
            out.append(s)
        blocks.setdefault(it.src, []).append(it)
    for i, it in enumerate(out):
        it.idx = i
    return out, list(blocks.values())


def collect(dg, view_layer):
    hidden = hidden_objects(view_layer)
    geos, out, left_out = {}, [], set()
    for inst in dg.object_instances:
        obj = inst.object
        if obj.type != "MESH" or not len(obj.data.polygons):
            continue
        src = (inst.parent if inst.is_instance and inst.parent else obj).original
        if (src.name in hidden and not src.library) or part_hidden(obj.original):
            continue
        # GN geometry instances of one owner can share both names: the counts tell their meshes apart
        me = obj.data
        # and parts of two linked files can share names (a default Cube in each): the library tells them apart
        lib = obj.original.library
        key = (lib.filepath if lib else "", obj.original.name, me.name, len(me.vertices), len(me.polygons), len(me.loops))
        g = geos.get(key)
        if g is None:
            g = geos[key] = Geo(obj)
        it = Inst()
        it.obj = obj.original
        it.idx, it.src, it.geo = len(out), src.name, g
        it.building = src.name if lib else None     # the parts of one linked building never hide each other
        it.coll = src.users_collection[0].name if src.users_collection else ""
        it.M = np.array(inst.matrix_world, dtype=np.float64)
        it.tree = is_tree(obj.original)
        it.species = obj.original.name
        name = obj.original.name
        it.special = ("lantern" if lib and name == LANTERN_HEART else "well_" + WELL_PARTS[name] if lib and name in WELL_PARTS else None if lib else TEXT_OBJECT if name == TEXT_OBJECT else
                      "lantern" if name.startswith(LANTERN_PREFIXES) else
                      "well_ring" if name in WELL_RING_LIGHTS else None)
        wc = g.corners @ it.M[:3, :3].T + it.M[:3, 3]
        it.lo, it.hi = wc.min(0), wc.max(0)
        gone = [t for t in TREES_OUT if it.tree and it.species.startswith(t[0]) and math.hypot(*((it.lo + it.hi)[:2] / 2 - t[1:])) < TREE_OUT_NEAR]
        left_out.update(gone)
        if not gone: out.append(it)
    if left_out != set(TREES_OUT):
        raise RuntimeError(f"export_hero: no tree at {sorted(set(TREES_OUT) - left_out)} (TREES_OUT)")
    return out


# ---------------------------------------------------------------- cull
def make_frusta(samples, cam_data, vfov, sht, widest=()):
    return [hg.frustum_planes(pos, fwd, up, v, a, cam_data.clip_start, cam_data.clip_end, margin=CULL_MARGIN)
            for (_, pos, fwd, up) in samples for (a, v) in [*hg.cull_aspects(vfov, sht), *((w, vfov) for w in widest)]]


def in_view(lo, hi, frusta):
    lo, hi = tuple(lo), tuple(hi)
    return any(hg.aabb_in_frustum(lo, hi, p) for p in frusta)


class Chunk:
    """The faces of one instance whose centroids fall in one TILE: the unit of culling."""
    __slots__ = ("id", "inst", "polys", "lo", "hi", "co", "lv", "pn", "cent")


def world_arrays(it):
    """World vertices, loop vertex indices (winding fixed for mirrored instances), normals, centroids."""
    g, M = it.geo, it.M
    co = g.co @ M[:3, :3].T + M[:3, 3]
    lv = g.lv
    if np.linalg.det(M[:3, :3]) < 0:
        off = np.arange(len(lv)) - np.repeat(g.ls, g.lt)
        lv = lv[np.repeat(g.ls, g.lt) + (np.repeat(g.lt, g.lt) - 1 - off)]
    nm = np.linalg.inv(M[:3, :3]).T
    pn = g.pn @ nm.T
    pn /= np.maximum(np.linalg.norm(pn, axis=1), 1e-12)[:, None]
    cent = np.add.reduceat(co[lv], g.ls, axis=0) / g.lt[:, None]
    return co, lv, pn, cent


def chunk(it, chunks):
    co, lv, pn, cent = world_arrays(it)
    tiles = np.floor(cent[:, :2] / TILE).astype(np.int64)
    keys, inv = np.unique(tiles, axis=0, return_inverse=True)
    inv = inv.ravel()
    for k in range(len(keys)):
        polys = np.nonzero(inv == k)[0]
        lm = np.isin(it.geo.loop_poly, polys) if len(keys) > 1 else slice(None)
        v = co[lv[lm]]
        c = Chunk()
        c.id, c.inst, c.polys, c.lo, c.hi = len(chunks), it, polys, v.min(0), v.max(0)
        c.co, c.lv, c.pn, c.cent = co, lv, pn, cent
        chunks.append(c)


class Occluders:
    """BVH over chunk triangles. owner[i] = chunk id of triangle i; mat[i] its source material name."""

    def __init__(self, chunks):
        self.chunks = chunks
        self.bvh, self.owner, self.mat = build_bvh(chunks)
        self.src = [c.inst.src for c in chunks]
        self.building = [c.inst.building for c in chunks]
        self.buildings = tuple(sorted({b for b in self.building if b}))

    def ray(self, o, d, dist):
        """(location, owner name, triangle) of the first hit, or None."""
        h = self.bvh.ray_cast(o, d, dist)
        return None if h[0] is None else (h[0], self.src[self.owner[h[2]]], h[2])


def build_bvh(chunks):
    verts, tris, owner, mat, base, done = [], [], [], [], 0, {}
    for c in chunks:
        it = c.inst
        if it.idx not in done:
            done[it.idx] = base
            verts.append(c.co)
            base += len(c.co)
        g = it.geo
        tm = np.isin(g.tri_poly, c.polys)
        t = g.tris[tm] + done[it.idx]
        tris.append(t)
        owner.append(np.full(len(t), c.id))
        names = np.array([g.mat_name(i) or "" for i in range(len(g.mats))], dtype=object)
        mat.append(names[np.minimum(g.mi[g.tri_poly[tm]], len(g.mats) - 1)])
    V = np.concatenate(verts)
    T = np.concatenate(tris)
    return (BVHTree.FromPolygons(V.tolist(), T.tolist(), all_triangles=True), np.concatenate(owner),
            np.concatenate(mat))


def visible_from(occ, eyes, lo, hi, self_id, building=None):
    """True unless every ray from every eye to the box's corners and centre hits another chunk first. A hit on another
    part of the same linked `building` counts as seeing it: a wall behind its own balconies is not hidden."""
    pts = [Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    pts.append(Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2)))
    for e in eyes:
        for p in pts:
            d = p - e
            dist = d.length
            if dist < RAY_EPS:
                return True
            hit = occ.bvh.ray_cast(e, d / dist, dist - RAY_EPS)
            if hit[0] is None or occ.owner[hit[2]] == self_id:
                return True
            if building and occ.building[occ.owner[hit[2]]] == building:
                return True
    return False


# ---------------------------------------------------------------- materials
def principled(m):
    return next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.node_tree else None


def pbr(name, color, rough, metal, night=None):
    m = tag(bpy.data.materials.new(name))
    if principled(m) is None:
        m.use_nodes = True
    b = principled(m)
    b.inputs["Base Color"].default_value = (*color[:3], 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if night is not None:
        m["night_emissive"] = [float(x) for x in night]
    return m


def pbr_values(m):
    """((r, g, b), roughness, metallic) the export takes from a scene material."""
    b = principled(m)
    if b is None:
        return tuple(m.diffuse_color[:3]), DEFAULT_ROUGH, 0.0
    bc = b.inputs["Base Color"]
    return (tuple(m.diffuse_color[:3]) if bc.is_linked else tuple(bc.default_value[:3]),
            b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value)


class Materials:
    """Simple-PBR export twins of the scene's materials, created on first use and cached by out-name."""

    def __init__(self):
        self.cache = {}

    def out_name(self, src, special):
        if src == FAR_WALL:
            return NIGHT_FARBLOCKS
        if (special == "well_ring" and src == "MAT_AP_Cyan") or src == "MAT_BK_WellGlow":
            return NIGHT_WELL
        if special == "lantern" and src in ("MAT_AP_Cyan", "MAT_AP_Glow", "MAT_BK_Heart"):
            return NIGHT_CYAN
        if special == TEXT_OBJECT:
            return "HERO_TextPale"
        if src in NIGHT_WINDOWS + NIGHT_BANDS or src in NIGHT_BUILDINGS:
            return "NIGHT_" + src
        return "HERO_" + (src or "default")

    def palette_name(self, out, src, band="near"):
        """The palette material a joined tile mesh puts `out` under, or None to keep it as its own material:
        night materials (found by name on the page) and NO_AO_MATERIALS stay apart."""
        if not out.startswith("HERO_") or src in NO_AO_MATERIALS:
            return None
        b = principled(self.get(out, src))
        pair = b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value
        if band == "lantern":
            return LANTERN_PAL + ("_GOLD" if pair[1] > 0.4 else "")
        return hg.palette_name(*(pair if band in ("near", "tram") else hg.far_class(*pair)))

    def palette(self, name):
        m = self.cache.get(name)
        if m is None:
            r, mt = (0.6, 0.0) if name in (FACADE, LANTERN_PAL) else (0.3, 0.8) if name.startswith(LANTERN_PAL) else hg.palette_class(name)
            m = self.cache[name] = pbr(name, (1.0, 1.0, 1.0), r, mt)
        return m

    def flower(self, k):
        name = f"HERO_MAT_AP_Flower{k}"
        if name not in self.cache:
            self.cache[name] = pbr(name, FLOWERS[k], 0.8, 0.0)
        return self.cache[name]

    def pictured(self, name, color, glow=None):
        """A material whose colour (and glow, or alpha without one) comes from a picture."""
        m = self.cache[name] = pbr(name, (1, 1, 1), 0.8, 0.0, [1, 1, 1, far_atlas.GLOW] if glow else None)
        t, b = m.node_tree, principled(m)
        tex = t.nodes.new("ShaderNodeTexImage")
        tex.image = color
        t.links.new(tex.outputs["Color"], b.inputs["Base Color"])
        if glow:
            tex = t.nodes.new("ShaderNodeTexImage")
            tex.image = glow
            t.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 1.0
        else:
            t.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
        return m

    def tinted(self, out, src, k):
        """`out` with its colour multiplied by TINTS[k]: only ever a palette mesh's source colour."""
        name = f"{out}~{k}"
        m = self.cache.get(name)
        if m is None:
            c = principled(self.get(out, src)).inputs["Base Color"].default_value
            m = self.cache[name] = pbr(name, [a * t for a, t in zip(c, TINTS[k])], 0.6, 0.0)
        return m

    def toned(self, hexa):
        """A plain colour from hero_geom.TOWER_COLORS: like tinted(), only ever a palette mesh's source colour."""
        name = "HERO_TONE_" + hexa
        if name not in self.cache:
            self.cache[name] = pbr(name, hg.srgb_linear(hexa), 0.6, 0.0)
        return self.cache[name]

    def get(self, out, src):
        m = self.cache.get(out)
        if m:
            return m
        if out == "HERO_TextPale":
            m = pbr(out, TEXT_COLOR, TEXT_ROUGHNESS, 0.0)
        elif out == NIGHT_LAMP:
            m = pbr(out, LAMP_HEAD_COLOR, LAMP_HEAD_ROUGH, 0.0, NIGHT_EMISSIVE["lamp"])
        elif out == NIGHT_FESTOON:
            m = pbr(out, LAMP_HEAD_COLOR, LAMP_HEAD_ROUGH, 0.0, NIGHT_EMISSIVE["festoon"])
        elif out == "HERO_LampBanner":
            m = pbr(out, (1, 1, 1), 0.8, 0.0)
        elif out == "HERO_LampPole":
            m = pbr(out, LAMP_POLE_COLOR, LAMP_POLE_ROUGH, LAMP_POLE_METAL)
        else:
            sm = bpy.data.materials.get(src) if src else None
            color, rough, metal = pbr_values(sm) if sm else (DEFAULT_COLOR, DEFAULT_ROUGH, 0.0)
            color = PLANT_COLORS.get(src, color)
            night = (NIGHT_EMISSIVE["cyan"] if out in (NIGHT_CYAN, NIGHT_WELL) else
                     NIGHT_EMISSIVE["window"] if src in NIGHT_WINDOWS else
                     NIGHT_EMISSIVE["band"] if src in NIGHT_BANDS else
                     NIGHT_EMISSIVE[NIGHT_BUILDINGS[src]] if src in NIGHT_BUILDINGS else None)
            m = pbr(out, color, rough, metal, night)
        self.cache[out] = m
        return m


# ---------------------------------------------------------------- mesh building
def poly_loops(ls, lt, sel):
    """Loop indices of polygons `sel` in order, and each selected polygon's new loop start."""
    n = lt[sel]
    starts = np.cumsum(n) - n
    return np.arange(n.sum()) - np.repeat(starts, n) + np.repeat(ls[sel], n), starts


class Builder:
    """Accumulates polygons from many chunks into one mesh."""

    def __init__(self):
        self.co, self.lv, self.ls, self.mi, self.mats, self.nv, self.nl = [], [], [], [], [], 0, 0
        self.bld = []
        self.vmap = {}   # id(co) -> (co, new vertex index per source vertex, -1 = not added yet)

    def add(self, co, lv, ls, lt, sel, mat_idx, building=False):
        """Add the polygons `sel`. Adds that pass the same `co` array (chunks of one instance) share their
        vertices, so normals and AO stay continuous across the chunk boundaries."""
        loops, starts = poly_loops(ls, lt, sel)
        vids = lv[loops]
        uniq, inv = np.unique(vids, return_inverse=True)
        if id(co) not in self.vmap:   # co is kept in the entry so its id can't be reused
            self.vmap[id(co)] = (co, np.full(len(co), -1, np.int64))
        vmap = self.vmap[id(co)][1]
        fresh = uniq[vmap[uniq] < 0]
        vmap[fresh] = self.nv + np.arange(len(fresh))
        self.co.append(co[fresh])
        self.bld.append(np.full(len(fresh), float(building), np.float32))
        self.lv.append(vmap[uniq][inv.ravel()])
        self.ls.append(starts + self.nl)
        self.mi.append(mat_idx)
        self.nv += len(fresh)
        self.nl += len(loops)

    def mat_index(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def mesh(self, name):
        me = tag(bpy.data.meshes.new(name))
        co = np.concatenate(self.co)
        me.vertices.add(len(co)); me.vertices.foreach_set("co", co.astype(np.float32).ravel())
        lv = np.concatenate(self.lv)
        me.loops.add(len(lv)); me.loops.foreach_set("vertex_index", lv.astype(np.int32))
        ls = np.concatenate(self.ls)
        me.polygons.add(len(ls)); me.polygons.foreach_set("loop_start", ls.astype(np.int32))
        me.polygons.foreach_set("material_index", np.concatenate(self.mi).astype(np.int32))
        me.update(calc_edges=True)
        bld = np.concatenate(self.bld)
        if bld.any():
            me.attributes.new(BUILDING_ATTR, "FLOAT", "POINT").data.foreach_set("value", bld)
        if me.validate(verbose=False):
            print("export_hero: fixed invalid geometry in", name, flush=True)
        smooth_by_angle(me)
        for m in self.mats:
            me.materials.append(m)
        return me


def smooth_by_angle(me):
    """Shade smooth, with edges sharper than SMOOTH_ANGLE_DEG kept hard. Replaces the source faces' own
    smooth flags: the merged meshes lose the sources' sharp edges, so a face flagged smooth otherwise
    blends its normals across 90-degree corners."""
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(SMOOTH_ANGLE_DEG))


def smooth_ao(me, passes=AO_SMOOTH_PASSES):
    """Average the baked AO per vertex, then blend each vertex with its edge neighbours `passes` times.
    Cycles bakes vertex AO at the exact vertex position, so corners that touch other geometry (the foot of
    each well-ring riser) come out black or white by float luck; alternating neighbours drew a sawtooth.
    Linked buildings are left out of the blending: their short frames and long walls would smear into each other."""
    attr = me.color_attributes.get("AO")
    nl, nv = len(me.loops), len(me.vertices)
    if attr is None or nl == 0:
        return
    col = np.empty(nl * 4, np.float32); attr.data.foreach_get("color", col)
    col = col.reshape(-1, 4)
    lv = np.empty(nl, np.int64); me.loops.foreach_get("vertex_index", lv)
    ev = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ev)
    a, b = ev[0::2], ev[1::2]
    deg = np.bincount(a, minlength=nv) + np.bincount(b, minlength=nv)
    v = np.bincount(lv, col[:, 0], nv) / np.maximum(np.bincount(lv, minlength=nv), 1)
    bld = me.attributes.get(BUILDING_ATTR)
    raw = np.zeros(nv, bool)
    if bld is not None:
        w = np.empty(nv, np.float32); bld.data.foreach_get("value", w)
        raw = w > 0.5
        v[raw] = BUILDING_AO_FLOOR + (1 - BUILDING_AO_FLOOR) * v[raw]
        me.attributes.remove(bld)
        attr = me.color_attributes.get("AO")
    for _ in range(passes):
        nsum = np.bincount(a, v[b], nv) + np.bincount(b, v[a], nv)
        v = np.where((deg > 0) & ~raw, 0.5 * v + 0.5 * nsum / np.maximum(deg, 1), v)
    col[:, :3] = v[lv, None]
    attr.data.foreach_set("color", col.ravel())


def black_faces(me):
    """Indices of the faces whose every corner baked black (nothing open within AO_DISTANCE), linked buildings
    left out: a dark room behind glass is black too, and seen. Call it before smooth_ao()."""
    attr = me.color_attributes.get("AO")
    nl, nv, npoly = len(me.loops), len(me.vertices), len(me.polygons)
    if attr is None or not npoly:
        return np.empty(0, np.int64)
    col = np.empty(nl * 4, np.float32); attr.data.foreach_get("color", col)
    lv = np.empty(nl, np.int64); me.loops.foreach_get("vertex_index", lv)
    ls = np.empty(npoly, np.int64); me.polygons.foreach_get("loop_start", ls)
    top = np.zeros(nv, np.float32)
    np.maximum.at(top, lv, col.reshape(-1, 4)[:, 0])
    bld = me.attributes.get(BUILDING_ATTR)
    if bld is not None:
        w = np.empty(nv, np.float32); bld.data.foreach_get("value", w)
        top[w > 0.5] = 1.0
    order = np.argsort(ls)                          # reduceat wants the faces' first corners in order
    lit = np.empty(npoly, np.float32)
    lit[order] = np.maximum.reduceat(top[lv], ls[order])
    return np.nonzero(lit <= BURIED_AO)[0]


def drop_buried(me, faces, occ, eyes):
    """Delete those of the black `faces` over BURIED_AREA that no eye can see: the ray to the centre and to each corner (drawn in a
    little) stops at something else first. The canal wall under the plaza is a stack of stone courses whose hidden
    beds, split for the bake, were a third of the model. Returns how many went."""
    gone = []
    for f in faces:
        p = me.polygons[f]
        if p.area < BURIED_AREA:
            continue
        mid = Vector(p.center)
        pts = [mid] + [me.vertices[v].co.lerp(mid, 0.05) for v in p.vertices]
        for e in eyes:
            for q in pts:
                d = q - e
                hit = occ.bvh.ray_cast(e, d.normalized(), d.length - RAY_EPS)
                if hit[0] is None:
                    break
            else:
                continue
            break
        else:
            gone.append(f)
    if gone:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[f] for f in gone], context="FACES")
        bm.to_mesh(me)
        bm.free()
    return len(gone)


def palettise(me, pal):
    """Write each polygon's material base colour (linear) to the corner colour BASE_ATTR, then give the mesh
    the single palette material `pal`. Subdivision and Decimate interpolate it with the other corner data."""
    cols = np.array([tuple(principled(m).inputs["Base Color"].default_value[:3]) for m in me.materials], np.float32)
    npoly, nl = len(me.polygons), len(me.loops)
    mi = np.empty(npoly, np.int64); me.polygons.foreach_get("material_index", mi)
    ls = np.empty(npoly, np.int64); me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(npoly, np.int64); me.polygons.foreach_get("loop_total", lt)
    loop_poly = np.empty(nl, np.int64)
    loop_poly[np.repeat(ls, lt) + (np.arange(lt.sum()) - np.repeat(np.cumsum(lt) - lt, lt))] = np.repeat(np.arange(npoly), lt)
    col = np.ones((nl, 4), np.float32)
    col[:, :3] = cols[mi[loop_poly]]
    attr = me.color_attributes.new(BASE_ATTR, "FLOAT_COLOR", "CORNER")
    attr.data.foreach_set("color", col.ravel())
    me.materials.clear()
    me.materials.append(pal)
    me.polygons.foreach_set("material_index", np.zeros(npoly, np.int32))


def apply_base(me):
    """Multiply the AO corner colour by BASE_ATTR (palettise) and drop BASE_ATTR. No-op without it."""
    base = me.color_attributes.get(BASE_ATTR)
    if base is None:
        return
    ao = me.color_attributes.get("AO")
    if ao is None:
        raise RuntimeError(f"export_hero: {me.name} has {BASE_ATTR} but no AO")
    nl = len(me.loops)
    b = np.empty(nl * 4, np.float32); base.data.foreach_get("color", b)
    a = np.empty(nl * 4, np.float32); ao.data.foreach_get("color", a)
    b, a = b.reshape(-1, 4), a.reshape(-1, 4)
    a[:, :3] *= b[:, :3]
    ao.data.foreach_set("color", a.ravel())
    me.color_attributes.remove(base)
    ao = me.color_attributes.get("AO")
    me.color_attributes.active_color = ao
    me.color_attributes.render_color_index = me.color_attributes.active_color_index


def ao_white(me):
    attr = me.color_attributes.get("AO") or me.color_attributes.new("AO", "BYTE_COLOR", "CORNER")
    attr.data.foreach_set("color", np.ones(len(me.loops) * 4, np.float32))
    me.color_attributes.active_color = attr
    me.color_attributes.render_color_index = me.color_attributes.active_color_index
    return attr


def tree_shade(me):
    """Shade a plant like a crown in daylight: cooler and darker below and inside, lighter and warmer on top, with
    each leaf a little different. No bake: the plants are instanced."""
    attr = ao_white(me)
    n = len(me.polygons)
    if not n:
        return
    c, pn = np.empty(n * 3), np.empty(n * 3)
    me.polygons.foreach_get("center", c); me.polygons.foreach_get("normal", pn)
    c, pn = c.reshape(-1, 3), pn.reshape(-1, 3)
    lo, hi = c.min(0), c.max(0)
    mid, half = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1e-3)
    out = np.clip(np.linalg.norm((c - mid) / half, axis=1), 0, 1.2) / 1.2
    v = 0.4 + 0.24 * (c[:, 2] - lo[2]) / (2 * half[2]) + 0.16 * (pn[:, 2] * 0.5 + 0.5) + 0.14 * out
    v += (np.modf(np.abs(np.sin(c @ np.array((12.9898, 78.233, 37.719)))) * 43758.5453)[0] - 0.5) * 0.14
    v = np.clip(v, 0, 1)[:, None]
    col = np.ones((len(me.loops), 4), np.float32)
    lt = np.empty(n, np.int64); me.polygons.foreach_get("loop_total", lt)
    tone = v * (np.array((0.8, 0.95, 1.0)) * (1 - v) + np.array((1.0, 1.0, 0.86)) * v) / 0.92
    col[:, :3] = np.repeat(np.clip(tone, 0, 1), lt, axis=0)
    attr.data.foreach_set("color", col.ravel())


def subdivide_long(me, limit):
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(SUBDIV_MAX_PASSES):
        bm.edges.ensure_lookup_table()
        edges = [e for e in bm.edges if limit < e.calc_length() <= SUBDIV_MAX_EDGE]
        if not edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()


# ---------------------------------------------------------------- props helpers
def ground(occ, x, y, top=GROUND_TOP):
    """(z, owner name) of the first walkable surface below (x, y), skipping skywalks, trees, facades etc., and the
    linked buildings: their eaves hang over the pavement."""
    h = cast(occ.ray, (x, y, top), (0, 0, -1), 2 * top, NOT_GROUND + occ.buildings)
    return (None, None) if h is None else (h[0].z, h[1])


def probe(occ, o, d, dist, skip=IDLE_SKIP):
    """(location, normal, triangle, owner name) of the first hit along o + t d (t <= dist) whose owner doesn't
    start with `skip`, or None. The normal is turned to face back along the ray."""
    o, d = Vector(o), Vector(d)
    for _ in range(CAST_MAX_HOPS):
        loc, n, tri, t = occ.bvh.ray_cast(o, d, dist)
        if loc is None:
            return None
        name = occ.src[occ.owner[tri]]
        if not name.startswith(skip):
            return loc, (-n if n.dot(d) > 0 else n), tri, name
        dist -= t + CAST_NUDGE
        o = loc + d * CAST_NUDGE
        if dist <= 0:
            return None
    return None


class IdleProbes:
    """Downward and sideways probes for idle_spots(): `down` reports the level and the triangle under (x, y)."""
    DOWN = Vector((0, 0, -1))

    def __init__(self, occ, kept_ids):
        self.occ, self.kept = occ, kept_ids

    def down(self, x, y, top=GROUND_TOP):
        """(z, |normal z|, triangle, owner) of the first non-IDLE_SKIP surface below (x, y), or None."""
        h = probe(self.occ, (x, y, top), self.DOWN, 2 * top)
        return None if h is None else (h[0].z, abs(h[1].z), h[2], h[3])

    def z(self, q):
        h = self.down(q.x, q.y)
        return None if h is None or h[1] < IDLE_FLAT_NZ or not self.usable(h[2], h[3]) else h[0]

    def usable(self, tri, owner):
        """Exported geometry, not water, not a facade/roof or street furniture (NOT_GROUND)."""
        return (int(self.occ.owner[tri]) in self.kept and self.occ.mat[tri] not in (WATER_MATERIAL, "MAT_BK_WellWater")
                and not owner.startswith(NOT_GROUND))

    def free(self, o, d, dist):
        return probe(self.occ, o, d, dist) is None

    def sides_clear(self, base, z0, face, hs):
        """Room for a body at `base` (x, y) on the level `z0`: rays IDLE_SIDE_D to the left and right of `face`
        at heights `hs` above z0 run free, and the level IDLE_SIDE_D to either side is z0 (hero_geom.side_points)."""
        for sx, sy in hg.side_dirs(face.x, face.y):
            d = Vector((sx, sy, 0))
            if not all(self.free(Vector((base.x, base.y, z0 + h)), d, IDLE_SIDE_D) for h in hs):
                return False
        return hg.lean_profile(z0, [self.z(Vector(q)) for q in hg.side_points(base, face, IDLE_SIDE_D)], IDLE_TOL)


def idle_height_map(pr, cam_xy):
    """Grid (IDLE_GRID, world-aligned) of the first surface below each point within IDLE_RANGE (in x, y) of the
    camera path: (xs, ys, z, nz, ok, own) arrays, z NaN where nothing was hit. ok: level and usable (IdleProbes);
    own: the surface's owner name ("" where nothing was hit)."""
    lo, hi = cam_xy.min(0) - IDLE_RANGE, cam_xy.max(0) + IDLE_RANGE
    xs = np.arange(math.floor(lo[0] / IDLE_GRID), math.ceil(hi[0] / IDLE_GRID) + 1) * IDLE_GRID
    ys = np.arange(math.floor(lo[1] / IDLE_GRID), math.ceil(hi[1] / IDLE_GRID) + 1) * IDLE_GRID
    z = np.full((len(ys), len(xs)), np.nan)
    nz = np.zeros_like(z)
    ok = np.zeros(z.shape, bool)
    own = np.full(z.shape, "", dtype=object)
    for j, y in enumerate(ys):
        dy = cam_xy[:, 1] - y
        for i, x in enumerate(xs):
            if np.min((cam_xy[:, 0] - x) ** 2 + dy ** 2) > IDLE_RANGE ** 2:
                continue
            h = pr.down(float(x), float(y))
            if h is None:
                continue
            z[j, i], nz[j, i], own[j, i] = h[0], h[1], h[3]
            ok[j, i] = h[1] >= IDLE_FLAT_NZ and pr.usable(h[2], h[3])
    return xs, ys, z, nz, ok, own


def sit_spot(pr, top_z, low_xy, d):
    """A seat on the ledge whose riser is met going from `low_xy` (the lower side) along `d` (toward the ledge),
    or None: (edge point at the ledge top, facing out over the drop, drop)."""
    occ = pr.occ
    h = probe(occ, Vector((low_xy[0], low_xy[1], top_z - 0.1)), d, IDLE_GRID * 1.5)
    if h is None or abs(h[1].z) > IDLE_WALL_NZ:
        return None
    face = Vector((h[1].x, h[1].y)).normalized()
    edge = h[0].to_2d()
    top = pr.z(edge - face * 0.05)
    if top is None or abs(top - top_z) > IDLE_TOL:
        return None
    drop = hg.sit_profile(top, [pr.z(edge - face * b) for b in SIT_BEHIND],
                          [pr.z(edge + face * f) for f in SIT_FRONT], SIT_DROP, IDLE_TOL)
    if drop is None:
        return None
    e3 = Vector((edge.x, edge.y, top))
    f3 = face.to_3d()
    if not (pr.free(e3 + f3 * 0.02 + Vector((0, 0, 0.1)), f3, SIT_KNEE_CLEAR)
            and pr.free(e3 - f3 * 0.15 + Vector((0, 0, 0.05)), Vector((0, 0, 1)), SIT_HEAD_CLEAR)
            and pr.free(e3 + Vector((0, 0, SIT_BACK_H)), -f3, SIT_BACK_CLEAR)):
        return None
    if not pr.sides_clear(edge - face * SIT_SEAT_IN, top, face, SIT_SIDE_HS):
        return None
    return e3, face, drop


def lean_spot(pr, ground_z, xy, d):
    """A wall or railing to lean on, met going from the ground at `xy` along `d`, or None: (wall-foot point on
    the ground, facing away from the wall). The contact is the nearest vertical surface at LEAN_CONTACT_HS
    (a railing's handrail or a wall); nothing lower may stick out past it, so the legs stay clear."""
    occ = pr.occ
    hits = []
    for h_ in LEAN_CONTACT_HS:
        h = probe(occ, Vector((xy[0], xy[1], ground_z + h_)), d, IDLE_GRID * 1.5)
        if h is not None and abs(h[1].z) <= IDLE_WALL_NZ:
            hits.append(((h[0] - Vector((xy[0], xy[1], h[0].z))).length, h, h_))
    if not hits:
        return None
    dist, hit, contact_h = min(hits, key=lambda t: t[0])
    face = Vector((hit[1].x, hit[1].y)).normalized()
    if face.dot(Vector(d).to_2d()) > -0.7:
        return None
    for h_ in LEAN_LEG_HS:
        h = probe(occ, Vector((xy[0], xy[1], ground_z + h_)), d, dist)
        if h is not None and (h[0].to_2d() - Vector(xy)).length < dist - LEAN_STICK_OUT:
            return None
    foot2 = hit[0].to_2d() + face * 0.02
    gz = pr.z(foot2 + face * 0.1)
    if gz is None or abs(gz - ground_z) > IDLE_TOL:
        return None
    if not hg.lean_profile(gz, [pr.z(foot2 + face * f) for f in LEAN_FRONT], IDLE_TOL):
        return None
    foot = Vector((foot2.x, foot2.y, gz))
    f3 = face.to_3d()
    if not all(pr.free(foot + f3 * 0.05 + Vector((0, 0, h_)), f3, LEAN_CLEAR_D) for h_ in LEAN_CLEAR_HS):
        return None
    body = probe(occ, foot + f3 * LEAN_BODY_D + Vector((0, 0, LEAN_BODY_H)), -f3, LEAN_BODY_D)
    if body is not None and (body[0] - foot).to_2d().length > LEAN_STICK_OUT:
        return None
    if not pr.sides_clear(foot2 + face * LEAN_BODY_D, gz, face, LEAN_SIDE_HS):
        return None
    return foot, face, wall_top(pr, hit[0].to_2d(), face, gz, contact_h)


def wall_top(pr, contact, face, gz, contact_h):
    """Height (m above the ground gz) of the top of the wall or railing whose face is at `contact` (x, y),
    facing `face`, or None for a wall taller than LEAN_TOP_HS (for a forward lean, forearms on the top).
    Rays toward the face are scanned up from the contact height (hero_geom.wall_top); a downward ray just
    behind the face then finds the top itself (a railing too thin for it keeps the scan's estimate)."""
    f3 = face.to_3d()
    hs = [contact_h] + [h for h in LEAN_TOP_HS if h > contact_h]
    o = Vector((contact.x, contact.y, 0)) + f3 * LEAN_BODY_D
    hits = [probe(pr.occ, o + Vector((0, 0, gz + h)), -f3, LEAN_BODY_D + LEAN_TOP_REACH) is not None for h in hs]
    top = hg.wall_top(hs, hits)
    if top is None:
        return None
    q = contact - face * 0.03
    h = probe(pr.occ, Vector((q.x, q.y, gz + top + 0.02)), Vector((0, 0, -1)), 0.2)
    if h is not None and abs(h[1].z) >= 0.7:
        return round(h[0].z - gz, 3)
    return round(top - 0.025, 3)


def area_of(p2, well_c, fwd, side, pave_out):
    """'well' within WELL_AREA_R of the well centre, 'avenue' along it (to AVENUE_AREA_PAD past the pavement), else 'other'."""
    q = p2 - well_c.to_2d()
    along, across = q.dot(fwd), abs(q.dot(side))
    return ("well" if q.length < WELL_AREA_R else
            "avenue" if 0 <= along <= AVENUE_START + AVENUE_LEN and across <= pave_out + AVENUE_AREA_PAD else "other")


def seen_from(occ, eyes, tgt):
    """True if a ray from some eye reaches `tgt` unblocked."""
    for e in eyes:
        v = tgt - e
        if occ.bvh.ray_cast(e, v.normalized(), v.length - RAY_EPS)[0] is None:
            return True
    return False


def idle_spots(pr, hm, cam_path, samples, frusta, walk_lines, route_lines, well_c, fwd, side, pave_out, debug=None):
    """Candidate spots for idle people in the kept scene. Sit: a level ledge top with a SIT_DROP drop in front
    (any riser the height map crosses); lean: a vertical surface at LEAN_CONTACT_HS (a wall or a railing's
    handrail) with level free ground in front. Kept only clear of the camera (WALK_CAMERA_CLEARANCE at the
    chest, every frame), of the walk path lines (IDLE_PATH_CLEARANCE), of water and of each other
    (IDLE_SPACING), at street level (IDLE_LEVEL: no roofs), within IDLE_RANGE, in view and seen from at least one sample camera,
    and ROUTE_IDLE_CLEAR from the robot routes (Blender x, y lines). `pr`: IdleProbes; `hm`: idle_height_map().
    Returns (spots in glTF space, sorted by position; counts)."""
    occ = pr.occ
    cams = np.array([tuple(c) for c in cam_path])
    xs, ys, z, nz, ok, _own = hm
    counts = {"cells": int(np.isfinite(z).sum()), "level_cells": int(ok.sum())}
    if debug is not None:
        debug.update(xs=xs, ys=ys, z=z, ok=ok)
    raw = []
    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for j, i in zip(*np.nonzero(ok)):
        x, y, zc = float(xs[i]), float(ys[j]), float(z[j, i])
        for di, dj in dirs:
            jj, ii = j + dj, i + di
            if not (0 <= jj < len(ys) and 0 <= ii < len(xs)) or not np.isfinite(z[jj, ii]):
                continue
            dz = float(z[jj, ii]) - zc
            d = Vector((di, dj, 0))
            if ok[jj, ii] and SIT_DROP[0] - IDLE_TOL <= -dz <= SIT_DROP[1] + IDLE_TOL:
                # (x, y) is on the ledge, the neighbour below it: probe from the neighbour back toward it
                s_ = sit_spot(pr, zc, (float(xs[ii]), float(ys[jj])), -d)
                if s_:
                    raw.append(("sit", s_[0], s_[1], s_[2], None))
            elif not ok[jj, ii] or abs(dz) > IDLE_TOL:
                # anything but more of the same ground: a wall, a railing (thin: its base or nothing is
                # what the height map sees), a drop
                l_ = lean_spot(pr, zc, (x, y), d)
                if l_:
                    raw.append(("lean", l_[0], l_[1], None, l_[2]))
    counts["raw"] = len(raw)
    if debug is not None:
        debug["raw"] = np.array([(pose == "sit", p.x, p.y, p.z, f.x, f.y, dr or 0) for pose, p, f, dr, _t in raw])
    eyes = [Vector(s[1]) for s in samples]
    walk_pts = np.array([q for line in walk_lines for q in line])
    out = []
    dropped = {k: 0 for k in ("camera", "range", "walk_path", "robot_route", "level", "frustum", "unseen")}
    for pose, p, face, drop, top in raw:
        feet_z = p.z - (drop or 0.0)
        chest = np.array((p.x, p.y, feet_z + WALK_CHEST_H))
        dist = np.linalg.norm(cams - chest, axis=1)
        if dist.min() < WALK_CAMERA_CLEARANCE:
            dropped["camera"] += 1
            continue
        if np.linalg.norm(cams - np.array(p), axis=1).min() > IDLE_RANGE:
            dropped["range"] += 1
            continue
        reach = p.to_2d() + face * IDLE_BODY_REACH
        if any(min(hg.polyline_dist((p.x, p.y), line), hg.polyline_dist((reach.x, reach.y), line)) < IDLE_PATH_CLEARANCE
               for line in walk_lines):
            dropped["walk_path"] += 1
            continue
        if any(min(hg.polyline_dist((p.x, p.y), line), hg.polyline_dist((reach.x, reach.y), line)) < ROUTE_IDLE_CLEAR
               for line in route_lines):
            dropped["robot_route"] += 1
            continue
        street = walk_pts[np.argmin(np.sum((walk_pts[:, :2] - (p.x, p.y)) ** 2, axis=1)), 2]
        if abs(feet_z - street) > IDLE_LEVEL:
            dropped["level"] += 1
            continue
        lo, hi = (p.x - 0.4, p.y - 0.4, feet_z), (p.x + 0.4, p.y + 0.4, feet_z + 1.7)
        if not in_view(lo, hi, frusta):
            dropped["frustum"] += 1
            continue
        if not seen_from(occ, eyes, p + Vector((0, 0, IDLE_VIEW_H))):
            dropped["unseen"] += 1
            continue
        out.append((pose, p, face, drop, top, area_of(p.to_2d(), well_c, fwd, side, pave_out)))
    counts["raw_poses"] = {k: sum(1 for r in raw if r[0] == k) for k in ("sit", "lean")}
    counts["dropped"] = dropped
    counts["clear"] = len(out)
    out.sort(key=lambda s: (round(s[1].x, 3), round(s[1].y, 3), s[0]))
    out = [out[k] for k in hg.thin_spots([(s[1].x, s[1].y) for s in out], IDLE_SPACING)]
    counts["spaced"] = len(out)
    picked = []
    for pose in ("sit", "lean"):
        picked += hg.stride_pick([s for s in out if s[0] == pose], IDLE_MAX_SPOTS // 2)
    picked.sort(key=lambda s: (round(s[1].x, 3), round(s[1].y, 3), s[0]))
    spots = []
    for pose, p, face, drop, top, area in picked:
        sp = {"pose": pose, "pos": gl(p), "heading": round(hg.gl_heading(face.x, face.y), 4)}
        if pose == "sit":
            sp["drop"] = round(drop, 3)
        else:
            sp["top"] = top
        sp["area"] = area
        spots.append(sp)
    for key in ("sit", "lean"):
        counts[key] = {a: sum(1 for s in spots if s["pose"] == key and s["area"] == a) for a in ("well", "avenue", "other")}
    tops = [s["top"] for s in spots if s["pose"] == "lean" and s["top"] is not None]
    counts["lean_top"] = {"null": sum(1 for s in spots if s["pose"] == "lean" and s["top"] is None),
                          "set": len(tops), "range": [min(tops), max(tops)] if tops else None}
    return spots, counts


def plan_rings():
    """(scene centre (x, y), [(name, radius, road width)]) of the plan's ring avenues, named as their objects
    (RINGAVE_<district>_<index>), from PLAN_JSON."""
    with open(os.path.join(_here, PLAN_JSON)) as fh:
        plan = json.load(fh)
    rings = []
    for d in plan["districts"]:
        if d.get("enabled") is False:
            continue
        for k, av in enumerate(sorted(d.get("avenues", []), key=lambda a: a["r"])):
            rings.append((f"ring_{d['id']}_{k}", float(av["r"]), float(min(av.get("road", 12), av["w"] - 4))))
    return tuple(plan["scene"]["center"]), rings


def route_z(pr, q, trees):
    """Ground height under q (x, y) the robot can stand on, or None: level, not water, not a facade or street
    furniture (exported or not: the robot also walks where it is hidden), headroom ROBOT_H, no tree trunk within
    ROUTE_TREE_CLEAR."""
    h = pr.down(q.x, q.y)
    if h is None or h[1] < IDLE_FLAT_NZ or pr.occ.mat[h[2]] == WATER_MATERIAL or h[3].startswith(NOT_GROUND):
        return None
    if len(trees) and np.min(np.sum((trees - (q.x, q.y)) ** 2, axis=1)) < ROUTE_TREE_CLEAR ** 2:
        return None
    if not pr.free(Vector((q.x, q.y, h[0] + 0.2)), Vector((0, 0, 1)), ROBOT_H):
        return None
    return h[0]


def robot_routes(pr, samples, view16, cam_path, trees, well_c, fwd, side, rings, debug=None):
    """Routes across the hero view for the robot: the ring avenues and cross streets that cross the hero avenue.

    Cross lines square to the avenue every ROUTE_SCAN_STEP over ROUTE_RANGE count where the ground is walkable
    (route_z, steps up to ROBOT_STEP_MAX: hero_geom.walk_run) ROUTE_MIN_REACH to both sides of the axis; runs of
    them at least ROUTE_MIN_W wide are the crossings (hero_geom.bands). A crossing holding a ring avenue gets one
    route per RING_LANES offset, following the ring's arc; any other gets one straight route down its middle.
    Each route is walkable to ROBOT_HALF_W either side, ROBOT_CAMERA_CLEARANCE from the camera, ordered screen
    left to right, and trimmed to ROUTE_PAD past the part some sample camera's 16:9 view sees (in frustum and
    unoccluded at ROBOT_VIEW_H); one that can't run ROUTE_PAD on past it on both sides (it would pop in) is
    dropped. Returns (routes in glTF space, their Blender x, y lines, counts)."""
    occ = pr.occ
    centre2 = well_c.to_2d()
    cams = np.array([tuple(c) for c in cam_path])
    ts = np.arange(-ROUTE_REACH, ROUTE_REACH + 1e-6, ROUTE_STEP)
    mid = int(np.argmin(np.abs(ts)))
    need = int(round(ROUTE_MIN_REACH / ROUTE_STEP))
    alongs = np.arange(ROUTE_RANGE[0], ROUTE_RANGE[1] + 1e-6, ROUTE_SCAN_STEP)
    flags, scan = [], []
    for a in alongs:
        zs = [route_z(pr, centre2 + fwd * float(a) + side * float(t), trees) for t in ts]
        scan.append([np.nan if z_ is None else z_ for z_ in zs])
        run = hg.walk_run(zs, mid, ROBOT_STEP_MAX)
        flags.append(run is not None and run[0] <= mid - need and run[1] >= mid + need)
    found = [(float(alongs[i]), float(alongs[j])) for i, j in hg.bands(flags, int(round(ROUTE_MIN_W / ROUTE_SCAN_STEP)))]
    counts = {"crossings": [[round(a, 1), round(b, 1)] for a, b in found], "dropped": {}}
    if debug is not None:
        debug.update(route_alongs=alongs, route_ts=ts, route_flags=np.array(flags), route_scan=np.array(scan),
                     route_trees=trees)

    lanes = []
    for a, b in found:
        hit = False
        for name, r, road, centre in rings:
            for k, f in enumerate(RING_LANES):
                rr = r + f * road
                s_r = hg.ring_crossing(tuple(centre2), tuple(fwd), centre, rr)
                if s_r is not None and a + ROBOT_HALF_W <= s_r <= b - ROBOT_HALF_W:
                    lanes.append((f"{name}_{'in' if f < 0 else 'out'}", "ring", s_r, (centre, rr)))
                    hit = True
        if not hit:
            lanes.append((f"street_{int(round((a + b) / 2))}", "street", (a + b) / 2, None))

    routes, lines = [], []
    for name, kind, s0, ring in lanes:
        x0 = centre2 + fwd * s0
        if ring is None:
            pts2 = [x0 + side * float(t) for t in ts]
        else:
            c, rr = Vector(ring[0]), ring[1]
            a0 = math.atan2(x0.y - c.y, x0.x - c.x)
            # +t runs screen right: the way round the ring whose tangent points along `side`
            sgn = 1 if Vector((-math.sin(a0), math.cos(a0))).dot(side) > 0 else -1
            pts2 = [c + Vector((math.cos(a0 + sgn * t / rr), math.sin(a0 + sgn * t / rr))) * rr for t in ts]
        zs = []
        for k, q in enumerate(pts2):
            z = route_z(pr, q, trees)
            if z is not None:
                tan = (pts2[min(k + 1, len(pts2) - 1)] - pts2[max(k - 1, 0)]).normalized()
                n = Vector((-tan.y, tan.x))
                for o in (n * ROBOT_HALF_W, -n * ROBOT_HALF_W):
                    zo = route_z(pr, q + o, ())   # trunks are kept ROUTE_TREE_CLEAR off the line itself
                    if zo is None or abs(zo - z) > ROBOT_STEP_MAX:
                        z = None
                        break
            if z is not None and np.min(np.linalg.norm(cams - (q.x, q.y, z + ROBOT_VIEW_H), axis=1)) < ROBOT_CAMERA_CLEARANCE:
                z = None
            zs.append(z)
        run = hg.walk_run(zs, mid, ROBOT_STEP_MAX)
        if run is None:
            counts["dropped"][name] = "blocked at the axis"
            continue
        pts = [Vector((pts2[k].x, pts2[k].y, zs[k])) for k in range(run[0], run[1] + 1)]
        arc = hg.arc_lengths([tuple(p) for p in pts])
        per = []
        for (f, pos, _fwd, _up), planes in zip(samples, view16):
            flags_f = []
            for p in pts:
                lo = (p.x - ROBOT_HALF_W, p.y - ROBOT_HALF_W, p.z)
                hi = (p.x + ROBOT_HALF_W, p.y + ROBOT_HALF_W, p.z + ROBOT_H)
                flags_f.append(hg.aabb_in_frustum(lo, hi, planes) and seen_from(occ, [Vector(pos)], p + Vector((0, 0, ROBOT_VIEW_H))))
            per.append((f, flags_f))
        view = hg.seen_ranges(arc, per)
        if not view:
            counts["dropped"][name] = "never seen"
            continue
        lo_s, hi_s = min(v[1] for v in view), max(v[2] for v in view)
        if lo_s - ROUTE_PAD < arc[0] - 1e-6 or hi_s + ROUTE_PAD > arc[-1] + 1e-6:
            counts["dropped"][name] = f"seen {lo_s:.0f}-{hi_s:.0f} m of {arc[-1]:.0f}: no room to walk in unseen"
            continue
        keep = [k for k, t in enumerate(arc) if lo_s - ROUTE_PAD - ROUTE_STEP < t < hi_s + ROUTE_PAD + ROUTE_STEP]
        pts = [pts[k] for k in keep]
        base = arc[keep[0]]
        arc = [arc[k] - base for k in keep]
        routes.append({
            "name": name, "kind": kind, "along": round(s0, 2),
            "points": [gl(p) for p in pts], "len": round(arc[-1], 2),
            "seen": [round(lo_s - base, 2), round(hi_s - base, 2)],
            "view": [[v[0], round(v[1] - base, 2), round(v[2] - base, 2)] for v in view],
        })
        lines.append([(p.x, p.y) for p in pts])
    counts["routes"] = {r["name"]: {"along": r["along"], "len": r["len"], "seen": r["seen"],
                                    "frames": [r["view"][0][0], r["view"][-1][0]]} for r in routes}
    return routes, lines, counts


def talk_spots(pr, hm, cam_path, samples, frusta, walk_lines, route_lines, idle, well_c, fwd, side, pave_out):
    """Centres of open flat ground for conversation circles, from the idle height map `hm`: every cell within
    the radius (the largest of TALK_RADII that fits) level, usable and within TALK_TOL of the centre, not roadway
    (TALK_NOT_GROUND); rays out from the centre at TALK_CLEAR_HS free to the radius + 0.3 (no wall or railing in
    the circle); TALK_HEADROOM free above the centre and the rim. Kept clear of the camera (WALK_CAMERA_CLEARANCE
    from the chest at the rim, every frame), of the walk paths (IDLE_PATH_CLEARANCE past the rim), of the robot
    routes (ROUTE_IDLE_CLEAR), of the idle spots (TALK_IDLE_GAP), at street level (IDLE_LEVEL), within
    IDLE_RANGE, in view and seen from a sample camera; TALK_SPACING between rims (largest circles first).
    Returns (spots in glTF space: {pos, radius, area}, counts)."""
    occ = pr.occ
    xs, ys, z, nz, ok, own = hm
    cams = np.array([tuple(c) for c in cam_path])
    eyes = [Vector(s[1]) for s in samples]
    walk_pts = np.array([q for line in walk_lines for q in line])
    idle_xy = np.array([(sp["pos"][0], -sp["pos"][2]) for sp in idle]) if idle else np.zeros((0, 2))
    road = np.vectorize(lambda o: o.startswith(TALK_NOT_GROUND))(own) if own.size else own
    good = ok & ~road
    discs = [(r, hg.disc_offsets(r, IDLE_GRID)) for r in TALK_RADII]
    up = Vector((0, 0, 1))
    cand, counts = [], {"tried": 0}
    for j in range(0, len(ys), TALK_STRIDE):
        for i in range(0, len(xs), TALK_STRIDE):
            if not good[j, i]:
                continue
            counts["tried"] += 1
            zc = float(z[j, i])
            c = Vector((float(xs[i]), float(ys[j]), zc))
            for r, offs in discs:
                if all(0 <= j + dj < len(ys) and 0 <= i + di < len(xs) and good[j + dj, i + di]
                       and abs(z[j + dj, i + di] - zc) <= TALK_TOL for di, dj in offs):
                    break
            else:
                continue
            dirs = [Vector((math.cos(2 * math.pi * k / TALK_CLEAR_DIRS), math.sin(2 * math.pi * k / TALK_CLEAR_DIRS), 0))
                    for k in range(TALK_CLEAR_DIRS)]
            if not all(pr.free(c + Vector((0, 0, h)), d, r + 0.3) for h in TALK_CLEAR_HS for d in dirs):
                continue
            if not all(pr.free(q + Vector((0, 0, 0.1)), up, TALK_HEADROOM) for q in [c] + [c + d * r for d in dirs]):
                continue
            chest = np.array((c.x, c.y, zc + WALK_CHEST_H))
            dist = np.linalg.norm(cams - chest, axis=1)
            if dist.min() - r < WALK_CAMERA_CLEARANCE or dist.min() > IDLE_RANGE:
                continue
            if any(hg.polyline_dist((c.x, c.y), line) < r + IDLE_PATH_CLEARANCE for line in walk_lines):
                continue
            if any(hg.polyline_dist((c.x, c.y), line) < r + ROUTE_IDLE_CLEAR for line in route_lines):
                continue
            if len(idle_xy) and np.min(np.linalg.norm(idle_xy - (c.x, c.y), axis=1)) < r + TALK_IDLE_GAP:
                continue
            street = walk_pts[np.argmin(np.sum((walk_pts[:, :2] - (c.x, c.y)) ** 2, axis=1)), 2]
            if abs(zc - street) > IDLE_LEVEL:
                continue
            if not in_view((c.x - r, c.y - r, zc), (c.x + r, c.y + r, zc + 1.8), frusta):
                continue
            if not seen_from(occ, eyes, c + Vector((0, 0, IDLE_VIEW_H))):
                continue
            cand.append((r, c))
    counts["clear"] = len(cand)
    cand.sort(key=lambda t: (-t[0], round(t[1].x, 3), round(t[1].y, 3)))
    kept = []
    for r, c in cand:
        if all((c.to_2d() - k.to_2d()).length >= r + rk + TALK_SPACING - 1e-9 for rk, k in kept):
            kept.append((r, c))
    counts["spaced"] = len(kept)
    kept = hg.stride_pick(sorted(kept, key=lambda t: (round(t[1].x, 3), round(t[1].y, 3))), TALK_MAX_SPOTS)
    spots = [{"pos": gl(c), "radius": r, "area": area_of(c.to_2d(), well_c, fwd, side, pave_out)} for r, c in kept]
    counts["areas"] = {a: sum(1 for s in spots if s["area"] == a) for a in ("well", "avenue", "other")}
    return spots, counts


def drone_sky(occ, cam_xy, fwd, side, trees):
    """The top surface (every exported or hidden chunk in the frusta, the Text and skywalks included, trees as
    their boxes) over the area the delivery drones fly: DRONE_SKY_AHEAD along the avenue from the camera,
    DRONE_SKY_BACK behind it and DRONE_SKY_HALF_W either side. Returns (the DRONE_SKY_STEP height map (xs, ys,
    z, nz, tri) with z NaN where nothing was hit, and the DRONE_SKY_CELL grid {origin, cell, nx, nz, h} in
    glTF space: rows by glTF z (Blender -y), h the highest point per cell rounded up to the metre, 0 where
    nothing is)."""
    c = sum(cam_xy, Vector((0, 0))) / len(cam_xy)
    corners = [c + fwd * a + side * w for a in (-DRONE_SKY_BACK, DRONE_SKY_AHEAD) for w in (-DRONE_SKY_HALF_W, DRONE_SKY_HALF_W)]
    cell = DRONE_SKY_CELL
    x0 = math.floor(min(q.x for q in corners) / cell) * cell
    y0 = math.floor(min(q.y for q in corners) / cell) * cell
    nx = int(math.ceil((max(q.x for q in corners) - x0) / cell))
    ny = int(math.ceil((max(q.y for q in corners) - y0) / cell))
    step = DRONE_SKY_STEP
    xs = x0 + step / 2 + np.arange(int(round(nx * cell / step))) * step
    ys = y0 + step / 2 + np.arange(int(round(ny * cell / step))) * step
    z = np.full((len(ys), len(xs)), np.nan)
    nz = np.zeros_like(z)
    tri = np.full(z.shape, -1, np.int64)
    down = Vector((0, 0, -1))
    pts = []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            loc, n, t, _d = occ.bvh.ray_cast(Vector((float(x), float(y), GROUND_TOP)), down, 2 * GROUND_TOP)
            if loc is None:
                continue
            z[j, i], nz[j, i], tri[j, i] = loc.z, abs(n.z), t
            pts.append((float(x), float(y), loc.z))
    boxes = [((float(t.lo[0]), float(t.lo[1])), (float(t.hi[0]), float(t.hi[1])), float(t.hi[2])) for t in trees]
    h = hg.pool_max(pts, (x0, y0), cell, nx, ny, 0.0, boxes)
    # Blender rows run north (+y); glTF z = -y, so the glTF grid's first row is the northmost
    rows = [[int(math.ceil(v)) for v in h[j * nx:(j + 1) * nx]] for j in range(ny)][::-1]
    grid = {"origin": [round(x0, 4), round(-(y0 + ny * cell), 4)], "cell": cell, "nx": nx, "nz": ny,
            "h": [v for row in rows for v in row]}
    return (xs, ys, z, nz, tri), grid


def drone_spots(occ, talk, idle, samples, view16, walk_lines, trees):
    """DRONE_STOPS that fit: each moved at most DRONE_SNAP to the nearest place that lies level over DRONE_PAD_R, has
    DRONE_COLUMN_H free above it, keeps DRONE_PEOPLE_CLEAR from people and has its hovering drone seen from
    DRONE_MIN_FRAMES sample frames (all such frames listed). Raises if fewer than DRONE_STOPS_MIN do.
    Returns (spots in glTF space {pos, kind, frames}, counts)."""
    up, down = Vector((0, 0, 1)), Vector((0, 0, -1))
    walk = [Vector(q) for line in walk_lines for q in line]
    people = [(Vector((s["pos"][0], -s["pos"][2], s["pos"][1])), s["radius"]) for s in talk]
    people += [(Vector((s["pos"][0], -s["pos"][2], s["pos"][1])), 0.4) for s in idle]
    segments = [(a, b) for line in walk_lines for a, b in zip([Vector(q) for q in line], [Vector(q) for q in line[1:]])]
    tree_boxes = [(t.lo, t.hi) for t in trees]

    def top(x, y):
        loc, n, t, _d = occ.bvh.ray_cast(Vector((x, y, GROUND_TOP)), down, 2 * GROUND_TOP)
        return (loc.z, t) if loc is not None and abs(n.z) >= IDLE_FLAT_NZ else (None, None)

    def fits(x, y):
        if DRONE_LANES[0] < abs(x) < DRONE_LANES[1] and y > DRONE_LANES[2]:
            return "lanes", None
        z, t = top(x, y)
        if z is None or occ.mat[t] == WATER_MATERIAL:
            return "level", None
        r = DRONE_PAD_R
        for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (r * 0.7, r * 0.7), (-r * 0.7, r * 0.7), (r * 0.7, -r * 0.7), (-r * 0.7, -r * 0.7)):
            q = top(x + dx, y + dy)[0]
            if q is None or abs(q - z) > DRONE_PAD_TOL:
                return "level", None
        p = Vector((x, y, z))
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            if occ.bvh.ray_cast(p + Vector((dx * DRONE_COLUMN_R, dy * DRONE_COLUMN_R, 0.3)), up, DRONE_COLUMN_H)[0] is not None:
                return "column", None
        if any(lo[0] - 1 <= x <= hi[0] + 1 and lo[1] - 1 <= y <= hi[1] + 1 and hi[2] > z for lo, hi in tree_boxes):
            return "tree", None
        near = lambda q, r: abs(q.z - z) < 3 and math.hypot(q.x - x, q.y - y) < r + DRONE_PEOPLE_CLEAR
        if any(near(q, r) for q, r in people):
            return "people", None
        for a, b in segments:
            u = max(0.0, min(1.0, (p - a).dot(b - a) / max((b - a).length_squared, 1e-9)))
            if near(a + (b - a) * u, 0.6):
                return "people", None
        h = p + Vector((0, 0, DRONE_VIEW_H))
        lo, hi = (h.x - 0.8, h.y - 0.8, h.z - 0.3), (h.x + 0.8, h.y + 0.8, h.z + 0.3)
        frames = [f for (f, pos, _f, _u), planes in zip(samples, view16)
                  if hg.aabb_in_frustum(lo, hi, planes) and seen_from(occ, [Vector(pos)], h)]
        return ("ok", (p, frames)) if len(frames) >= DRONE_MIN_FRAMES else ("unseen", None)

    k = int(DRONE_SNAP / 0.5)
    ring = sorted(((i * 0.5, j * 0.5) for i in range(-k, k + 1) for j in range(-k, k + 1)), key=lambda d: d[0] ** 2 + d[1] ** 2)
    spots, counts = [], {"placed": len(DRONE_STOPS), "lost": {}}
    for name, x, y, kind in DRONE_STOPS:
        why = {}
        for dx, dy in ring:
            if math.hypot(dx, dy) > DRONE_SNAP:
                continue
            verdict, got = fits(x + dx, y + dy)
            if got:
                spots.append({"pos": gl(got[0]), "kind": kind, "frames": got[1]})
                break
            why[verdict] = why.get(verdict, 0) + 1
        else:
            counts["lost"][name] = why
    counts["kept"] = len(spots)
    if len(spots) < DRONE_STOPS_MIN:
        raise RuntimeError(f"export_hero: only {len(spots)} of the {len(DRONE_STOPS)} delivery stops fit (DRONE_STOPS_MIN is {DRONE_STOPS_MIN}): {counts['lost']}")
    return spots, counts


def doors(occ):
    """Where people leave the avenue's pavements: the shop doors DOORS_PLACED; ways in DOOR_W wide where level rays at every DOOR_HS go DOOR_DEEP further than the front around them, onto a floor
    DOOR_SILL over the pavement; and side streets, open for DOOR_REACH over SIDE_STREET_W.
    glTF {pos, width, deep}: the middle of the sill, in the front's plane, and how far past it people are still seen."""
    out, down = [], Vector((0, 0, -1))
    ys = np.arange(DOOR_Y0, DOOR_Y1, DOOR_STEP)

    def floor(x, y, z):
        q = occ.bvh.ray_cast(Vector((x, y, z)), down, 8.0)[0]
        return q.z if q is not None else None

    def runs(flags):
        i = 0
        while i < len(flags):
            j = i
            while j + 1 < len(flags) and flags[j + 1] == flags[i]:
                j += 1
            if flags[i]:
                yield i, j, (j - i + 1) * DOOR_STEP
            i = j + 1

    for sg in (-1, 1):
        depth, street = np.zeros(len(ys)), np.full(len(ys), np.nan)
        for i, y in enumerate(ys):
            y = float(y)
            z = floor(sg * 20.4, y, 13.5)
            if z is None:
                continue
            street[i] = z
            hits = []
            for h in DOOR_HS:
                q = occ.bvh.ray_cast(Vector((sg * DOOR_FROM_X, y, z + h)), Vector((sg, 0, 0)), DOOR_REACH)[0]
                hits.append(abs(q.x) - DOOR_FROM_X if q is not None else DOOR_REACH)
            depth[i] = min(hits)
        for y in (y for side, y in DOORS_PLACED if side == sg):
            z = floor(sg * 20.4, y, 13.5)
            q = occ.bvh.ray_cast(Vector((sg * DOOR_FROM_X, y, z + 1.6)), Vector((sg, 0, 0)), DOOR_REACH)[0]
            sill = floor(q.x - sg * 0.3, y, z + 1.6) if q is not None else None
            if sill is None:
                raise RuntimeError(f"export_hero: no shop front at DOORS_PLACED {(sg, y)}")
            out.append({"pos": gl((q.x, y, sill)), "width": 1.0, "deep": 0.3})
        half = int(4.0 / DOOR_STEP)
        front = np.array([np.percentile(depth[max(0, i - half):i + half + 1], 30) for i in range(len(ys))])
        for i, j, width in runs((depth > front + DOOR_DEEP) & (depth < DOOR_REACH)):
            m = (i + j) // 2
            x = DOOR_FROM_X + float(front[m])
            sill = floor(sg * (x + 0.35), float(ys[m]), street[m] + 1.1)
            if front[m] >= DOOR_FRONT and DOOR_W[0] <= width <= DOOR_W[1] and sill is not None and DOOR_SILL[0] <= sill - street[m] <= DOOR_SILL[1]:
                out.append({"pos": gl((sg * x, float(ys[m]), sill)), "width": round(float(width), 2), "deep": 0.7})
        for i, j, width in runs(depth >= DOOR_REACH):
            m = (i + j) // 2
            along = [floor(sg * (25.0 + e), float(ys[m]), street[m] + 1.6) for e in np.linspace(0, SIDE_STREET_DEEP, 5)]
            if SIDE_STREET_W[0] <= width <= SIDE_STREET_W[1] and all(q is not None and abs(q - street[m]) < 0.8 for q in along):   # not a canal
                out.append({"pos": gl((sg * 25.0, float(ys[m]), along[0])), "width": round(float(width), 2), "deep": SIDE_STREET_DEEP})
    return out


def sun_dir():
    a, e = math.radians(SUN_ROUND), math.radians(SUN_UP)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def blimp_radius(occ, centre, mats, vfov, cam_data):
    """Radius in BLIMP_RADII whose orbit at BLIMP_ALTITUDE is most often in the frame-1 view, unoccluded."""
    m1 = mats[hg.FRAME_START]
    pos = m1.translation
    m3 = m1.to_3x3().normalized()
    planes = hg.frustum_planes(tuple(pos), tuple(-m3.col[2]), tuple(m3.col[1]), vfov, RENDER_W / RENDER_H,
                               cam_data.clip_start, cam_data.clip_end)
    best = (-1, None)
    for r in BLIMP_RADII:
        seen = 0
        for k in range(BLIMP_ORBIT_POINTS):
            a = 2 * math.pi * k / BLIMP_ORBIT_POINTS
            p = Vector((centre[0] + r * math.cos(a), centre[1] + r * math.sin(a), BLIMP_ALTITUDE))
            if not hg.aabb_in_frustum(tuple(p), tuple(p), planes):
                continue
            d = p - pos
            if occ.ray(pos, d.normalized(), d.length) is None:
                seen += 1
        if seen > best[0]:
            best = (seen, r)
    return best[1], best[0] / BLIMP_ORBIT_POINTS


def plan_blimps():
    path = os.path.join(OUT_DIR, BLIMPS_JSON)
    if not os.path.exists(path):
        raise RuntimeError(f"{path} missing: run the node -e line from the README (Hero export) first")
    with open(path) as fh:
        bl = json.load(fh)
    return float(np.median([b["len"] for b in bl])), float(np.median([b["r"] for b in bl]))


LAMP_MATERIALS = {"Iron": "HERO_LampPole", "Glow": NIGHT_LAMP, "Bulb": NIGHT_FESTOON}


def kit_mesh(b, name, mats):
    """One mesh from a building_kit Building, its colours named in LAMP_MATERIALS."""
    v, f, m = [], [], []
    for p in b.parts.values():
        k = len(v)
        v += p["v"]; f += [tuple(i + k for i in q) for q in p["f"]]; m += p["m"]
    used = [k for k in LAMP_MATERIALS if k in m]
    me = tag(bpy.data.meshes.new(name))
    me.from_pydata(v, [], f)
    for k in used:
        me.materials.append(mats.get(LAMP_MATERIALS[k], None))
    me.polygons.foreach_set("material_index", [used.index(k) for k in m])
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(me); bm.free()
    smooth_by_angle(me)
    ao_white(me)
    return me


def lantern_head(b, x, z, r=0.2, h=0.5):
    """A six-sided glass lantern hanging with its foot at z, under a wide cap."""
    b.lathe("Glow", (x, 0, z), [(0, 0), (r * 0.62, 0), (r, h), (0, h)], 6)
    b.lathe("Iron", (x, 0, z + h), [(r * 1.5, -0.03), (r * 1.55, 0.02), (r * 0.5, 0.2), (0, 0.24)], 6)


def lamp_mesh(mats, avenue_lamp):
    """A lamp post with its origin at its foot. The avenue's: two lanterns on arms, the higher one out over the road
    (+x). The plaza's: one lantern on a shorter post."""
    b = bk.Building("lamp", 1, 1, 1, 0)
    H = LAMP_AVENUE_H if avenue_lamp else LAMP_POLE_H
    b.lathe("Iron", (0, 0, 0), [(0.26, 0), (0.26, 0.18), (0.15, 0.4), (0.13, 1.0), (LAMP_POLE_R, 1.15), (LAMP_POLE_R * 0.75, H)], 8)
    if avenue_lamp:
        b.tube("Iron", [(0, 0, H - 0.55), (0.45, 0, H - 0.05), (1.15, 0, H + 0.12), (1.5, 0, H - 0.05)], 0.045, 5)
        b.tube("Iron", [(0, 0, H - 1.55), (-0.35, 0, H - 1.15), (-0.85, 0, H - 1.05), (-1.05, 0, H - 1.2)], 0.04, 5)
        lantern_head(b, 1.5, H - 0.75, 0.26, 0.62)
        lantern_head(b, -1.05, H - 1.85, 0.2, 0.5)
        for k in range(5):                                  # an open flower of small petals for a cap
            a = k * 2 * math.pi / 5
            c, s_ = math.cos(a), math.sin(a)
            tip = [(0.34 * c - 0.1 * s_, 0.34 * s_ + 0.1 * c, H + 0.3), (0.34 * c + 0.1 * s_, 0.34 * s_ - 0.1 * c, H + 0.3)]
            for up in (1, -1): b.poly("Iron", [(0.03 * c, 0.03 * s_, H), *tip], Vector((-c, -s_, 1.2)) * up)
    else:
        b.lathe("Glow", (0, 0, H), [(0, 0), (0.14, 0), (0.24, LAMP_HEAD_H), (0, LAMP_HEAD_H)], 6)
        b.lathe("Iron", (0, 0, H + LAMP_HEAD_H), [(0.36, -0.03), (0.37, 0.02), (0.1, 0.24), (0, 0.4)], 6)
    return kit_mesh(b, "HERO_Lamp_avenue" if avenue_lamp else "HERO_Lamp", mats)


def banner_mesh(mats, places):
    """The avenue lamps' banners with their rods. places: [(matrix of the lamp, index into LAMP_BANNERS)]."""
    v, f, c = [], [], []
    def poly(mw, pts, col, d):
        for s in (-1, 1):                                                  # both sides, wound to face out
            k = len(v)
            v.extend(mw @ Vector((x, s * d, z)) for x, z in pts)
            area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, [*pts[1:], pts[0]]))
            order = range(len(pts)) if (area > 0) == (s < 0) else reversed(range(len(pts)))
            f.append(tuple(k + i for i in order)); c.append(col)
    for mw, i in places:
        cloth, kind, col = LAMP_BANNERS[i]
        poly(mw, [(0.14, 4.45), (0.14, 2.8), (0.51, 2.5), (0.88, 2.8), (0.88, 4.45)], cloth, 0.01)
        for z in (4.45, 2.77): poly(mw, [(0.0, z), (0.95, z), (0.95, z + 0.05), (0.0, z + 0.05)], LAMP_POLE_COLOR, 0.025)
        cx, cz = 0.51, 3.65
        if kind == "sun":
            poly(mw, [(cx + 0.15 * math.cos(a * math.pi / 5), cz + 0.15 * math.sin(a * math.pi / 5)) for a in range(10)], col, 0.02)
            for a in range(10):
                t = a * math.pi / 5
                poly(mw, [(cx + r * math.cos(t + o), cz + r * math.sin(t + o)) for r, o in ((0.19, -0.16), (0.3, 0.0), (0.19, 0.16))], col, 0.02)
        elif kind == "leaf":
            for s in (-1, 1):
                for k in range(3):
                    z = cz - 0.4 + 0.27 * k
                    poly(mw, [(cx, z), (cx + s * 0.2, z + 0.1), (cx + s * 0.24, z + 0.3), (cx + s * 0.05, z + 0.2)], col, 0.02)
            poly(mw, [(cx - 0.02, cz - 0.6), (cx + 0.02, cz - 0.6), (cx + 0.02, cz + 0.5), (cx - 0.02, cz + 0.5)], col, 0.02)
        else:
            for k in range(3):
                z = cz - 0.36 + 0.34 * k
                wave = [(0.2 + 0.62 * j / 6, z + 0.07 * math.sin(j * math.pi / 3)) for j in range(7)]
                for p, q in zip(wave, wave[1:]):
                    poly(mw, [(p[0], p[1] - 0.05), (q[0], q[1] - 0.05), (q[0], q[1] + 0.05), (p[0], p[1] + 0.05)], col, 0.02)
    me = tag(bpy.data.meshes.new("HERO_banners"))
    me.from_pydata(v, [], f)
    me.materials.append(mats.get("HERO_LampBanner", None))
    attr = ao_white(me)
    for p, col in zip(me.polygons, c):
        for li in p.loop_indices:
            attr.data[li].color = (*col, 1.0)
    return me


def festoon_mesh(mats, spans):
    """Strings of light bulbs sagging between pairs of points."""
    b = bk.Building("festoon", 1, 1, 1, 0)
    for p, q in spans:
        n = max(4, int((q - p).length / FESTOON_STEP))
        at = [p.lerp(q, i / n) - Vector((0, 0, FESTOON_SAG * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]
        b.tube("Iron", at[::2] if n % 2 == 0 else [*at[::2], at[-1]], 0.018, 3, caps=False)
        for c in at[1:-1]:
            r = FESTOON_BULB
            b.lathe("Bulb", (c.x, c.y, c.z - 0.08), [(0, -r), (r, 0), (0, r)], 5)
    return kit_mesh(b, "HERO_festoon", mats)


def patch_glb(path):
    """Rewrite the glb's JSON chunk: strip NAME_SUFFIX from names and the TAG from extras."""
    with open(path, "rb") as fh:
        data = fh.read()
    jlen = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + jlen])
    for key in ("nodes", "meshes", "materials", "cameras", "animations", "scenes"):
        for item in doc.get(key, []):
            if item.get("name", "").endswith(NAME_SUFFIX):
                item["name"] = item["name"][:-len(NAME_SUFFIX)]
            ex = item.get("extras")
            if isinstance(ex, dict):
                ex.pop(TAG, None)
                if not ex:
                    del item["extras"]
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    rest = data[20 + jlen:]
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + len(rest)) + struct.pack("<II", len(js), 0x4E4F534A) + js + rest
    with open(path, "wb") as fh:
        fh.write(out)


# ---------------------------------------------------------------- main
def run():
    if not bpy.app.background and not _g.get("ALLOW_LIVE"):
        raise RuntimeError("export_hero: run it headless (blender -b, see README 'Hero export'); a live run "
                           "needs \"ALLOW_LIVE\": True, only after the user has saved and opted in")
    if not hg.blend_matches(bpy.data.filepath, BLEND):
        raise RuntimeError(f"export_hero: opened {os.path.basename(bpy.data.filepath) or '(unsaved)'}, expected "
                           f"{os.path.basename(BLEND)}; pass \"BLEND\" (exec global) or HERO_BLEND to export another")
    t0 = time.time()
    timing = {}
    scene = bpy.context.scene
    view_layer = bpy.context.view_layer
    frame0 = scene.frame_current
    windows = [(w, w.scene) for w in bpy.context.window_manager.windows]   # the bake can switch them
    os.makedirs(OUT_DIR, exist_ok=True)
    cleanup()
    cam = bpy.data.objects[CAMERA]
    try:
        mats, samples = cameras(scene, cam)
        scene.frame_set(hg.FRAME_START)
        dg = bpy.context.evaluated_depsgraph_get()
        vfov = base_vfov(cam.data)
        half16 = math.tan(vfov / 2) * RENDER_W / RENDER_H
        sht250, sht1 = safe_half_tans(scene, dg, mats, half16)
        sht = max(sht250, sht1)
        frusta = make_frusta(samples, cam.data, vfov, sht)
        eyes = [Vector(samples[i][1]) for i in np.linspace(0, len(samples) - 1, OCCLUSION_SAMPLES).round().astype(int)]
        cams = np.array([s[1] for s in samples])
        # what either page's camera sees stays in the model; people, robots and drones are placed for /city's alone
        home = home_samples()
        seen_frusta = make_frusta(samples + home, cam.data, vfov, sht, (WIDEST,))
        seen_eyes = eyes + [Vector(home[i][1]) for i in (0, 8, 11)]
        seen_cams = np.array([s[1] for s in samples + home])
        timing["setup"] = time.time() - t0

        insts, far_blocks = far_shells(collect(dg, view_layer))
        check_linked(insts)
        for part in unexported_parts(dg):
            print(f"export_hero: WARNING not a mesh, left out (convert it to one): {part}")
        timing["collect"] = time.time() - t0
        report = {}

        def rep(it, key, n=1):
            r = report.setdefault(it.coll, {"instances": 0, "in_frustum": 0, "kept": 0, "chunks": 0, "chunks_kept": 0})
            r[key] += n

        in_frustum = []
        for it in insts:
            rep(it, "instances")
            if it.special or in_view(it.lo, it.hi, seen_frusta):
                rep(it, "in_frustum")
                in_frustum.append(it)
        timing["frustum"] = time.time() - t0

        chunks = []
        for it in in_frustum:
            if not it.tree:
                chunk(it, chunks)
        # single-chunk instances passed the frustum test above; split ones are tested per chunk
        chunks = [c for c in chunks if c.inst.special or c.inst.geo.ls.size == len(c.polys)
                  or in_view(c.lo, c.hi, seen_frusta)]
        for i, c in enumerate(chunks):
            c.id = i
        occ = Occluders(chunks)
        timing["bvh"] = time.time() - t0

        kept_chunks = [c for c in chunks if c.inst.special or visible_from(occ, seen_eyes, c.lo, c.hi, c.id, c.inst.building)]
        kept_trees = [it for it in in_frustum if it.tree and visible_from(occ, seen_eyes, it.lo, it.hi, -1)]
        for c in chunks:
            rep(c.inst, "chunks")
        for c in kept_chunks:
            rep(c.inst, "chunks_kept")
        for it in {c.inst.idx: c.inst for c in kept_chunks}.values():
            rep(it, "kept")
        for it in kept_trees:
            rep(it, "kept")
        for r in report.values():
            r["dropped_frustum"] = r["instances"] - r["in_frustum"]
            r["dropped_occlusion"] = r["in_frustum"] - r["kept"]
        timing["occlusion"] = time.time() - t0
        if _g.get("STOP_AFTER") == "cull":
            print(json.dumps({"kept_chunks": len(kept_chunks), "kept_trees": len(kept_trees), "timing": timing,
                              "per_collection": report}, indent=1))
            return

        # ---- scratch scene
        hs = tag(bpy.data.scenes.new("HERO_EXPORT_SCENE"))
        hs.render.fps, hs.frame_start, hs.frame_end = FPS, hg.FRAME_START, hg.FRAME_END
        hs.render.resolution_x, hs.render.resolution_y = RENDER_W, RENDER_H
        coll = tag(bpy.data.collections.new("HERO_EXPORT"))
        hs.collection.children.link(coll)
        M = Materials()
        objs = []

        def link(name, me, matrix=None):
            ob = tag(bpy.data.objects.new(name, me))
            if matrix is not None:
                ob.matrix_world = matrix
            coll.objects.link(ob)
            objs.append(ob)
            return ob

        # ---- far blocks: photograph the detailed models for their shells
        far_layout = None
        if far_blocks:
            def glow_of(name):
                return NIGHT_EMISSIVE["window"] if name in NIGHT_WINDOWS else \
                    NIGHT_EMISSIVE["band"] if name in NIGHT_BANDS else \
                    NIGHT_EMISSIVE["far_dim"] if name == "MAT_BK_GlassDim" else \
                    NIGHT_EMISSIVE[NIGHT_BUILDINGS[name]] if name in NIGHT_BUILDINGS else None
            blocks = []
            for parts in far_blocks:
                lo, hi = np.min([it.lo for it in parts], 0), np.max([it.hi for it in parts], 0)
                blocks.append(((lo, hi), [(it.obj.data, it.geo.mat_ids, Matrix(it.M.tolist())) for it in parts]))
            far_layout, day_img, night_img = far_atlas.render_blocks(tag, OUT_DIR, blocks, glow_of)
            M.pictured(NIGHT_FARBLOCKS, day_img, night_img)
            timing["far_blocks"] = time.time() - t0

        # ---- bands and buckets
        def band_of(lo, hi):
            d = np.min(np.linalg.norm(np.maximum(np.maximum(lo - cams, cams - hi), 0), axis=1))
            return "near" if d < NEAR_DIST else "mid" if d < FAR_DIST else "far"

        tile_size = {"near": NEAR_TILE, "mid": MID_TILE, "far": FAR_TILE, "tram": 1e6, "lantern": 1e6, "sky": FAR_TILE}
        # The skyline: every far tower gets walls, top, trim and roof of its own colours, unlike the towers beside it
        eye = cams.mean(0)
        far_towers = {}
        for c in kept_chunks:
            it = c.inst
            if it.src.startswith(TINTED[0]) and not it.building and band_of(it.lo, it.hi) == "far":
                x, y = (it.lo[:2] + it.hi[:2]) / 2 - eye[:2]
                far_towers[it.src] = (math.atan2(x, y), math.hypot(x, y))
        tones = hg.tower_colors(far_towers)
        print("export_hero:", len(tones), "far towers coloured", flush=True)
        # Tiles are centred on the well, so no tile seam runs through the plaza in the hero shot.
        wo = bpy.data.objects[WELL_OBJECT]
        well_c = sum((wo.matrix_world @ Vector(b) for b in wo.bound_box), Vector()) / 8
        if wo.hide_viewport:                      # v11: hidden, so its place is not kept up to date
            well_c = Vector((*well.CENTRE, well.DECK + well.COLLAR_H / 2))
        buckets, specials = {}, {}
        band_count = {"near": 0, "mid": 0, "far": 0, "tram": 0, "lantern": 0, "sky": 0}
        backfaces = 0
        for c in kept_chunks:
            it, g = c.inst, c.inst.geo
            if it.special:
                b = specials.setdefault(TEXT_OBJECT if it.special == TEXT_OBJECT else it.species if it.species in WELL_PARTS else it.src, Builder())
                for m in np.unique(g.mi[c.polys]):
                    sel = c.polys[g.mi[c.polys] == m]
                    src = g.mat_name(m)
                    out = M.out_name(src, it.special)
                    b.add(c.co, c.lv, g.ls, g.lt, sel, np.full(len(sel), b.mat_index(M.get(out, src))))
                continue
            band = "tram" if it.src == TRAM else "lantern" if it.src == LANTERN_TOWER else band_of(c.lo, c.hi)
            if band == "far" and it.src in tones and it.src.startswith(SKYLINE):
                band = "sky"                      # few faces, all in plain view: Decimate would bend their walls
            band_count[band] += 1
            polys = c.polys
            if band in ("mid", "sky") or (it.building and band != "tram"):            # near linked buildings too: they are modelled all round
                cent, pn = c.cent[polys], c.pn[polys]
                front = np.zeros(len(polys), bool)
                for p in seen_cams:
                    front |= np.einsum("ij,ij->i", p - cent, pn) >= 0
                backfaces += int((~front).sum())
                polys = polys[front]
            if it.src == LIFT_BOX[0]:
                q = np.abs(c.cent[polys, 0]), c.cent[polys, 1]
                shaft = np.array([g.mat_name(m) == LIFT_BOX[1] for m in range(int(g.mi.max()) + 1)])[g.mi[polys]]
                for v, lo, hi in zip(q, LIFT_BOX[2], LIFT_BOX[3]):
                    shaft &= (v > lo) & (v < hi)
                old = np.ones(len(polys), bool)
                for v, lo, hi in zip(q, SKYWALK_BOX[1], SKYWALK_BOX[2]):
                    old &= (v > lo) & (v < hi)
                polys = polys[~(shaft | old)]
            if not len(polys):
                continue
            ts = tile_size[band]
            tiles = np.floor((c.cent[polys, :2] - np.array(well_c.to_2d())) / ts + 0.5).astype(np.int64)
            mis = g.mi[polys]
            for (tx, ty, m) in {(int(a), int(b_), int(mm)) for a, b_, mm in zip(tiles[:, 0], tiles[:, 1], mis)}:
                sel = polys[(tiles[:, 0] == tx) & (tiles[:, 1] == ty) & (mis == m)]
                src = g.mat_name(m)
                out = M.out_name(src, None)
                mat = M.get(out, src)
                tone = tones.get(it.src) if band in ("far", "sky") and src in TONED else None
                if it.src.startswith(TINTED[0]) and src in TINTED[1] and tone is None:
                    mat = M.tinted(out, src, zlib.crc32(it.src.encode()) % len(TINTS))
                wall = np.zeros(len(sel), bool)
                if src and src.startswith(FACADE_WALLS):
                    wall = np.abs(c.pn[sel][:, 2]) < FACADE_UP
                elif (band in ("mid", "far", "sky") and not it.building and it.src.startswith(FACADE_OBJECTS) and src
                        and src.startswith(FACADE_MATERIALS) and not src.startswith(FACADE_NOT)):
                    wall = np.abs(c.pn[sel][:, 2]) < FACADE_UP
                    if it.src.startswith("AVN_"):         # their street fronts have modelled windows: only the blank ends
                        wall &= np.abs(c.pn[sel][:, 1]) > 0.7
                for part, key in ((sel[wall], FACADE), (sel[~wall], M.palette_name(out, src, band) or out)):
                    if len(part):
                        b = buckets.setdefault((band, tx, ty, key), Builder())
                        num = np.full(len(part), b.mat_index(mat))
                        if tone is not None:
                            walls, top, trim, roof = (b.mat_index(M.toned(h)) for h in hg.TOWER_COLORS[tone])
                            high = it.lo[2] + (it.hi[2] - it.lo[2]) * TONE_TOP[zlib.crc32(it.src.encode()) % len(TONE_TOP)]
                            num[:] = trim if src in ("MAT_AP_StoneLip", "MAT_BK_Shade") else roof if src in ("MAT_AP_StoneWell", "MAT_BK_Slate") else walls
                            if src == "MAT_AP_Stone":
                                num[c.cent[part, 2] > high] = top
                                num[c.pn[part][:, 2] > FACADE_UP] = trim
                        b.add(c.co, c.lv, g.ls, g.lt, part, num, bool(it.building))
        timing["buckets"] = time.time() - t0

        def add_uv(me):
            """Put each corner of a far shell's walls on its place in the picture."""
            n = len(me.loops)
            vi, co, pn = np.empty(n, np.int64), np.empty(len(me.vertices) * 3), np.empty(len(me.polygons) * 3)
            lt = np.empty(len(me.polygons), np.int64)
            me.loops.foreach_get("vertex_index", vi); me.vertices.foreach_get("co", co)
            me.polygons.foreach_get("normal", pn); me.polygons.foreach_get("loop_total", lt)
            uv = far_layout.uv(co.reshape(-1, 3)[vi], np.repeat(pn.reshape(-1, 3), lt, axis=0))
            me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv.astype(np.float32).ravel())

        bake, white, far = [], [], []
        for (band, tx, ty, out) in sorted(buckets):
            me = buckets[(band, tx, ty, out)].mesh(f"HERO_{band}_{tx}_{ty}_{out}")
            if out.startswith((PALETTE_PREFIX, FACADE, LANTERN_PAL)):
                palettise(me, M.palette(out))
            ob = link(me.name, me)
            src = out.split("_", 1)[1] if out.startswith(("HERO_", "NIGHT_")) else out
            if out == NIGHT_FARBLOCKS:
                add_uv(me)
                white.append(ob)
            elif band == "far":
                far.append(ob)
            elif band == "sky" or src in NO_AO_MATERIALS:
                white.append(ob)
            else:
                subdivide_long(me, SUBDIV_NEAR if band in ("near", "tram") else SUBDIV_MID)
                bake.append(ob)
        for name in sorted(specials):
            me = specials[name].mesh(name + NAME_SUFFIX)
            ob = link(name + NAME_SUFFIX, me)
            if name == TEXT_OBJECT:
                mod = ob.modifiers.new("decimate", "DECIMATE")
                mod.decimate_type, mod.ratio = "COLLAPSE", TEXT_DECIMATE
                with bpy.context.temp_override(scene=hs, view_layer=hs.view_layers[0]):
                    tdg = bpy.context.evaluated_depsgraph_get()
                thin = tag(bpy.data.meshes.new_from_object(ob.evaluated_get(tdg)))
                ob.modifiers.clear()
                ob.data = thin
                bpy.data.meshes.remove(me)
                thin.name = name + NAME_SUFFIX
                smooth_by_angle(thin)
            (bake if name == TEXT_OBJECT or name in WELL_RING_LIGHTS or WELL_PARTS.get(name) == "tiles" else white).append(ob)
            ob.hide_render = WELL_PARTS.get(name) in ("water", "falls")          # clear water shades nothing in the bake

        # ---- trees: one mesh per species part, linked duplicates; far ones are cards
        def tree_mesh(g, flower, name):
            b = Builder()
            for m in np.unique(g.mi):
                sel = np.nonzero(g.mi == m)[0]
                src = g.mat_name(m)
                mat = M.flower(flower) if src == "MAT_AP_Flower" else M.get(M.out_name(src, None), src)
                b.add(g.co, g.lv, g.ls, g.lt, sel, np.full(len(sel), b.mat_index(mat)))
            me = b.mesh(name)
            tree_shade(me)
            return me

        groups = {}                                  # the parts of one plant share their place
        for it in kept_trees:
            groups.setdefault(tuple(np.round(it.M, 3).ravel()), []).append(it)
        species, stands, kinds, cards = {}, {}, {}, []
        for k, parts in enumerate(groups.values()):
            mid = (np.min([it.lo for it in parts], 0) + np.max([it.hi for it in parts], 0)) / 2
            if np.min(np.linalg.norm(cams - mid, axis=1)) > TREE_CARD_DIST:
                kind = hg.plant_kind(parts[0].species)
                cards.append((kind, k % CARD_VARIANTS, k, parts))
                stands.setdefault(kind, [o for o in bpy.data.objects if o.type == "MESH" and hg.plant_kind(o.name) == kind
                                         and o.name.startswith("KIT_Plant_")] or [parts[0].obj])
                continue
            for it in parts:
                f = k % len(FLOWERS) if "flower" in it.species else 0
                if (it.species, f) not in species:
                    species[(it.species, f)] = tree_mesh(it.geo, f, f"HERO_tree_{it.species}" + (f"_{f}" if f else ""))
                link(f"HERO_tree_{it.species}_{it.idx}", species[(it.species, f)], Matrix(it.M.tolist()))
        if cards:
            for key, parts in stands.items():
                for v in range(CARD_VARIANTS):
                    turned = []
                    for o in parts:
                        me = tree_mesh(Geo(o), v, "HERO_EXPORT_card")
                        me.transform(Matrix.Rotation(v * 1.9, 4, "Z"))
                        turned.append((me, [principled(m).inputs["Base Color"].default_value[:3] for m in me.materials]))
                    kinds[(key, v)] = turned
            strip, at = far_atlas.render_trees(tag, OUT_DIR, kinds)
            M.pictured(TREE_CARDS, strip)
            co, uv, tone = [], [], []
            eye = np.mean(cams, 0)
            for key, v, k, parts in cards:
                u0, u1, v1, x0, w, h = at[(key, v)]
                W = parts[0].M
                foot, s, up = W[:3, 3], np.linalg.norm(W[:3, 0]), np.linalg.norm(W[:3, 2])
                d = (foot - eye)[:2] / np.linalg.norm((foot - eye)[:2])
                right = np.array([d[1], -d[0], 0.0])
                if k // 2 % 2:                       # mirrored
                    u0, u1, x0 = u1, u0, -(x0 + w)
                for x, z, u, t in ((x0, 0, u0, 0), (x0 + w, 0, u1, 0), (x0 + w, h, u1, v1), (x0, h, u0, v1)):
                    co.append(foot + right * x * s + np.array([0, 0, z * up]))
                    uv.append((u, t))
                g = 0.84 + 0.16 * ((k * 0.618034) % 1)
                tone += [(g, 0.5 + 0.5 * g, g, 1.0)] * 4
            me = tag(bpy.data.meshes.new(TREE_CARDS))
            me.from_pydata([tuple(p) for p in co], [], [tuple(range(i, i + 4)) for i in range(0, len(co), 4)])
            me.materials.append(M.cache[TREE_CARDS])
            me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(uv, np.float32).ravel())
            ao_white(me).data.foreach_set("color", np.array(tone, np.float32).ravel())
            me.normals_split_custom_set([CARD_NORMAL] * len(me.loops))
            link(TREE_CARDS, me)
        timing["realise"] = time.time() - t0

        # ---- far: decimate
        for ob in far:
            mod = ob.modifiers.new("decimate", "DECIMATE")
            mod.decimate_type, mod.ratio = "COLLAPSE", FAR_DECIMATE
        vl = hs.view_layers[0]
        # Never pass window= here: overriding the window together with another scene crashes
        # Blender 5.2 on depsgraph evaluation (seen live and headless).
        with bpy.context.temp_override(scene=hs, view_layer=vl):
            hdg = bpy.context.evaluated_depsgraph_get()
        for ob in far:
            old = ob.data
            new = tag(bpy.data.meshes.new_from_object(ob.evaluated_get(hdg)))
            ob.modifiers.clear()
            ob.data = new
            bpy.data.meshes.remove(old)
            new.name = ob.name
            if new.validate(verbose=False):
                print("export_hero: fixed invalid geometry after decimate in", new.name, flush=True)
            ao_white(new)
        for ob in white:
            ao_white(ob.data)
        timing["decimate"] = time.time() - t0

        # ---- well water: a disc over the water seen through the well below the Text at frame 250
        e250 = mats[hg.FRAME_END].translation
        water_hits = []
        for i in range(-WELL_PROBE_N, WELL_PROBE_N + 1):
            for j in range(-WELL_PROBE_N, WELL_PROBE_N + 1):
                d = (Vector((well_c.x + i * WELL_PROBE_STEP, well_c.y + j * WELL_PROBE_STEP, well_c.z)) - e250).normalized()
                h = cast(occ.ray, e250, d, WELL_PROBE_DIST, (TEXT_OBJECT,))
                h = h[0] if h else None
                if h is not None:
                    tri = occ.bvh.ray_cast(h - d * 0.01, d, 0.1)[2]
                    if tri is not None and occ.mat[tri] == WATER_MATERIAL:
                        water_hits.append(h)
        if water_hits:
            wz = float(np.median([h.z for h in water_hits]))
            wr = max((h.to_2d() - well_c.to_2d()).length for h in water_hits) + WELL_WATER_PAD
            if any(c.inst.src == well.NAME for c in kept_chunks):
                wr = well.DRUM[-1][0]                  # the sea fills the shaft's foot
            bm = bmesh.new()
            bmesh.ops.create_circle(bm, cap_ends=True, segments=WELL_WATER_SEGMENTS, radius=wr)
            me = tag(bpy.data.meshes.new(WELL_WATER_NAME))
            bm.to_mesh(me)
            bm.free()
            me.materials.append(M.get("HERO_" + WATER_MATERIAL, WATER_MATERIAL))
            ao_white(me)
            link(WELL_WATER_NAME, me, Matrix.Translation((well_c.x, well_c.y, wz + WELL_WATER_LIFT)))
            well_water = WELL_WATER_NAME
        else:
            well_water = "KIT_Walkway_ring1_water"

        # ---- lamp posts and walk paths
        m1 = mats[hg.FRAME_START]
        fwd = (-m1.to_3x3().normalized().col[2]).to_2d().normalized()
        side = Vector((fwd.y, -fwd.x))
        centre2 = well_c.to_2d()
        probe = centre2 + fwd * AVENUE_PROBE
        pave = {}
        for sgn in (1, -1):
            offs = []
            for k in range(int(FRONTAGE_SEARCH / PAVE_PROBE_STEP)):
                q = probe + side * (sgn * k * PAVE_PROBE_STEP)
                if (ground(occ, q.x, q.y)[1] or "").startswith(PAVEMENT_OBJECT):
                    offs.append(k * PAVE_PROBE_STEP)
                elif offs:
                    break
            if not offs:
                raise RuntimeError(f"no {PAVEMENT_OBJECT} found {AVENUE_PROBE} m up the avenue")
            pave[sgn] = (min(offs), max(offs))
        cam_xy = [Vector(s[1]).to_2d() for s in samples]
        cam_path = [mats[f].translation for f in range(hg.FRAME_START, hg.FRAME_END + 1)]
        pave_out = max(pave[1][1], pave[-1][1])

        # ---- robot routes: ring avenues and cross streets across the view (first: no lamp stands on them)
        pr = IdleProbes(occ, {c.id for c in kept_chunks})
        centre_xy, ring_list = plan_rings()
        rings = [(n, r, road, centre_xy) for n, r, road in ring_list]
        trees = np.array([((it.lo[0] + it.hi[0]) / 2, (it.lo[1] + it.hi[1]) / 2)
                          for it in in_frustum if it.tree]).reshape(-1, 2)
        a16, v16 = hg.cull_aspects(vfov, sht)[0]
        view16 = [hg.frustum_planes(pos, f_, up, v16, a16, cam.data.clip_start, cam.data.clip_end)
                  for (_, pos, f_, up) in samples]
        idle_debug = {} if _g.get("IDLE_DEBUG") else None
        routes, route_lines, route_counts = robot_routes(pr, samples, view16, cam_path, trees, well_c, fwd, side, rings,
                                                         idle_debug)
        timing["routes"] = time.time() - t0
        print("export_hero: robot routes", json.dumps(route_counts), flush=True)

        def clear(q):
            return (min((q - c).length for c in cam_xy) >= LAMP_CAMERA_CLEARANCE
                    and all(hg.polyline_dist((q.x, q.y), line) >= ROUTE_LAMP_CLEAR for line in route_lines))

        posts = []                                       # (foot, avenue lamp?, side)
        for sgn in (1, -1):
            for s in np.arange(AVENUE_START, AVENUE_START + AVENUE_LEN + 0.1, LAMP_AVENUE_SPACING):
                best = None
                for ds in np.arange(-LAMP_SHIFT, LAMP_SHIFT + 0.1, 1.0):
                    q = centre2 + fwd * float(s + ds) + side * (sgn * LAMP_ROAD_X)
                    gap = min(float(np.min(np.linalg.norm(trees - np.array(q), axis=1))) if len(trees) else 9.0, 5.0)
                    if any(abs(q.y - y) < w / 2 + 0.8 for y, w in avenue.CROSS):
                        gap -= 10
                    score = gap - 0.05 * abs(ds)
                    if clear(q) and (best is None or score > best[0]):
                        best = (score, q)
                if best:
                    posts.append((best[1], True, sgn))
        for k in range(int(round(360 / LAMP_RING_STEP_DEG))):
            a = math.radians(k * LAMP_RING_STEP_DEG)
            d = Vector((math.cos(a), math.sin(a))) * PLAZA_LAMP_R
            # None across the avenue mouth: between the two pavements, on the avenue side.
            if d.dot(fwd) > 0 and abs(d.dot(side)) < min(pave[1][0], pave[-1][0]):
                continue
            if clear(centre2 + d):
                posts.append((centre2 + d, False, 0))
        lmesh, n_lamps, spans, last, banners, n_side = {}, 0, [], {}, [], {1: 0, -1: 1}
        for q, on_avenue, sgn in posts:
            z = ground(occ, q.x, q.y)[0]
            if z is None:
                continue
            top = LAMP_AVENUE_H if on_avenue else LAMP_POLE_H + LAMP_HEAD_H
            if not in_view((q.x - 1.5, q.y - 0.3, z), (q.x + 1.5, q.y + 0.3, z + top), frusta):
                continue
            if on_avenue not in lmesh:
                lmesh[on_avenue] = lamp_mesh(M, on_avenue)
            road = -side * sgn if on_avenue else fwd
            turn = Matrix.Rotation(math.atan2(road.y, road.x), 4, "Z")
            link(f"HERO_lamp_{n_lamps:03d}", lmesh[on_avenue], Matrix.Translation((q.x, q.y, z)) @ turn)
            n_lamps += 1
            if on_avenue:
                n_side[sgn] += 1
                if n_side[sgn] % 2:
                    banners.append((Matrix.Translation((q.x, q.y, z)) @ turn, len(banners) % len(LAMP_BANNERS)))
                head = Vector((q.x, q.y, z + LAMP_AVENUE_H))
                if sgn in last and (head - last[sgn]).length < FESTOON_MAX:
                    spans.append((last[sgn], head))
                last[sgn] = head
        if spans:
            link("HERO_festoon", festoon_mesh(M, spans))
        if banners:
            link("HERO_banners", banner_mesh(M, banners))

        # Walkers keep clear of the camera along the whole move (every frame, in 3D, cam_path), so none fills
        # the frame: pavement paths are cut where they pass near the camera.

        def walk_clear(p):
            chest = p + Vector((0, 0, WALK_CHEST_H))
            return min((chest - c).length for c in cam_path) >= WALK_CAMERA_CLEARANCE

        def paths(points, closed):
            pts = []
            for q in points:
                z = ground(occ, q.x, q.y)[0]
                if z is not None:
                    pts.append(Vector((q.x, q.y, z)))
            return [[gl(p) for p in run] for run in hg.clear_runs(pts, closed, walk_clear)]

        walk_paths = []   # avenue pavements only: no walkers circle the plaza
        for sgn in (1, -1):
            a, b_ = pave[sgn]
            for off in WALK_LANES:
                if not a < off < b_:
                    raise RuntimeError(f"export_hero: WALK_LANES {off} is off the pavement {pave[sgn]}")
                walk_paths += paths([centre2 + fwd * float(s) + side * (sgn * off)
                                     for s in np.arange(AVENUE_START, AVENUE_START + AVENUE_LEN + 0.1, AVENUE_STEP)],
                                    False)
        jump = max((abs(q[1] - p[1]) for line in walk_paths for p, q in zip(line, line[1:])), default=0)
        if jump > WALK_MAX_STEP:
            raise RuntimeError(f"export_hero: a pavement path jumps {jump:.1f} m: something above it was taken for ground")
        timing["props_geo"] = time.time() - t0

        # ---- idle people: seats and walls in the kept scene, clear of the camera and the walkers
        walk_lines = [[(q[0], -q[2], q[1]) for q in line] for line in walk_paths]   # Blender x, y, z
        hm = idle_height_map(pr, np.array([tuple(c) for c in cam_path])[:, :2])
        idle, idle_counts = idle_spots(pr, hm, cam_path, samples, frusta, walk_lines, route_lines,
                                       well_c, fwd, side, pave_out, idle_debug)
        timing["idle"] = time.time() - t0
        print("export_hero: idle spots", json.dumps(idle_counts), flush=True)
        talk, talk_counts = talk_spots(pr, hm, cam_path, samples, frusta, walk_lines, route_lines, idle,
                                       well_c, fwd, side, pave_out)
        timing["talk"] = time.time() - t0
        print("export_hero: talk spots", json.dumps(talk_counts), flush=True)
        tree_insts = [it for it in in_frustum if it.tree]
        top, sky = drone_sky(occ, cam_xy, fwd, side, tree_insts)
        drones, drone_counts = drone_spots(occ, talk, idle, samples, view16, walk_lines, tree_insts)
        door_list = doors(occ)
        print(f"export_hero: {len(door_list)} doorways", flush=True)
        drone_counts["sky"] = {"nx": sky["nx"], "nz": sky["nz"], "max": max(sky["h"])}
        timing["drones"] = time.time() - t0
        print("export_hero: drone spots", json.dumps(drone_counts), flush=True)
        if idle_debug is not None:
            np.savez(_g["IDLE_DEBUG"], **idle_debug, cams=np.array([tuple(c) for c in cam_path]),
                     walk=np.array([q for line in walk_lines for q in line]))
        if _g.get("STOP_AFTER") == "idle":
            with open(os.path.join(OUT_DIR, "idle_spots.json"), "w") as fh:
                json.dump({"counts": idle_counts, "idle_spots": idle, "route_counts": route_counts,
                           "robot_routes": routes, "talk_counts": talk_counts, "talk_spots": talk,
                           "drone_counts": drone_counts, "drone_spots": drones, "doors": door_list}, fh, indent=1)
            return

        # ---- AO bake
        world = tag(bpy.data.worlds.new("HERO_EXPORT_World"))
        world.light_settings.distance = AO_DISTANCE
        hs.world = world
        try:
            hs.render.engine = "CYCLES"
        except TypeError as e:
            raise RuntimeError(f"Cycles unavailable: {e}")
        hs.cycles.samples = AO_SAMPLES
        hs.cycles.seed = 0
        hs.cycles.use_denoising = False
        targets = [i.identifier for i in bpy.types.BakeSettings.bl_rna.properties["target"].enum_items]
        vc_target = next(t for t in targets if "VERTEX" in t)
        hs.render.bake.target = vc_target
        for ob in bake:
            attr = ob.data.color_attributes.new("AO", "BYTE_COLOR", "CORNER")
            ob.data.color_attributes.active_color = attr
            ob.data.color_attributes.render_color_index = ob.data.color_attributes.active_color_index
        for ob in objs:
            ob.select_set(ob in bake, view_layer=vl)
        if bake:
            vl.objects.active = bake[0]
            with bpy.context.temp_override(**hg.bake_context(hs, vl, bake)):
                bpy.ops.object.bake(type="AO", target=vc_target, use_clear=True)
        black = {ob.name: black_faces(ob.data) for ob in bake}
        for ob in bake:
            smooth_ao(ob.data)
        for ob in objs:
            if ob.type == "MESH":
                apply_base(ob.data)
        stray = [ob.name for ob in objs if ob.type == "MESH" and ob.data.color_attributes.get(BASE_ATTR)]
        if stray:
            raise RuntimeError(f"export_hero: {BASE_ATTR} left on {stray[:5]}")
        buried_eyes = [Vector(samples[i][1]) for i in np.linspace(0, len(samples) - 1, BURIED_EYES).round().astype(int)] + [Vector(h[1]) for h in home]
        buried = {ob.name: drop_buried(ob.data, black[ob.name], occ, buried_eyes) for ob in bake}
        print("export_hero: buried faces dropped", sum(buried.values()), "of", sum(map(len, black.values())), "black;",
              json.dumps(dict(sorted(buried.items(), key=lambda kv: -kv[1])[:8])), flush=True)
        timing["bake"] = time.time() - t0

        # ---- camera
        cdata = tag(cam.data.copy())
        cdata.name = "HeroCamera"
        cdata.sensor_fit = "HORIZONTAL"
        hc = tag(bpy.data.objects.new("HeroCamera", cdata))
        hs.collection.objects.link(hc)
        hs.camera = hc
        hc.rotation_mode = "QUATERNION"
        prev = None
        for f in range(hg.FRAME_START, hg.FRAME_END + 1):
            loc, rot, _ = mats[f].decompose()
            if prev is not None:
                rot.make_compatible(prev)
            prev = rot
            hc.location, hc.rotation_quaternion = loc, rot
            hc.keyframe_insert("location", frame=f)
            hc.keyframe_insert("rotation_quaternion", frame=f)
        act = tag(hc.animation_data.action)
        act.name = "Hero"
        from bpy_extras import anim_utils
        for fc in anim_utils.action_get_channelbag_for_slot(act, hc.animation_data.action_slot).fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"

        for ob in objs:
            ob.hide_render = False
        # ---- props
        lan = bpy.data.objects[LANTERN_OBJECT]
        lc = [lan.matrix_world @ Vector(b) for b in lan.bound_box]
        lantern = (sum(v.x for v in lc) / 8, sum(v.y for v in lc) / 8, min(v.z for v in lc))
        radius, frac = blimp_radius(occ, lantern, mats, vfov, cam.data)
        blen, br = plan_blimps()
        night = sorted({m.name for m in M.cache.values() if m.name.startswith("NIGHT_")})
        # the only nodes allowed to carry the Lantern / well-ring night materials (for the Task 4 glb test)
        night_nodes = {}
        for name in sorted(specials):
            for m in specials[name].mats:
                if m.name in (NIGHT_CYAN, NIGHT_WELL):
                    night_nodes.setdefault(m.name, []).append(name)
        # The avenue's paving along its axis (the page draws setts on it and lights it from its height)
        profile = []
        for y in np.arange(avenue.Y0 - 4, AVENUE_PROFILE_END, 10.0):
            z = ground(occ, 8.0, float(y))[0]
            if z is not None:
                profile.append([round(-float(y), 2), round(z, 3)])
        props = {
            "avenue": {"half_width": round(pave_out, 2), "paved": [-AVENUE_PAVED[1], -AVENUE_PAVED[0]], "profile": profile},
            "version": 2, "fps": FPS, "frames": [hg.FRAME_START, hg.FRAME_END],
            "base_vfov_deg": round(math.degrees(vfov), 6),
            "safe_half_tan": {"f250": round(sht250, 6), "f1": round(sht1, 6)},
            "sun": {"dir": gl(sun_dir())},   # unit vector from the scene toward the sun
            "lantern": gl(lantern),
            "blimps": {"count": BLIMP_COUNT, "radius": radius, "altitude": BLIMP_ALTITUDE, "period_s": BLIMP_PERIOD_S,
                       "len": blen, "r": br},
            "walk_paths": walk_paths,
            "well_water": well_water,
            "night": night,
            "night_nodes": night_nodes,
            "idle_spots": idle,
            "robot_routes": routes,
            "talk_spots": talk,
            "drone_spots": drones,
            "doors": door_list,
            "drone_sky": sky,
        }
        with open(os.path.join(OUT_DIR, "hero_props.json"), "w") as fh:
            json.dump(props, fh, indent=1)

        # ---- export
        for ob in objs:
            ob.select_set(True, view_layer=vl)
        hc.select_set(True, view_layer=vl)
        valid = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
        opts = {"export_format": "GLB", "use_selection": True, "use_active_scene": True, "export_cameras": True,
                "export_animations": True, "export_apply": True, "export_extras": True, "export_yup": True,
                "export_vertex_color": "ACTIVE", "export_all_vertex_colors": False, "export_materials": "EXPORT",
                "export_image_format": "WEBP", "export_image_quality": 82, "export_texcoords": True, "export_normals": True,
                "export_lights": False, "export_frame_range": True, "export_anim_slide_to_zero": True,
                "export_force_sampling": True, "export_animation_mode": "ACTIONS", "export_optimize_animation_size": False}
        opts = {k: v for k, v in opts.items() if k in valid}
        glb = os.path.join(OUT_DIR, "hero_raw.glb")
        with bpy.context.temp_override(scene=hs, view_layer=vl):
            bpy.ops.export_scene.gltf(filepath=glb, **opts)
        patch_glb(glb)
        timing["export"] = time.time() - t0

        tri = 0
        for o in objs:
            o.data.calc_loop_triangles()
            tri += len(o.data.loop_triangles)
        out = {
            "counts": {
                "instances": len(insts), "in_frustum": len(in_frustum), "chunks": len(chunks),
                "chunks_kept": len(kept_chunks), "trees_kept": len(kept_trees), "tree_species": len(species),
                "bands": band_count, "mid_backfaces_dropped": backfaces, "objects": len(objs),
                "joined_meshes": len(buckets),
                "palettes": sorted({k[3] for k in buckets if k[3].startswith(PALETTE_PREFIX)}), "named": sorted(specials), "lamps": n_lamps, "triangles": tri,
                "materials": sorted(m.name for m in M.cache.values()),
                "blimp_orbit_visible": round(frac, 4),
                "idle_spots": idle_counts,
                "robot_routes": route_counts,
                "talk_spots": talk_counts,
                "drone_spots": drone_counts,
            },
            "per_collection": dict(sorted(report.items())),
            "blend": os.path.basename(bpy.data.filepath),
            "glb_bytes": os.path.getsize(glb),
            "timing_s": {k: round(v, 1) for k, v in timing.items()},
        }
        with open(os.path.join(OUT_DIR, "export_report.json"), "w") as fh:
            json.dump(out, fh, indent=1)
        print(json.dumps({k: out[k] for k in ("counts", "glb_bytes", "timing_s")}, indent=1))
    finally:
        for w, s in windows:
            if w.scene != s:
                w.scene = s
        cleanup()
        scene.frame_set(frame0)


if __name__ in ("eh", "__main__"):
    run()
