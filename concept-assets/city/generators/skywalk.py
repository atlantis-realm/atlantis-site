"""The raised walkway along both sides of the hero avenue, modelled with building_kit and written by front_buildings.py.

World coordinates, like avenue.py. It replaces the plain deck, rails and posts of the generated SKYWALKS mesh between Y0 and
Y1 (the export drops those: SKYWALK_BOX) and keeps their line, width and column places, so the lifts, the houses' landings
and the people below still fit.

The deck is a boat's hull: white fascia and ribs, slatted timber between them, light set along the edge and under the ribs.
It stands on columns that branch like kelp. The rail towards the avenue is bronze and timber with planted troughs hung on it.
"""
import math

from mathutils import Vector

from building_kit import lerp, Z

PI = math.pi
BAY = 19.4525                            # m between columns
Y0, Y1 = -1225.44, -894.76               # joints of the generated deck
COL0 = -1219.98                          # the first column's y
XI, XO, XC = 17.7, 21.7, 19.7            # inner (avenue) edge, outer edge, columns
DECK = 0.5                               # thickness over the old underside: the walking surface is there
CLOSE = -1160.0                          # nearer than this: the joints' brass, the planters' brackets and vines leaf by leaf
NEAR = -1108.0                           # nearer than this: every slat, rail and leaf
TROUGH, TROUGH_LONG = 0.18, 0.2          # a planter's start and length, in bays: centred on the column (0.28), whose arms fill the view there anyway
HEDGE, VINES = 0.62, 3                   # how tall its leaves are (1: well over the handrail), and how many vines hang from it
LIFT_GAP = (-1155.3, -1152.0)            # the outer rail opens at the lifts
# Half the hull from its avenue edge to the middle: (metres in from the edge, metres over the old underside)
HULL = ((-0.12, 0.42), (-0.16, 0.16), (0.12, -0.1), (0.7, -0.3), (1.35, -0.41), (2.0, -0.45))


def under(y):
    """Height of the old deck's underside."""
    return 17.45 + (y + 1186.53) * 0.020822


def ground(y):
    return 9.29 + (y + 1172.0) * 0.02103


def section():
    """The hull's outline, avenue edge to outer edge: [(x, dz)] for the right-hand side."""
    a = [(XI + u, z) for u, z in HULL]
    return a + [(min(2 * XC - x, XO), z) for x, z in reversed(a[:-1])]


def frames():
    """Where the ribs stand: each column has one a sixth of a bay either side, which its arms carry."""
    return [Y0] + [COL0 + (k - 1) * BAY / 6 for k in range(200) if COL0 + (k - 1) * BAY / 6 < Y1 - 0.5] + [Y1]


def deck(b, sg):
    sec = section()
    P = lambda x, y, dz: Vector((sg * x, y, under(y) + dz))
    ys = frames()
    first = next(i for i, y in enumerate(ys) if y > NEAR)
    fields = list(zip(ys[:first], ys[1:first + 1])) + [(ys[i], ys[min(i + 3, len(ys) - 1)]) for i in range(first, len(ys) - 1, 3)]   # longer far off
    b.part("hull")
    for a, c in fields:
        far = a > NEAR
        b.poly("Paver", [P(XI - 0.12, a, DECK), P(XO + 0.0, a, DECK), P(XO + 0.0, c, DECK), P(XI - 0.12, c, DECK)], Z)
        for i, (p, q) in enumerate(zip(sec, sec[1:])):
            out = Vector((sg * (q[1] - p[1]), 0, -(q[0] - p[0])))
            if out.length < 1e-6: continue
            edge = i < 2 or i >= len(sec) - 3
            if edge or far:
                b.poly("White" if edge else "Timber", [P(*_at(p, a)), P(*_at(q, a)), P(*_at(q, c)), P(*_at(p, c))], out)
                continue
            for j in range(2):                                          # two boards to each facet, in turn light and dark
                u, v = [(lerp(p[0], q[0], t), lerp(p[1], q[1], t)) for t in (j / 2, (j + 1) / 2)]
                m = ("Timber", "TimberLt")[(2 * i + j) % 2]
                b.poly(m, [P(*_at(u, a)), P(*_at(v, a)), P(*_at(v, c)), P(*_at(u, c))], out)
        b.poly("White", [P(XI - 0.12, a, 0.42), P(XI - 0.12, c, 0.42), P(XI - 0.12, c, DECK + 0.08), P(XI - 0.12, a, DECK + 0.08)], Vector((-sg, 0, 0)))
        # a line of light under the lip, and a tile band below it
        b.poly("Clerestory", [P(XI - 0.175, a, 0.2), P(XI - 0.175, c, 0.2), P(XI - 0.165, c, 0.31), P(XI - 0.165, a, 0.31)], Vector((-sg, 0, 0)))
        b.poly("Turq", [P(XI - 0.06, a, 0.05), P(XI - 0.06, c, 0.05), P(XI - 0.18, c, 0.15), P(XI - 0.18, a, 0.15)], Vector((-sg, 0, -0.6)))
    b.part("ribs")
    drop = sec[2:-2]                                                    # from under one edge beam to under the other
    low, wide = [], []                                                  # the lower edge, square to the hull; half the width
    for i, (x, z) in enumerate(drop):
        (x0, z0), (x1, z1) = drop[max(i - 1, 0)], drop[min(i + 1, len(drop) - 1)]
        t = min(1.0, min(i, len(drop) - 1 - i) / 2)                     # both ends taper away under the edge
        n = Vector((z1 - z0, 0, -(x1 - x0))).normalized() * lerp(0.03, 0.18, t)
        low.append((min(x + n.x, XO), z + n.z))
        wide.append(lerp(0.05, 0.12, t))
    for k, y in enumerate(ys):
        if y > NEAR and (k - first) % 3: continue
        for i in range(len(drop) - 1):
            w0, w1 = wide[i], wide[i + 1]
            b.poly("White", [P(*_at(low[i], y - w0)), P(*_at(low[i], y + w0)), P(*_at(low[i + 1], y + w1)), P(*_at(low[i + 1], y - w1))], Vector((sg * (low[i][0] - drop[i][0]), 0, low[i][1] - drop[i][1])))
            for d in ((-1, 1) if y < NEAR else (-1,)):
                b.poly("White", [P(*_at(drop[i], y + w0 * d)), P(*_at(drop[i + 1], y + w1 * d)), P(*_at(low[i + 1], y + w1 * d)), P(*_at(low[i], y + w0 * d))], Vector((0, d, 0)))
    b.part("downlights")
    for k, (a, c) in enumerate(zip(ys, ys[1:])):                        # a warm glass in the timber, every other field
        if k % 2: continue
        y, r = (a + c) / 2, 0.2
        b.poly("Lantern", [P(XC + r * math.cos(t * PI / 4), y + r * math.sin(t * PI / 4), -0.49) for t in range(8)], -Z)


def _at(p, y):
    return p[0], y, p[1]


def column(b, sg, y):
    """A trunk that parts into four arms under the ribs, a tile collar, and a vine climbing it."""
    r = b.rnd
    g, u = ground(y), under(y)
    seg = 8 if y < NEAR else 5
    X = lambda x: sg * x
    b.lathe("StoneLt", (X(XC), y, g - 0.1), [(0.5, 0), (0.5, 0.25), (0.42, 0.36), (0.36, 0.5)], seg)
    fork = u - 3.0
    b.lathe("White", (X(XC), y, g), [(0.36, 0.35), (0.27, 1.6), (0.23, (fork - g) * 0.6), (0.27, fork - g), (0.2, fork - g + 0.35)], seg)
    b.lathe("Turq", (X(XC), y, g), [(0.35, 1.0), (0.34, 1.05), (0.31, 1.5), (0.3, 1.52)], seg)
    b.lathe("Brass", (X(XC), y, fork - 0.12), [(0.29, 0), (0.33, 0.06), (0.29, 0.12)], seg)
    for dx in (-1, 1):
        for dy in (-1, 1):
            p = [(X(XC), y, fork - 0.1), (X(XC + 0.2 * dx), y + 0.5 * dy, fork + 0.9), (X(XC + 0.62 * dx), y + 1.5 * dy, fork + 1.95),
                 (X(XC + 1.25 * dx), y + BAY / 6 * dy, under(y + BAY / 6 * dy) - 0.38)]
            b.tube("White", p, 0.17, 6 if y < NEAR else 4, caps=False, r1=0.09)
            if y < CLOSE:                                               # a brass shoe where the arm takes the rib
                e = p[-1]
                b.lathe("Brass", (e[0], e[1], e[2] - 0.14), [(0.1, 0), (0.17, 0.04), (0.19, 0.2), (0.1, 0.24)], 6)
    if y > NEAR: return
    turns, n = 2.2, 18
    for i in range(n):                                                  # leaves winding up the trunk
        t = i / (n - 1)
        a, z = t * turns * 2 * PI + y, lerp(g + 1.7, fork + 0.2, t)
        b.blob(r.choice(("LeafA", "LeafB", "LeafC", "LeafA")) if i % 7 else "BlossomP", (X(XC) + 0.3 * math.cos(a), y + 0.3 * math.sin(a), z), r.uniform(0.17, 0.27), squash=0.9, jit=0.3)


def rails(b, sg):
    r = b.rnd
    P = lambda x, y, dz: Vector((sg * x, y, under(y) + DECK + dz))
    b.part("rail posts")
    n = round((Y1 - Y0) / (BAY / 12))
    for i in range(n + 1):
        y = lerp(Y0, Y1, i / n)
        if y > NEAR and i % 3: continue
        # posts leaning out over the street like a boat's stanchions
        b.beam("White", P(XI, y, 0.0), P(XI - 0.2, y, 1.12), 0.06)
        if not LIFT_GAP[0] < y < LIFT_GAP[1]: b.beam("White", P(XO - 0.08, y, 0.0), P(XO - 0.08, y, 1.05), 0.06)
    b.part("rail bars")
    for i in range(round((Y1 - Y0) / BAY)):
        y0, y1 = Y0 + i * BAY, Y0 + (i + 1) * BAY
        b.beam("TimberLt", P(XI - 0.21, y0, 1.15), P(XI - 0.21, y1, 1.15), 0.11)
        for h in ((0.25, 0.5, 0.75) if y0 < NEAR else (0.5,)): b.beam("Brass", P(XI - 0.2 * h / 1.12, y0, h), P(XI - 0.2 * h / 1.12, y1, h), 0.028)
        cut = [(y0, y1)] if not y0 < LIFT_GAP[0] < y1 else [(y0, LIFT_GAP[0]), (LIFT_GAP[1], y1)]
        for a, c in cut:
            for h, m, w in ((1.08, "TimberLt", 0.09), (0.55, "Brass", 0.03))[:2 if y0 < NEAR else 1]: b.beam(m, P(XO - 0.08, a, h), P(XO - 0.08, c, h), w)
    b.part("troughs")
    for i in range(round((Y1 - Y0) / BAY)):                             # one to a bay, over its column: the rail between is open, so the houses show
        y0 = Y0 + (i + TROUGH) * BAY; y1 = y0 + TROUGH_LONG * BAY
        q = [(XI - 0.13, 0.42), (XI - 0.55, 0.52), (XI - 0.6, 0.86), (XI - 0.17, 0.86)]
        v = [P(x, y, z) for y in (y0, y1) for x, z in q]
        b.convex(("Coral", "Turq", "Cream")[i % 3], v, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (0, 1, 2, 3), (4, 5, 6, 7)])
        bloom = ("BlossomP", "BlossomY", "BlossomL", "BlossomW")[i % 4]
        near = y0 < NEAR
        hedge(b, lambda x, y, z: P(XI - 0.37 + x, y, 0.84 + z * HEDGE), y0 - 0.1, y1 + 0.1, 11 if near else 4)
        for k in range(6 if near else 2):
            b.blob(bloom, P(XI - 0.45 + r.uniform(-0.25 if near else -0.1, 0.1), lerp(y0 + 0.4, y1 - 0.4, (k + r.uniform(0.2, 0.8)) / (6 if near else 2)), 0.84 + r.uniform(0.36, 0.5) * HEDGE),
                   r.uniform(0.17, 0.26) * (0.8 if near else 1.5), squash=0.8, jit=0.2)
        if not near: continue
        b.beam("White", P(XI - 0.6, y0 - 0.05, 0.85), P(XI - 0.6, y1 + 0.05, 0.85), 0.09)       # the rim
        for k in range(VINES):
            vine(b, P(XI - 0.63, lerp(y0 + 0.3, y1 - 0.3, (k + r.uniform(0.2, 0.8)) / VINES), 0.95), r.choice((0.35, 0.5, 0.7, 0.9)) * r.uniform(0.9, 1.1), Vector((-sg, 0, 0)))
        if y0 < CLOSE:
            for t in (0.16, 0.84):                                  # brackets to the rail
                y = lerp(y0, y1, t)
                b.beam("Brass", P(XI - 0.1, y, 0.2), P(XI - 0.5, y, 0.44), 0.05)
                b.beam("Brass", P(XI - 0.58, y, 0.5), P(XI - 0.63, y, 0.82), 0.06, 0.03)


def hedge(b, at, y0, y1, n):
    """One solid, uneven bank of leaves along a planter: at(x, y, z) places a point x across it and z above its soil."""
    r = b.rnd
    prof = ((-0.3, -0.24), (-0.42, 0.1), (-0.24, 0.42), (0.06, 0.5), (0.26, 0.2), (0.2, -0.03))
    rows = []
    for i in range(n + 1):
        t = i / n
        k = 0.8 if i in (0, n) else (1.22 if i % 2 else 0.74) * r.uniform(0.85, 1.15)
        spill = r.uniform(0.0, 1.6)
        rows.append([at(x * (k if j else 1), lerp(y0, y1, t) + r.uniform(-0.12, 0.12) * (0 < i < n), z * (k if j else spill) * r.uniform(0.85, 1.15)) for j, (x, z) in enumerate(prof)])
    mid = [sum(q, Vector()) / len(q) for q in rows]
    for i in range(n):
        c = (mid[i] + mid[i + 1]) / 2 - Z * 0.15
        for j in range(len(prof) - 1):
            p, q, s, t = rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]
            m = b.leaves()
            for f in (((p, q, s), (p, s, t)) if (i + j) % 2 else ((p, q, t), (q, s, t))): b.poly(m, list(f), sum(f, Vector()) / 3 - c)
    for i, d in ((0, -1), (n, 1)): b.poly("LeafB", rows[i], Vector((0, d, 0)))


def vine(b, p, length, out):
    """A trailing vine: a tapering stem with overlapping folded leaves either side of it, facing out."""
    r, side = b.rnd, Vector((0, 1, 0))
    n = max(5, int(length / 0.15))
    sway, pts = r.uniform(0, 6), []
    for i in range(n + 1):
        t = i / n
        pts.append(p + out * (0.1 * min(1, 4 * t) + 0.03 * math.sin(sway + 5 * t)) + side * (0.1 * math.sin(sway + 4 * t)) - Z * (length * t))
    m = r.choice(("LeafA", "LeafC"))
    for i in range(n):
        s = 0.34 * (1.1 - 0.55 * i / n) * r.uniform(0.85, 1.15)
        d = 1 if i % 2 else -1
        a = pts[i] + out * 0.02
        tip = a + side * (d * s) - Z * (s * 0.75) + out * 0.05
        l, h = a + side * (d * s * 0.25) - Z * (s * 0.85) + out * 0.02, a + side * (d * s * 0.85) - Z * (s * 0.02) + out * 0.02
        ridge = m if i % 5 else "LeafB"
        for f in ((a, l, tip), (a, tip, h)): b.poly(ridge, list(f), out)
        b.poly("LeafB", [a, l, tip, h], -out)
    w, half = side * 0.07, n // 2                                       # a dark stem behind them, tapering to nothing
    b.poly("LeafB", [pts[0] - w, pts[0] + w, pts[half] + w * 0.7, pts[half] - w * 0.7], out)
    b.poly("LeafB", [pts[half] - w * 0.7, pts[half] + w * 0.7, pts[n]], out)


def petals(b, sg, y):
    """A shade over the walkway: a stem that opens into six solar petals, with a ring bench round its foot."""
    P = lambda x, dy, dz: Vector((sg * x, y + dy, under(y) + DECK + dz))
    b.tube("White", [P(XO - 0.55, 0, 0), P(XO - 0.6, 0, 1.6), P(XO - 1.0, 0, 2.75), P(XC, 0, 3.15)], 0.11, 6, r1=0.07)
    b.lathe("TimberLt", tuple(P(XO - 0.55, 0, 0.42)), [(0.2, 0), (0.52, 0), (0.52, 0.08), (0.2, 0.08)], 8)
    c = P(XC, 0, 3.12)
    for k in range(6):
        a = 2 * PI * k / 6 + 0.3
        d, s = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
        root, mid, tip = c + d * 0.15, c + d * 1.15 + Z * 0.42, c + d * 2.05 + Z * 0.5
        for t in (-1, 1):                                               # two leaves folded along the petal's vein
            q = [root, mid + s * t * 0.68 + Z * 0.1, tip]
            q.insert(2, c + d * 1.75 + s * t * 0.5 + Z * 0.54)
            nrm = (q[1] - q[0]).cross(q[-1] - q[0]); nrm = nrm if nrm.z > 0 else -nrm
            b.poly("Solar" if t > 0 else "SolarLt", q, nrm)
            b.poly("Coral" if t > 0 else "Cream", [p - Z * 0.05 for p in q], -nrm)
        b.beam("Brass", root, tip, 0.05)
    b.lathe("Lantern", tuple(c - Z * 0.3), [(0, 0), (0.17, 0.06), (0.2, 0.2), (0.1, 0.3)], 8)


def skywalk(b):
    for sg in (-1, 1):
        deck(b, sg)
        b.part("columns")
        k = 0
        while COL0 + k * BAY < Y1:
            column(b, sg, COL0 + k * BAY)
            k += 1
        rails(b, sg)
        b.part("shades")
        for y in (-1149.6, -1096.0, -1037.0, -978.0): petals(b, sg, y)


WORLD = {"SKYWALK_avenue": (skywalk, 43)}
