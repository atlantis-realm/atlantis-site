"""The tide garden's model, before anything is written: its budget, the words left clear, room to walk round it, water nobody stands on.
Needs mathutils, so run it with Blender's Python:

    flatpak run --command=blender org.blender.Blender --factory-startup -b --python-exit-code 1 --python "$PWD/test/test_well.py"
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import front_buildings as fb  # noqa: E402
import well  # noqa: E402

BUDGET = 42000
WORDS_X, WORDS_Y, WORDS_Z = 3.5, (-1210.35, -1205.6), 2.3       # the lettering's sides, its near and far edge, its top
CAMERA = (0.0, -1215.49, 12.47)                  # the page's first camera
TALK_TOL, WALK = 0.06, 3.0                       # export_hero.py's; metres kept clear round the pools

b = fb.design(well.NAME)
tris = b.triangles()
assert 0 < sum(tris.values()) <= BUDGET, tris
assert set(well.SPECIAL) <= set(b.parts), "a part the page draws is missing"
used = {m for p in b.parts.values() for m in p["m"]}
assert used <= {*fb.COLORS, *fb.SHARED}, used - {*fb.COLORS}

for name, p in b.parts.items():
    for x, y, z in p["v"]:
        assert all(map(math.isfinite, (x, y, z))), name
        if name != "rail" and WORDS_Z < z < CAMERA[2] - 0.5:         # only the dome's thin bars in front of the words as /city's first camera sees them
            k = (CAMERA[2] - WORDS_Z) / (CAMERA[2] - z)
            u, v = CAMERA[0] + (x - CAMERA[0]) * k, CAMERA[1] + (y - CAMERA[1]) * k
            assert not (abs(u) < WORDS_X and WORDS_Y[0] < v < WORDS_Y[1]), f"{name} hides the words at {x:.2f}, {y:.2f}, {z:.2f}"
        r = math.hypot(x - well.CENTRE[0], y - well.CENTRE[1])
        if name != "tiles" and z > well.DECK + 0.06:
            assert not well.RIM_R + 0.1 < r < min(well.BENCH_R0, well.RIM_R + WALK) - 0.02 or z > well.DECK + 1.9, f"{name} stands in the walk round the pools, {r:.2f} m out"

assert well.BENCH_R0 - well.RIM_R >= WALK - 1e-6, "less than 3 m between the pools and the benches"
assert max(well.INNER_H, well.OUTER_H) < -TALK_TOL, "people could be stood on the water"
# the dome: knee high, and nothing of it in its gap, where the home page dives in
for x, y, z in b.parts["rail"]["v"]:
    assert z < well.DECK + 0.6, f"the dome is {z - well.DECK:.2f} m high"
    x, y = x - well.CENTRE[0], y - well.CENTRE[1]
    assert not (abs(x) < 0.5 and -4.2 < y < -2.2 and z > well.DECK), f"the dome's gap is blocked at {x:.2f}, {y:.2f}"
print("test_well: OK", sum(tris.values()), "triangles")
