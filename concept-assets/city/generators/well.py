"""The tide garden: the plaza round the well at the seaward end of the avenue, modelled with building_kit.

World coordinates, like avenue.py; front_buildings.py writes the file and oneoff/link_well.py puts it in the scene. Rain from the
avenue gathers in two brim-full pools level with the street, reeds and planted islands clean it, and it runs over the lip and down the
tiled shaft, home to the sea the city floats on. The middle stays open: the camera starts there, looking down at the lettering.

People cross on stepping stones on both sides, sit on the pools' edges and the benches, and walk round it with 3 m to spare.

Four parts are special (export_hero.py keeps each as one mesh, src/lib/city/tideGarden.ts draws them): TILES (shaft, pool floors,
paving: one plain skin here, its mosaic and marble drawn by the page from the distances below), WATER, FALLS and GLOW.
The numbers in capitals are repeated in tideGarden.ts; tideGarden.test.ts compares the two.
"""
import math

from mathutils import Vector

from building_kit import lerp, Z

PI = math.pi
NAME = "WELL_garden"
CENTRE, DECK = (0.0, -1210.0), 8.62      # the well's axis and the street's height
LIP_R = 4.2                              # the opening
INNER_R0, INNER_R1 = 4.62, 5.92          # the lower pool, round the opening: the stepping stones cross it
OUTER_R0, OUTER_R1 = 5.98, 7.26          # the upper pool: reeds and islands
RIM_R = 7.66                             # the pools' outer edge
INNER_H, OUTER_H = -0.18, -0.07          # water levels from the street: further down than TALK_TOL, so no one stands on it
COLLAR_H = -3.1                          # the shaft is straight down to here, then opens out
SEA_H = -15.35                           # sea level
STONE_R = 5.32                           # the stepping stones' line
SEAT = (40, 140)                         # bearings of the rim that is raised as a seat, both sides
BENCH = ((34, 64),)                      # bearings of the benches, both sides: the far side, where the page sees them
BENCH_R0, BENCH_R1 = 10.66, 11.75
DRUM = ((LIP_R, COLLAR_H), (4.9, -3.35), (6.7, -4.1), (9.4, -5.7), (11.7, -8.3), (12.8, -11.4), (13.1, SEA_H - 0.3))
DECK_X, DECK_Y = 11.82, 19.75            # half the deck's size
DOME_R, DOME_EDGE, DOME_TOP = LIP_R + 0.24, 0.1, 0.52      # the brass dome over the opening: its edge's radius and height, and its middle's
DOME_RINGS = (2.25, 0.95, 0.42)          # the rings its rods end on
GAP_W, GAP_FAR = 0.62, 1.8               # its gap on the camera's side: half its width, and how near the axis it comes
SPECIAL = ("tiles", "water", "falls", "glow")
SEG = 96


def at(r, brg, h=0.0):
    """The point r out at a bearing (degrees, 0 up the avenue, 90 to the right), h over the street."""
    a = math.radians(brg)
    return Vector((CENTRE[0] + r * math.sin(a), CENTRE[1] + r * math.cos(a), DECK + h))


def out(brg): return Vector((math.sin(math.radians(brg)), math.cos(math.radians(brg)), 0))
def along(brg): return Vector((math.cos(math.radians(brg)), -math.sin(math.radians(brg)), 0))


def spin(b, m, prof, a0=0.0, a1=360.0, seg=SEG, inward=False, caps=False):
    """Turn a profile [(r, h)] round the well between two bearings. Faces look left of the profile's run (up = outwards)."""
    n = max(1, round(seg * (a1 - a0) / 360))
    for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
        for k in range(n):
            p, q = lerp(a0, a1, k / n), lerp(a0, a1, (k + 1) / n)
            nrm = out((p + q) / 2) * (h1 - h0) + Z * (r0 - r1)
            b.poly(m, [at(r0, p, h0), at(r0, q, h0), at(r1, q, h1), at(r1, p, h1)], -nrm if inward else nrm)
    if caps:
        for a, s in ((a0, -1), (a1, 1)): b.poly(m, [at(r, a, h) for r, h in prof], along(a) * s)


def shaft(b):
    b.part("tiles")
    spin(b, "WellTile", [(LIP_R, h) for h in (-0.32, -0.9, -1.6, -2.35, COLLAR_H)])
    spin(b, "WellTile", DRUM)
    # the coping under the running water, the pools' floors and sides, the rim's top
    spin(b, "WellTile", [(INNER_R0, INNER_H - 0.06), (LIP_R + 0.05, INNER_H - 0.06), (LIP_R, -0.32)])
    spin(b, "WellTile", [(INNER_R0, -0.44), (INNER_R0, INNER_H - 0.06)])
    spin(b, "WellTile", [(INNER_R1, -0.44), (5.25, -0.44), (INNER_R0, -0.44)])
    spin(b, "WellTile", [(OUTER_R1, -0.36), (6.6, -0.36), (OUTER_R0, -0.36)])
    spin(b, "WellTile", [(OUTER_R1, 0.02), (OUTER_R1, -0.36)])
    spin(b, "WellTile", [(INNER_R1, OUTER_H - 0.03), (INNER_R1, -0.44)])
    # the street: rings of slabs out to the deck's edges
    for k in range(SEG):
        p, q = 360 * k / SEG, 360 * (k + 1) / SEG
        rows = []
        for a in (p, q):
            d = out(a)
            far = min(DECK_X / max(abs(d.x), 1e-6), DECK_Y / max(abs(d.y), 1e-6))
            rows.append([min(r, far) for r in (OUTER_R1, RIM_R, 8.7, 9.8, 10.9, 12.0, 15.0, 19.0)] + [far])
        for i in range(len(rows[0]) - 1):
            pts = [at(rows[0][i], p, 0.02), at(rows[1][i], q, 0.02), at(rows[1][i + 1], q, 0.02), at(rows[0][i + 1], p, 0.02)]
            uniq = [v for j, v in enumerate(pts) if (v - pts[j - 1]).length > 1e-4]
            if len(uniq) > 2: b.poly("WellTile", uniq, Z)

    b.part("ribs")
    prof = [(r - 0.02, h) for r, h in DRUM[1:]]
    for k in range(16):
        a = 360 * (k + 0.5) / 16
        for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
            i0, i1 = at(r0 - 0.16, a, h0 - 0.05), at(r1 - 0.16, a, h1 - 0.05)
            s = along(a) * 0.11
            e = (i1 - i0).normalized().cross(along(a))
            e = e if e.dot(-out(a)) > 0 else -e
            b.poly("White", [i0 - s, i0 + s, i1 + s, i1 - s], e)
            for t in (-1, 1): b.poly("White", [i0 + s * t, i1 + s * t, at(r1, a, h1) + s * t, at(r0, a, h0) + s * t], along(a) * t)
    for r, h in ((9.3, -5.75), (12.7, -11.4)): spin(b, "White", [(r + 0.1, h + 0.14), (r - 0.2, h + 0.1), (r - 0.2, h - 0.1), (r + 0.1, h - 0.14)], seg=64)
    # a brass nose where the water goes over, and a band at the shaft's foot
    spin(b, "Brass", [(LIP_R, -0.45), (LIP_R - 0.05, -0.43), (LIP_R - 0.06, -0.34), (LIP_R, -0.3)][::-1])
    spin(b, "Brass", [(LIP_R + 0.05, COLLAR_H + 0.1), (LIP_R - 0.09, COLLAR_H + 0.08), (LIP_R - 0.09, COLLAR_H - 0.1), (LIP_R + 0.1, COLLAR_H - 0.14)])


def pools(b):
    b.part("water")
    spin(b, "WellWater", [(OUTER_R1, OUTER_H), (6.6, OUTER_H), (OUTER_R0 - 0.02, OUTER_H), (INNER_R1 - 0.03, INNER_H), (5.25, INNER_H), (INNER_R0, INNER_H),
                          (LIP_R + 0.04, INNER_H - 0.01), (LIP_R - 0.07, -0.3)])
    b.part("rims")
    spin(b, "White", [(INNER_R1, OUTER_H - 0.03), (OUTER_R0, OUTER_H - 0.03)][::-1])
    b.part("tiles")                                                     # its outer side shows through the water from the avenue
    spin(b, "WellTile", [(OUTER_R0, OUTER_H - 0.03), (OUTER_R0, -0.36)][::-1])
    b.part("rims")
    # flush where people walk on to the stones, a seat at the sides
    for s in (1, -1):
        a0, a1 = SEAT if s > 0 else (-SEAT[1], -SEAT[0])
        spin(b, "StoneLt", [(OUTER_R1, -0.05), (OUTER_R1, 0.34), (OUTER_R1 + 0.03, 0.37), (RIM_R - 0.12, 0.37), (RIM_R - 0.1, 0.3), (RIM_R - 0.1, 0.1), (RIM_R, 0.08), (RIM_R, 0.0)][::-1], a0, a1, 144, caps=True)
        n = round((a1 - a0) / 2.5)
        for k in range(n):                                              # its timber: short boards laid across
            p, q = lerp(a0, a1, (k + 0.05) / n), lerp(a0, a1, (k + 0.95) / n)
            m = ("Timber", "TimberLt", "TimberLt")[(k * 7 + k // 3) % 3]
            v = [at(r, a, h) for h in (0.31, 0.43) for r, a in ((OUTER_R1 - 0.04, p), (RIM_R - 0.02, p), (RIM_R - 0.02, q), (OUTER_R1 - 0.04, q))]
            b.convex(m, v, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])


        spin(b, "Lantern", [(RIM_R - 0.095, 0.25), (RIM_R - 0.095, 0.3)][::-1], a0 + 1, a1 - 1, 120)   # a warm line under the boards
        for a, d in ((a0, -1), (a1, 1)):                                # the seat ends in a stone pier with a tile let into it
            lo, hi, e, n = *sorted((a, a + d * 2.5)), a + d * 2.5, along(a + d * 2.5) * d
            spin(b, "StoneLt", [(OUTER_R1 - 0.02, -0.3), (OUTER_R1 - 0.02, 0.4), (RIM_R + 0.0, 0.4), (RIM_R + 0.0, 0.0)][::-1], lo, hi, 144, caps=True)
            spin(b, "White", [(OUTER_R1 - 0.05, 0.39), (OUTER_R1 - 0.05, 0.42), (OUTER_R1 - 0.02, 0.45), (RIM_R, 0.45), (RIM_R + 0.03, 0.42), (RIM_R + 0.03, 0.39)][::-1], lo - 0.2, hi + 0.2, 144, caps=True)
            mid = (OUTER_R1 + RIM_R) / 2
            def tile(m, y0, y1, o, amp=0.0):                            # a strip of the wave: the plaza's current, small
                for i in range(8):
                    x0, x1 = -0.15 + 0.3 * i / 8, -0.15 + 0.3 * (i + 1) / 8
                    w0, w1 = amp * math.sin(x0 * 2 * PI / 0.15), amp * math.sin(x1 * 2 * PI / 0.15)
                    b.poly(m, [at(mid + x0, e, y0 + w0) + n * o, at(mid + x1, e, y0 + w1) + n * o, at(mid + x1, e, y1 + w1) + n * o, at(mid + x0, e, y1 + w0) + n * o], n)
            tile("Turq", 0.1, 0.31, 0.004)
            tile("White", 0.19, 0.24, 0.007, 0.022)
            tile("Brass", 0.258, 0.27, 0.007, 0.022)
            tile("SolarLt", 0.145, 0.175, 0.007, 0.022)

def stones(b):
    """The way across: one line of flat stones on each side of the opening, level with the street."""
    r = b.rnd
    b.part("stones")
    spots = []
    for s in (1, -1):
        n = 9
        line = [(6.74, 13.0)] + [(STONE_R, lerp(22, 158, k / (n - 1))) for k in range(n)] + [(6.74, 167.0)]
        for i, (d, a) in enumerate(line):
            c, end = at(d, a * s), i in (0, len(line) - 1)
            # long way round the ring, a hand's width from the next; no two of the same outline
            u, v = along(a * s), out(a * s)
            wu, wv = (0.52, 0.4) if end else (0.68 * r.uniform(0.86, 1.0), 0.46 * r.uniform(0.86, 1.02))
            sq, p1, p2, p3 = r.uniform(2.3, 3.4), *(r.uniform(0, 6) for _ in range(3))
            def ring(f, h):
                pts = []
                for k in range(18):
                    t = 2 * PI * k / 18
                    x, y = math.cos(t), math.sin(t)
                    q = (abs(x) ** sq + abs(y) ** sq) ** (-1 / sq) * (1 + 0.04 * math.sin(2 * t + p1) + 0.035 * math.sin(3 * t + p2) + 0.02 * math.sin(5 * t + p3))
                    pts.append(c + u * x * q * wu * f + v * y * q * wv * f + Z * h)
                return pts
            chips = {r.randrange(18): r.uniform(0.5, 1.0) for _ in range(4)}
            def chip(pts, f): return [q + (Vector((c.x, c.y, q.z)) - q) * f * chips.get(k, 0) for k, q in enumerate(pts)]   # corners knocked off, top to foot
            rows = [ring(0.93, 0.05), ring(0.98, 0.035), ring(1.0, 0.0), ring(0.99, -0.12), ring(0.93, -0.31), ring(0.86, -0.44)]
            rows = [chip(q, f) for q, f in zip(rows, (0.1, 0.1, 0.095, 0.07, 0.03, 0.0))]
            b.part("tiles")
            b.poly("WellTile", rows[0], Z)
            for j, (hi, lo) in enumerate(zip(rows, rows[1:])):
                if j == 4: b.part("stones")
                for k in range(18):
                    q = (k + 1) % 18
                    b.poly("StoneDk" if j == 4 else "WellTile", [hi[k], hi[q], lo[q], lo[k]], (hi[k] + hi[q]) / 2 - c + Z * (0.6 if j < 2 else 0))
            spots.append((c.x, c.y))
    return spots


def dome_h(r):
    """The dome's height over the street, r out from the axis: upright at its edge, knee high in the middle."""
    return DOME_EDGE + (DOME_TOP - DOME_EDGE) * math.sqrt(max(0.0, 1 - (r / DOME_R) ** 2))


def in_gap(x, y):
    """Whether a point (from the axis; -y is the camera's side) is in the dome's gap: an arch lying on it, its foot on the edge."""
    straight = GAP_FAR + GAP_W
    k = max(0.0, straight + y) / GAP_W
    return y < 0 and (abs(x) / GAP_W) ** 2.6 + k ** 2.6 < 1


def dome(b):
    """A low brass dome over the opening: the thin rods and the wave of a railing, laid over it. The gap towards the camera is
    the size of a person: the home page dives in there (HomeScene.ts)."""
    b.part("rail")
    on = lambda r, a, up=0.0: at(r, a, dome_h(r) + up)
    free = lambda p: not in_gap(p.x - CENTRE[0], p.y - CENTRE[1])

    def bar(pts, rad, sides=3):
        """A bar along pts, cut where it meets the gap."""
        run = []
        for p, q in zip(pts, pts[1:] + [None]):
            if free(p): run.append(p)
            if q is not None and free(p) != free(q):
                u, v = (p, q) if free(p) else (q, p)                    # u outside the gap, v in it
                for _ in range(12):
                    m = (u + v) / 2
                    u, v = (m, v) if free(m) else (u, m)
                run.append(u)
            if len(run) > 1 and (q is None or free(p) and not free(q)): b.tube("Brass", run, rad, sides, caps=False)
            if q is None or not free(q): run = []

    for k in range(80):                                                 # fewer of them further in, so the mesh stays open
        a = 360 * (k + 0.5) / 80                                        # none on the avenue's axis
        rib = k % 5 == 2
        r1 = DOME_RINGS[2] if rib else DOME_RINGS[1] if k % 5 in (0, 4) else DOME_RINGS[0]
        n = 9 if rib else 6
        bar([on(DOME_R + (r1 - DOME_R) * (j / n) ** 1.7, a) for j in range(n + 1)], 0.014 if rib else 0.007, 4 if rib else 3)
        if rib:
            b.tube("Brass", [at(DOME_R, a, INNER_H - 0.05), at(DOME_R, a, DOME_EDGE)], 0.028, 6, caps=False)
            b.lathe("Brass", tuple(at(DOME_R, a, INNER_H - 0.05)), [(0.09, 0.03), (0.07, 0.1), (0.03, 0.12)], 8)
    for r, rad in zip(DOME_RINGS, (0.009, 0.009, 0.02)): bar([on(r, 360 * k / 64) for k in range(65)], rad)
    for mid, amp, waves, rads in ((3.36, 0.46, 12, (0.02, 0.01)), (1.5, 0.3, 8, (0.014,))):       # the avenue's current, and a finer one crossing it
        for f, rad in zip((0, PI), rads):
            n = waves * 18
            bar([on(mid + amp * math.sin(2 * PI * k / 18 + f), 360 * k / n, 0.012) for k in range(n + 1)], rad)
    spin(b, "Brass", [(DOME_R + 0.034 * math.cos(2 * PI * k / 6), DOME_EDGE + 0.034 * math.sin(2 * PI * k / 6)) for k in range(7)], seg=88)
    # the arch round the gap, as thick as the edge it stands on
    arch = []
    for k in range(29):
        t = PI * k / 28
        x, y = GAP_W * abs(math.cos(t)) ** (2 / 2.6) * (1 if t < PI / 2 else -1), -(GAP_FAR + GAP_W) + GAP_W * math.sin(t) ** (2 / 2.6)
        arch.append((x, y))
    foot = math.sqrt(DOME_R ** 2 - GAP_W ** 2)
    side = [lerp(foot, GAP_FAR + GAP_W, (k / 6) ** 1.6) for k in range(6)]
    arch = [(GAP_W, -y) for y in side] + arch + [(-GAP_W, -y) for y in reversed(side)]
    b.tube("Brass", [Vector((CENTRE[0] + x, CENTRE[1] + y, DECK + dome_h(math.hypot(x, y)))) for x, y in arch], 0.03, 6, caps=False)


def blades(b, p, n, h, spread, m=("LeafA", "LeafB"), width=0.05, bend=0.35):
    """A tuft of long leaves that arch over: iris, sedge, reed."""
    r = b.rnd
    for k in range(n):
        a = r.uniform(0, 2 * PI)
        d, s = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0)) * width
        q, H = p + d * spread * r.uniform(0.1, 1.0), h * r.uniform(0.65, 1.1)
        mid, tip = q + Z * H * 0.62 + d * H * bend * 0.3, q + Z * H * r.uniform(0.86, 1.0) + d * H * bend
        b.poly(r.choice(m), [q - s * 0.7, q + s * 0.7, mid + s, mid - s], d + Z * 0.3)
        b.poly(r.choice(m), [mid - s, mid + s, tip], d + Z)


def flower(b, p, m, s=0.1):
    """An open bloom: five petals round an eye."""
    a0 = b.rnd.uniform(0, 6)
    for k in range(5):
        a = a0 + 2 * PI * k / 5
        d, t = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        b.poly(m, [p, p + d * s * 0.7 - t * s * 0.42 + Z * s * 0.35, p + d * s * 1.15 + Z * s * 0.5, p + d * s * 0.7 + t * s * 0.42 + Z * s * 0.35], Z)
    b.poly("BlossomY", [p + Vector((math.cos(2 * PI * k / 3), math.sin(2 * PI * k / 3), 0)) * s * 0.26 + Z * s * 0.22 for k in range(3)], Z)


def shrub(b, p, s, bloom=None, leaves=26):
    """A low shrub to be seen from close by: folded leaves all round a dark core, and flowers standing out of it."""
    r, p = b.rnd, Vector(p)
    b.blob("LeafC", p + Z * s * 0.3, s * 0.62, squash=0.8, jit=0.15)
    for k in range(leaves):
        a, up = k * 2.4 + r.uniform(-0.2, 0.2), (k + 0.5) / leaves      # evenly over the dome, from the ground up
        e = PI / 2 * up ** 0.8
        d = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        t = Vector((-math.sin(a), math.cos(a), 0))
        n = t.cross(d) * -1 if t.cross(d).z < 0 else t.cross(d)
        q, long = p + Z * s * 0.25 + d * s * 0.42, s * r.uniform(0.6, 0.8)
        mid, tip = q + d * long * 0.5 + n * long * 0.12, q + d * long - Z * long * 0.16 * (1 - up)
        m = ("LeafA", "LeafB", "LeafA", "LeafC")[r.randrange(4)]
        for g in (1, -1): b.poly(m, [q, mid + t * g * long * 0.24 + n * long * 0.06, tip, mid], n)
    if bloom:
        for k in range(6):
            a, k2 = k * 2.4 + 0.7, 0.25 + 0.6 * math.sqrt(k / 6)
            flower(b, p + Vector((math.cos(a) * s * k2, math.sin(a) * s * k2, s * (1.12 - 0.55 * k2 * k2))), bloom, s * r.uniform(0.3, 0.4))


def island(b, brg, w):
    """A mound of soil inside a ring of rounded stones, planted to the edge."""
    r = b.rnd
    c = at(6.62, brg)
    b.part("islands")
    u, v = along(brg), out(brg)
    edge = lambda k, n, f=1.0, h=0.0: c + u * math.cos(2 * PI * k / n) * w * f + v * math.sin(2 * PI * k / n) * 0.52 * f + Z * h
    for k in range(14):
        p, q = edge(k, 14), edge(k + 1, 14)
        b.poly("Soil", [p, q, edge(k + 1, 14, 0.55, 0.16), edge(k, 14, 0.55, 0.16)], (p - c) + Z)
    b.poly("Turf", [edge(k, 14, 0.55, 0.16) for k in range(14)], Z)
    n = max(9, int(w * 13))
    for k in range(n): b.blob(("StoneLt", "Stone", "StoneDk")[r.randrange(3)], edge(k + r.uniform(-0.2, 0.2), n, 1.03, -0.06), r.uniform(0.13, 0.19), squash=0.75, jit=0.16)
    if w > 0.9:                                                         # low, so the houses behind stay in view
        for t in (-0.42, 0.4): shrub(b, c + u * t * w + Z * 0.08, 0.34, ("BlossomP", "BlossomW")[t > 0])
    for k in range(int(w * 7)):                                         # low cover, then tall leaves, then bloom above them
        t = r.uniform(-0.85, 0.85)
        b.blob(b.leaves(), c + u * t * w + v * r.uniform(-0.3, 0.3) + Z * 0.14, r.uniform(0.13, 0.21), squash=0.7, jit=0.3)
    for k in range(int(w * 5)):
        q = c + u * r.uniform(-0.8, 0.8) * w + v * r.uniform(-0.26, 0.26) + Z * 0.08
        blades(b, q, 9, r.uniform(0.5, 0.8), 0.1, ("LeafA", "LeafB", "LeafB", "LeafC"), 0.028, 0.42)
        m = ("BlossomL", "BlossomP", "BlossomW", "BlossomL")[k % 4]
        for j in range(2):
            top = q + Vector((r.uniform(-0.14, 0.14), r.uniform(-0.14, 0.14), r.uniform(0.55, 0.85)))
            b.tube("LeafB", [q, lerp(q, top, 0.6) + u * 0.02, top], 0.009, 3, caps=False)
            flower(b, top, m, r.uniform(0.1, 0.14))


ISLANDS = ((78, 0.95), (52, 0.62), (112, 0.7), (-74, 1.0), (-108, 0.85))      # bearing, half width

LAMPS = ((24, 6.75), (33, 6.35), (90, 6.3), (143, 6.45), (152, 6.85), (-20, 6.4), (-32, 6.8), (-62, 6.35), (-118, 6.35), (-146, 6.8), (-153, 6.4))     # bearing, metres out


def garden(b, clear):
    r = b.rnd
    for brg, w in ISLANDS: island(b, brg, w)
    b.part("reeds")
    for s in (1, -1):
        for a0, a1, n in ((59, 66, 6), (90, 104, 11), (120, 136, 10)) if s > 0 else ((44, 60, 11), (88, 96, 6)):
            for k in range(n):
                c, tall = at(r.uniform(6.2, 7.05), s * r.uniform(a0, a1), -0.3), r.choice((0.75, 1.0, 1.3, 1.7))
                blades(b, c, 5, tall, 0.07, ("LeafB", "LeafA", "LeafB"), 0.022, 0.16 + 0.12 * (tall < 1))
                if tall > 1.2 and k % 2:                                # bulrushes, on stems of their own
                    t = c + Vector((r.uniform(-0.05, 0.05), r.uniform(-0.05, 0.05), r.uniform(1.45, 1.75)))
                    b.tube("LeafB", [c, t + Z * 0.24], 0.01, 3, caps=False)
                    b.tube("Timber", [t - Z * 0.02, t + Z * 0.15], 0.022, 6)
    for k in range(13):                                                 # papyrus on one side only
        c = at(r.uniform(6.25, 7.0), -r.uniform(122, 137), -0.3)
        t = c + Vector((r.uniform(-0.22, 0.22), r.uniform(-0.22, 0.22), r.uniform(1.0, 1.75)))
        b.tube("LeafC", [c, lerp(c, t, 0.6) + (t - c).cross(Z) * 0.02, t], 0.014, 3, caps=False)
        for j in range(13):
            d = Vector((math.cos(j * 2.4), math.sin(j * 2.4), 0))
            w = Vector((-d.y, d.x, 0)) * 0.012
            m = t + d * 0.17 + Z * 0.12
            b.poly(("LeafA", "LeafB")[j % 2], [t - w * 0.5, t + w * 0.5, m + w, m - w], Z)
            b.poly(("LeafA", "LeafB")[j % 2], [m - w, m + w, t + d * 0.31 + Z * 0.04], Z)
    b.part("lilies")
    spots, tries = [], 0
    while len(spots) < 54 and tries < 4000:
        tries += 1
        outer = r.random() < 0.8
        size = r.uniform(0.1, 0.23)
        r0, r1 = (OUTER_R0, OUTER_R1) if outer else (INNER_R0, INNER_R1)
        d = r.uniform(r0 + size + (0.1 if outer else 0.25), r1 - size - 0.08)
        a = r.uniform(0, 360) if outer else r.choice((r.uniform(-13, 1), r.uniform(169, 182)))     # off the axis, not across it
        if outer and not math.sin(a * PI / 180 * 7) > -0.15: continue      # they drift together, with open water between
        p = at(d, a)
        if any((p.x - x) ** 2 + (p.y - y) ** 2 < (0.95 + size) ** 2 for x, y in clear): continue
        if any((p - q).length < size + t + 0.02 for q, t in spots) or any((p - at(o, g)).length < size + 0.45 for g, o in LAMPS): continue
        brg = (a + 180) % 360 - 180
        if outer and any(abs(brg - i) < math.degrees(w / 6.6) + 2 for i, w in ISLANDS): continue
        spots.append((p, size))
        h = (OUTER_H if outer else INNER_H) + 0.012
        a0 = r.uniform(0, 6)
        ray = lambda k, f, up=0.0: p + Vector((math.cos(a0 + 5.9 * k / 10) * size * f, math.sin(a0 + 5.9 * k / 10) * size * f, h + up))
        two = (("LeafA", "LeafB"), ("LeafC", "LeafA"), ("LeafB", "LeafA"))[len(spots) % 3]
        for k in range(10):                                             # wedges in two greens for its veins, and a rim that turns up
            b.poly(two[k % 2], [ray(0, 0, 0.004), ray(k, 0.86), ray(k + 1, 0.86)], Z)
            if size > 0.15: b.poly(two[1], [ray(k, 0.86), ray(k, 1.0, size * 0.11), ray(k + 1, 1.0, size * 0.11), ray(k + 1, 0.86)], Z)
        if len(spots) % 4 == 0:
            c = p + Z * (h + 0.02)
            flower(b, c, ("BlossomW", "BlossomP")[len(spots) % 8 == 0], 0.13)
            flower(b, c + Z * 0.02, ("BlossomW", "BlossomP")[len(spots) % 8 == 0], 0.115)
            flower(b, c + Z * 0.045, "BlossomW", 0.085)
    b.part("trailers")                                                  # over the lip on the far side, down the tiles
    for k in range(20):
        s, i = 1 if k % 2 else -1, k // 2
        brg = s * (31 + 5.4 * i + r.uniform(-1.2, 1.2))
        long = lerp(0.35, 1.25, min(1, i / 5)) * r.uniform(0.65, 1.2)   # short by the avenue's axis, longer to the sides
        for j in range(3): vine(b, at(LIP_R - 0.09, brg + (j - 1) * 1.5 + r.uniform(-0.4, 0.4), -0.3), long * (0.6, 1, 0.4)[(j + k) % 3], -out(brg), along(brg))
        b.blob(b.leaves(), at(LIP_R + 0.06, brg, -0.2), r.uniform(0.13, 0.2), squash=0.7, jit=0.3)


def vine(b, p, length, face, side):
    """A trailer down the tiles: a stem you can see and pointed leaves on it, folded along the middle, smaller towards the tip."""
    r = b.rnd
    n = max(3, int(length / 0.105))
    sway = r.uniform(0, 6)
    pts = [p + side * (0.05 * math.sin(sway + 5 * i / n)) - Z * (length * i / n) for i in range(n + 1)]
    b.tube("LeafC", pts[::3] + [pts[-1]] if n % 3 else pts[::3], 0.011, 3, caps=False)
    for i in range(1, n + 1):
        s = (0.2 if i % 3 else 0.13) * (1.1 - 0.5 * i / n) * r.uniform(0.85, 1.15)
        t = (1 if i % 2 else -1) * r.uniform(0.5, 1.0) * (i < n)
        d = side * math.sin(t) - Z * math.cos(t)
        w, m = side * math.cos(t) + Z * math.sin(t), ("LeafA", "LeafB", "LeafC")[r.randrange(3)]
        a = pts[i] + face * 0.012
        tip = a + d * s + face * 0.02
        for q in (1, -1): b.poly(m, [a, a + d * s * 0.2 + w * q * s * 0.4 + face * 0.035, a + d * s * 0.55 + w * q * s * 0.33 + face * 0.04, tip], face)


def benches(b):
    r = b.rnd
    for s in (1, -1):
        for lo, hi in BENCH:
            a0, a1 = (lo, hi) if s > 0 else (-hi, -lo)
            b.part("benches")
            # one marble body: the seat in front, a planted back behind it
            spin(b, "White", [(BENCH_R1, 0.0), (BENCH_R1, 0.66), (11.2, 0.7), (11.14, 0.66), (11.12, 0.4), (BENCH_R0 + 0.12, 0.38), (BENCH_R0 + 0.16, 0.08), (BENCH_R0 + 0.16, 0.0)], a0, a1, 120, caps=True)
            spin(b, "Turq", [(BENCH_R0 + 0.155, 0.05), (BENCH_R0 + 0.145, 0.12)][::-1], a0, a1, 120)
            spin(b, "Lantern", [(BENCH_R0 + 0.125, 0.23), (BENCH_R0 + 0.115, 0.29)][::-1], a0 + 0.6, a1 - 0.6, 120)   # a warm line under the seat
            n = round((a1 - a0) * PI / 180 * 10.9 / 0.17)
            for k in range(n):
                p, q = lerp(a0, a1, (k + 0.08) / n), lerp(a0, a1, (k + 0.92) / n)
                v = [at(d, a, h) for h in (0.32, 0.44) for d, a in ((BENCH_R0, p), (11.11, p), (11.11, q), (BENCH_R0, q))]
                b.convex(("TimberLt", "Timber", "TimberLt", "TimberLt")[(k * 5) % 4], v, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
            b.part("bench planting")
            m = 11
            for k in range(m):
                p = at(11.46, lerp(a0 + 1.4, a1 - 1.4, k / (m - 1)), 0.62)
                shrub(b, p, r.uniform(0.3, 0.38), leaves=11)
                if k % 2 == 0: blades(b, p, 10, r.uniform(0.7, 1.0), 0.16, ("LeafA", "LeafB", "LeafC"), 0.03, 0.5)
                for j in range(3):
                    top = p + Vector((r.uniform(-0.25, 0.25), r.uniform(-0.25, 0.25), r.uniform(0.3, 0.46)))
                    b.tube("LeafB", [p + Z * 0.1, top], 0.009, 3, caps=False)
                    flower(b, top, ("BlossomP", "BlossomL", "BlossomY", "BlossomW")[(k + j // 2) % 4], r.uniform(0.1, 0.15))


def light(b):
    b.part("glow")
    spin(b, "WellGlow", [(OUTER_R1 - 0.01, -0.17), (OUTER_R1 - 0.01, -0.145)][::-1])                    # under the rim, in the water
    spin(b, "WellGlow", [(INNER_R1 - 0.01, -0.28), (INNER_R1 - 0.01, -0.255)][::-1])
    spin(b, "WellGlow", [(LIP_R - 0.095, COLLAR_H - 0.03), (LIP_R - 0.095, COLLAR_H + 0.03)][::-1])     # the shaft's foot
    b.part("lilies")
    for a, d in LAMPS:
        p = at(d, a, OUTER_H)                                           # lamps that float among the lilies: a glass bud in a brass cup
        b.lathe("Copper", tuple(p), [(0.125, 0.012), (0.11, 0.028), (0.05, 0.03), (0.06, 0.055)], 10)
        b.lathe("Lantern", tuple(p), [(0.045, 0.05), (0.066, 0.095), (0.05, 0.15), (0.0, 0.2)], 8)
        for k in range(10):                                             # pale petals standing round the light, in two rows
            t, up, far = 2 * PI * k / 10, (0.17 if k % 2 else 0.12), (0.092 if k % 2 else 0.125)
            e, w = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
            b.poly("Cream", [p + e * 0.055 + Z * 0.05 - w * 0.02, p + e * 0.055 + Z * 0.05 + w * 0.02, p + e * far * 0.92 + Z * up * 0.7 + w * 0.032, p + e * far + Z * up, p + e * far * 0.92 + Z * up * 0.7 - w * 0.032], e)


def falls(b):
    """Where the lip runs fullest the water falls clear of the wall: beside the lettering, never in front of it."""
    b.part("falls")
    for s in (1, -1):
        for lo, hi in ((98, 112), (117, 124)):
            n = 6
            prof = [(LIP_R - 0.06 - 0.46 * (1 - math.exp(-1.1 * d)), -0.29 - d) for d in (0, 0.05, 0.2, 0.45, 0.9, 1.6, 2.6, 4.2, 7.5, 11.0, -0.29 - SEA_H)]
            for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
                for k in range(n):
                    p, q = s * lerp(lo, hi, k / n), s * lerp(lo, hi, (k + 1) / n)
                    b.poly("WellFall", [at(r0, p, h0), at(r0, q, h0), at(r1, q, h1), at(r1, p, h1)], -out((p + q) / 2) + Z * 0.01)


def tide_garden(b):
    shaft(b)
    pools(b)
    garden(b, stones(b))
    dome(b)
    benches(b)
    light(b)
    falls(b)


WORLD = {NAME: (tide_garden, 44)}
