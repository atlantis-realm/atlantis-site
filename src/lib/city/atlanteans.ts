// The people of Atlantis: four bodies, shared by everyone, and a painted texture each (atlanteanPaint.ts) that makes
// them who they are. All of it is made in code, with nothing to download or license.
//
// A body is one low-poly skin, with thin layers over it (coat, skirt, collar, hair, hat) that the
// texture cuts to shape or leaves out, and a small thing or two to carry (PROPS). It stands in one rest pose (arms down, facing +z, left is +x, metres), each
// point tied to a bone or two; a pose turns the bones.

import * as THREE from 'three';
import {
	RECTS,
	SPANS,
	TEXTURE_SIZE,
	headTurn,
	paintFace,
	paintLook,
	wears,
	type BodyKind,
	type Idle,
	type Layer,
	type Look,
	type Mouth,
	type Part,
	type PropKind
} from './atlanteanPaint.ts';
import {
	GESTURES,
	footAt,
	riseAt,
	speechAt,
	strideOf,
	strokeAt,
	trunkAt,
	walkOf,
	type Gait,
	type Gesture,
	type Phrase
} from './atlanteanMotion.ts';

type V3 = [number, number, number];

export const BONES = [
	'hips',
	'chest',
	'head',
	'armL',
	'foreL',
	'handL',
	'armR',
	'foreR',
	'handR',
	'thighL',
	'shinL',
	'footL',
	'thighR',
	'shinR',
	'footR',
	/** What the right hand leans on: it goes with the hand but stays upright. */
	'held',
	/** The fingers. */
	'gripL',
	'gripR',
	/** What hangs from the left hand, upright too. */
	'hung'
] as const;
export type Bone = (typeof BONES)[number];
type Weights = Partial<Record<Bone, number>>;

/** Shape, as shares of the middle build; height in metres. */
type Build = {
	height: number;
	shoulders: number;
	chest: number;
	bust: number;
	waist: number;
	hips: number;
	limbs: number;
};

export const BODIES: Record<BodyKind, Build> = {
	slight: {
		height: 1.65,
		shoulders: 0.88,
		chest: 0.92,
		bust: 0.016,
		waist: 0.92,
		hips: 1.0,
		limbs: 0.88
	},
	lean: {
		height: 1.79,
		shoulders: 0.95,
		chest: 0.93,
		bust: 0,
		waist: 0.95,
		hips: 0.93,
		limbs: 0.93
	},
	broad: {
		height: 1.82,
		shoulders: 1.21,
		chest: 1.12,
		bust: 0,
		waist: 1.08,
		hips: 0.99,
		limbs: 1.1
	},
	full: {
		height: 1.67,
		shoulders: 1.02,
		chest: 1.19,
		bust: 0.018,
		waist: 1.62,
		hips: 1.22,
		limbs: 1.12
	}
};

/** Four heads, each with a character: widths and lengths as shares of the middle one's, the rest in metres. */
type Head = {
	jaw: number;
	cheek: number;
	crown: number;
	/** Length from the cheekbones down. */
	chin: number;
	/** How far the chin comes forward, and how wide it is. */
	point: number;
	square: number;
	/** The nose: how far its tip stands out, its bridge, a bump on the bridge, and half its width at the nostrils. */
	nose: number;
	bridge: number;
	hook: number;
	wing: number;
	/** Brow ridge, eye sockets, cheekbones, hollow cheeks, lips. */
	brow: number;
	socket: number;
	bone: number;
	hollow: number;
	lips: number;
};
const HEADS: readonly Head[] = [
	// Heart-shaped: wide at the eyes, a neat pointed chin, a small turned-up nose.
	{
		...{ jaw: 0.86, cheek: 1.02, crown: 1.0, chin: 0.92, point: 0.007, square: 0.014 },
		...{ nose: 0.018, bridge: 0.004, hook: -0.002, wing: 0.0115 },
		...{ brow: 0.001, socket: 0.004, bone: 0.004, hollow: 0.002, lips: 0.0045 }
	},
	// Round: full cheeks, a short broad nose.
	{
		...{ jaw: 1.12, cheek: 1.09, crown: 1.02, chin: 0.89, point: 0.002, square: 0.024 },
		...{ nose: 0.02, bridge: 0.003, hook: 0, wing: 0.02 },
		...{ brow: 0.002, socket: 0.004, bone: 0.006, hollow: -0.004, lips: 0.005 }
	},
	// Long: high cheekbones over hollows, a long straight nose.
	{
		...{ jaw: 0.87, cheek: 0.99, crown: 0.95, chin: 1.07, point: 0.006, square: 0.018 },
		...{ nose: 0.027, bridge: 0.009, hook: 0.002, wing: 0.013 },
		...{ brow: 0.003, socket: 0.006, bone: 0.007, hollow: 0.006, lips: 0.005 }
	},
	// Square: a heavy brow and jaw, a strong nose.
	{
		...{ jaw: 1.19, cheek: 1.01, crown: 1.0, chin: 1.05, point: 0.01, square: 0.03 },
		...{ nose: 0.027, bridge: 0.009, hook: 0.004, wing: 0.0165 },
		...{ brow: 0.006, socket: 0.006, bone: 0.004, hollow: 0.003, lips: 0.003 }
	}
];
/** Heads and hands a little larger than life: it is the faces that people look for. */
const HEAD_SIZE = 1.11;
/** The columns of the head, in degrees round from the front, and its rows. */
const HEAD_TURNS = [
	-180, -128, -92, -64, -42, -26, -15, -7, 0, 7, 15, 26, 42, 64, 92, 128, 180
].map((d) => (d * Math.PI) / 180);
const HEAD_YS = [
	1.485, 1.501, 1.513, 1.524, 1.5345, 1.5425, 1.551, 1.5645, 1.5765, 1.588, 1.602, 1.6135, 1.6235,
	1.637, 1.65, 1.69, 1.725, 1.74
];
/** The plain skull: half width, half depth, how far forward. */
const SKULL: readonly [y: number, rx: number, rz: number, z: number][] = [
	[1.485, 0.032, 0.034, 0.028],
	[1.501, 0.052, 0.058, 0.026],
	[1.524, 0.063, 0.071, 0.018],
	[1.546, 0.068, 0.078, 0.013],
	[1.574, 0.073, 0.084, 0.008],
	[1.601, 0.077, 0.088, 0.004],
	[1.622, 0.079, 0.09, 0.002],
	[1.646, 0.08, 0.092, -0.001],
	[1.69, 0.075, 0.089, -0.004],
	[1.725, 0.05, 0.06, -0.008],
	[1.74, 0, 0, -0.008]
];
/** A soft bump of the face, the same on both sides: at `cx`, `cy`, so wide and so tall. */
const swell = (x: number, y: number, cx: number, cy: number, w: number, h: number): number =>
	Math.exp(-(((Math.abs(x) - cx) / w) ** 2) - ((y - cy) / h) ** 2);

/** Where the skin is at angle `a` and height `y` (as the texture has them) on a face with this head. */
function sculpt(head: Head, face: Look['face'], a: number, y: number): V3 {
	const at = (k: 1 | 2 | 3): number =>
		curve(
			SKULL.map((r) => [r[0], r[k]] as const),
			y
		);
	const front = Math.abs(a) < Math.PI / 2;
	// Metres across, as the painter measures them.
	const x = (front ? Math.sin(a) : Math.sign(a)) * 0.082;
	let [out, forward, aside] = [0, 0, 0];
	if (front) {
		const old = face.age;
		out += head.brow * swell(x, y, 0.028, 1.639, 0.026, 0.0085);
		out -= (head.socket + 0.0015 * old) * swell(x, y, 0.033, 1.6195, 0.017, 0.0115);
		out += head.bone * swell(x, y, 0.051, 1.594, 0.019, 0.015);
		out -= (head.hollow + 0.003 * old) * swell(x, y, 0.05, 1.556, 0.017, 0.017);
		out += (head.lips - 0.002 * old) * swell(x, y, 0, 1.55, 0.022, 0.0055);
		out += head.lips * swell(x, y, 0, 1.5355, 0.018, 0.0055);
		out -= 0.003 * swell(x, y, 0, 1.5235, 0.02, 0.005);
		forward += (0.006 + head.point) * swell(x, y, 0, 1.508, head.square, 0.012);
		// A smile pushes the cheeks up and out.
		out += 0.004 * (face.smile ?? 0.6) * swell(x, y, 0.041, 1.574, 0.014, 0.012);
		const size = face.nose ?? 1;
		const hook = head.hook + (face.hook ?? 0);
		const profile = curve(
			[
				[1.5595, 0],
				[1.5645, 0.42 * head.nose * size],
				[1.5765, head.nose * size],
				[1.588, 0.7 * head.nose * size + 0.6 * hook],
				[1.602, 0.4 * head.nose + 0.4 * head.bridge + hook],
				[1.6235, head.bridge],
				[1.637, 0.6 * head.bridge],
				[1.655, 0]
			],
			y
		);
		const wing = curve(
			[
				[1.5645, head.wing],
				[1.5765, 0.82 * head.wing],
				[1.602, 0.011],
				[1.65, 0.011]
			],
			y
		);
		const ridge = Math.exp(-((x / wing) ** 2));
		forward += profile * ridge;
		// A nose that was broken once.
		aside = (face.bend ?? 0) * ridge * swell(0, y, 0, 1.597, 1, 0.014);
	}
	if (face.beard === 'full' && front) {
		out += 0.007 * smooth(1.565, 1.545, y) * smooth(0.075, 0.05, Math.abs(x));
		forward += 0.01 * smooth(1.535, 1.51, y) * smooth(0.05, 0.02, Math.abs(x));
	}
	const wide = curve(
		[
			[1.5, head.jaw],
			[1.546, head.jaw],
			[1.601, head.cheek],
			[1.66, head.crown]
		],
		y
	);
	return [
		(at(1) + out) * Math.sin(a) * wide + aside,
		y < 1.6 ? 1.6 - (1.6 - y) * head.chin - (face.beard === 'full' && y < 1.53 ? 0.008 : 0) : y,
		at(3) + (at(2) + out) * Math.cos(a) + forward
	];
}
export const headOf = ({ face, seed }: Look): number => (face.shape ?? seed) % HEADS.length;

const TAU = Math.PI * 2;
const mix = (a: number, b: number, t: number): number => a + (b - a) * t;
const part1 = (x: number): number => x - Math.floor(x);
const clamp01 = (t: number): number => Math.min(1, Math.max(0, t));
const smooth = (a: number, b: number, x: number): number => {
	const t = clamp01((x - a) / (b - a));
	return t * t * (3 - 2 * t);
};
/** `y` to value, straight between the given points (sorted upwards by y). */
function curve(points: readonly (readonly [number, number])[], y: number): number {
	if (y <= points[0][0]) return points[0][1];
	for (let i = 1; i < points.length; i++)
		if (y <= points[i][0])
			return mix(
				points[i - 1][1],
				points[i][1],
				(y - points[i - 1][0]) / (points[i][0] - points[i - 1][0])
			);
	return points[points.length - 1][1];
}

/** The rest pose's heights on the 1.735 m figure (m). */
const Y = { ankle: 0.085, knee: 0.475, hip: 0.9, wrist: 0.88, elbow: 1.135 };
const REST_HEIGHT = 1.735;
const HIP_X = 0.086;
/** The trunk and the arm shade as one slope over the shoulder, which hides where they meet. */
const SLOPE: V3 = [0.5, 0.82, 0.25];

type Point = { p: V3; w: Weights };

const torsoWeights = (y: number): Weights => {
	const t = smooth(0.98, 1.2, y);
	return t <= 0 ? { hips: 1 } : t >= 1 ? { chest: 1 } : { hips: 1 - t, chest: t };
};
/** How much of a point at height y goes with the thigh, and not the hips. */
const legShare = (y: number): number => 1 - smooth(0.79, 0.95, y);
/** Cloth hanging from the hips: it goes with whichever leg is under it. */
function clothWeights(x: number, y: number): Weights {
	const down = legShare(y);
	const left = smooth(-0.15, 0.15, x);
	const shin = smooth(0.55, 0.38, y);
	const thigh = down * (1 - shin);
	const chest = smooth(0.98, 1.2, y);
	return {
		chest,
		hips: (1 - down) * (1 - chest),
		thighL: thigh * left,
		thighR: thigh * (1 - left),
		shinL: down * shin * left,
		shinR: down * shin * (1 - left)
	};
}

type Oval = { rx: number; rz: number; z: number };

/** The body's half width and depth at height y, hips to neck, and how far forward its middle is. */
function trunk(b: Build, y: number): Oval {
	const belly = mix(b.waist, b.chest, 0.55);
	const seat = mix(b.waist, b.hips, 0.6);
	return {
		rx: curve(
			[
				[0.82, 0.156 * b.hips],
				[0.88, 0.166 * b.hips],
				[0.94, 0.163 * b.hips],
				[1.0, 0.144 * seat],
				[1.07, 0.129 * b.waist],
				[1.16, 0.137 * belly],
				[1.25, 0.153 * b.chest],
				[1.32, 0.163 * b.chest],
				[1.375, 0.166 * b.shoulders],
				[1.412, 0.134 * b.shoulders],
				[1.437, 0.09 * b.shoulders],
				[1.46, 0.058],
				[1.53, 0.05]
			],
			y
		),
		rz: curve(
			[
				[0.82, 0.092 * b.hips],
				[0.88, 0.107 * b.hips],
				[0.94, 0.108 * b.hips],
				[1.0, 0.1 * seat],
				[1.07, 0.095 * b.waist],
				[1.16, 0.101 * belly],
				[1.25, 0.113 * b.chest],
				[1.32, 0.111 * b.chest],
				[1.375, 0.092],
				[1.415, 0.073],
				[1.437, 0.063],
				[1.46, 0.056],
				[1.53, 0.052]
			],
			y
		),
		z: curve(
			[
				[0.82, -0.012],
				[0.94, -0.008],
				[1.07, 0.004],
				[1.28, 0.008],
				[1.42, -0.012],
				[1.475, -0.006],
				[1.53, 0.004]
			],
			y
		)
	};
}

/** A coat over it: straight down from the chest to the hips, whatever the waist does. */
function shell(b: Build, y: number): Oval {
	const under = trunk(b, y);
	const [top, low] = [trunk(b, 1.27), trunk(b, 0.9)];
	const t = clamp01((1.27 - y) / 0.37);
	const ease = 0.007 + 0.009 * smooth(1.36, 1.1, y) + 0.008 * smooth(0.98, 0.86, y);
	const straight = y < 1.27;
	return {
		rx: Math.max(under.rx, straight ? mix(top.rx * 0.98, low.rx, t) : 0) + ease,
		rz:
			Math.max(under.rz, straight ? mix(top.rz, low.rz, t) : 0) *
				(1 + 0.07 * smooth(1.05, 0.95, y)) +
			ease,
		z: straight ? mix(top.z, low.z, t) : under.z
	};
}

const bustAt = (b: Build, y: number): number => b.bust * clamp01(1 - Math.abs(y - 1.265) / 0.09);
const armX = (b: Build): number => 0.163 * b.shoulders + 0.002;

type Pulls = { starts: Uint32Array; bones: Uint8Array; weights: Float32Array };

/** Points and triangles, with a place in the texture for each point. */
class Skin {
	readonly points: number[] = [];
	readonly uvs: number[] = [];
	readonly normals: number[] = [];
	readonly index: number[] = [];
	readonly weights: Weights[] = [];

	/**
	 * A sheet of points: rows going up, columns from the back round by the person's right, the front and the left to the
	 * back again (or as `v` and `across` say). `flip` turns the faces over, for the mirrored limbs.
	 */
	sheet(
		part: Part,
		rows: Point[][],
		at: number[],
		flip = false,
		across = (i: number, n: number): number => i / n,
		/** The share of the part's rectangle it uses, side to side. */
		share: readonly [number, number] = [0, 1]
	): void {
		const [x0, y0, w, h] = RECTS[part];
		const [low, high] = SPANS[part];
		const first = this.weights.length;
		const n = rows[0].length;
		rows.forEach((row, j) =>
			row.forEach(({ p, w: weights }, i) => {
				this.points.push(...p);
				this.uvs.push(
					(x0 + 0.5 + mix(...share, across(i, n - 1)) * (w - 1)) / TEXTURE_SIZE,
					(y0 + 0.5 + (1 - clamp01((at[j] - low) / (high - low))) * (h - 1)) / TEXTURE_SIZE
				);
				this.weights.push(weights);
			})
		);
		const start = this.index.length;
		for (let j = 0; j + 1 < rows.length; j++)
			for (let i = 0; i + 1 < n; i++) {
				const [a, b, c, d] = [
					first + j * n + i,
					first + j * n + i + 1,
					first + (j + 1) * n + i + 1,
					first + (j + 1) * n + i
				];
				const tris = (i + j) % 2 ? [a, b, c, a, c, d] : [a, b, d, b, c, d];
				for (let k = 0; k < 6; k += 3) {
					const [q, r, s] = tris.slice(k, k + 3);
					if (this.same(q, r) || this.same(r, s) || this.same(q, s)) continue;
					this.index.push(q, flip ? s : r, flip ? r : s);
				}
			}
		this.shade(first, start);
	}

	/** Shade everything past the collarbone, from `from` on, as one slope over the shoulder. */
	slope(from: number): void {
		for (let i = from; i < this.weights.length; i++) {
			const [x, y] = [this.points[i * 3], this.points[i * 3 + 1]];
			const t = smooth(1.3, 1.39, y) * smooth(0.07, 0.125, Math.abs(x));
			if (!t) continue;
			const old = this.normals.slice(i * 3, i * 3 + 3);
			const n = [Math.sign(x) * SLOPE[0], SLOPE[1], SLOPE[2] * Math.sign(old[2])];
			const m = [0, 1, 2].map((q) => mix(old[q], n[q], t));
			const l = Math.hypot(...m) || 1;
			this.normals.splice(i * 3, 3, m[0] / l, m[1] / l, m[2] / l);
		}
	}

	/** Join the shading where the two legs meet down the middle. */
	soften(from: number): void {
		for (let i = from; i < this.weights.length; i++) {
			if (Math.abs(this.points[i * 3]) > 0.003) continue;
			const [y, z] = [this.normals[i * 3 + 1], this.normals[i * 3 + 2]];
			const l = Math.hypot(y, z) || 1;
			this.normals.splice(i * 3, 3, 0, y / l, z / l);
		}
	}

	private same(a: number, b: number): boolean {
		const p = this.points;
		return (
			Math.hypot(p[a * 3] - p[b * 3], p[a * 3 + 1] - p[b * 3 + 1], p[a * 3 + 2] - p[b * 3 + 2]) <
			1e-5
		);
	}

	/** Soft shading over one sheet, joined up where its two edges meet. */
	private shade(first: number, start: number): void {
		const p = this.points;
		const sums = new Map<string, V3>();
		const key = (i: number): string =>
			`${p[i * 3].toFixed(4)},${p[i * 3 + 1].toFixed(4)},${p[i * 3 + 2].toFixed(4)}`;
		for (let k = start; k < this.index.length; k += 3) {
			const [a, b, c] = [this.index[k], this.index[k + 1], this.index[k + 2]];
			const u = [0, 1, 2].map((q) => p[b * 3 + q] - p[a * 3 + q]);
			const v = [0, 1, 2].map((q) => p[c * 3 + q] - p[a * 3 + q]);
			const n: V3 = [
				u[1] * v[2] - u[2] * v[1],
				u[2] * v[0] - u[0] * v[2],
				u[0] * v[1] - u[1] * v[0]
			];
			for (const i of [a, b, c]) {
				const sum = sums.get(key(i)) ?? [0, 0, 0];
				for (let q = 0; q < 3; q++) sum[q] += n[q];
				sums.set(key(i), sum);
			}
		}
		for (let i = first; i < this.weights.length; i++) {
			const n = sums.get(key(i)) ?? [0, 1, 0];
			const l = Math.hypot(...n);
			// Where cloth folds flat back on itself (the tips of a bow) its two sides cancel out.
			if (l < 1e-9) this.normals.push(0, 1, 0);
			else this.normals.push(n[0] / l, n[1] / l, n[2] / l);
		}
	}
}

/** One level row of `n` + 1 points from the back round by the right (-x) and the front (+z). */
function round(
	n: number,
	c: V3,
	rx: number,
	rz: number,
	w: Weights | ((x: number, y: number) => Weights),
	square = 1
): Point[] {
	return Array.from({ length: n + 1 }, (_, i) => {
		const a = (i / n - 0.5) * TAU;
		const pow = (v: number): number =>
			Math.abs(v) < 1e-9 ? 0 : Math.sign(v) * Math.abs(v) ** square;
		const x = c[0] + rx * pow(Math.sin(a));
		return {
			p: [x, c[1], c[2] + rz * pow(Math.cos(a))],
			w: typeof w === 'function' ? w(x, c[1]) : w
		};
	});
}

export type Body = {
	kind: BodyKind;
	index: Uint16Array;
	uvs: Float32Array;
	rest: Float32Array;
	normals: Float32Array;
	weights: Weights[];
	joints: Record<Bone, THREE.Vector3>;
	/** The outer layers: which triangles each one is. */
	layers: { name: Layer; part: Part; start: number; count: number; from: number; to: number }[];
	/** How many points and indices are the body itself, before the outer layers, and which are the trunk's and legs'. */
	solid: {
		points: number;
		index: number;
		trunk: number;
		legs: [number, number][];
		skull: [number, number];
	};
};

const made = new Map<BodyKind, Body>();

/** One of the four bodies (made once, then shared). */
export function bodyOf(kind: BodyKind): Body {
	const known = made.get(kind);
	if (known) return known;
	const b = BODIES[kind];
	const s = new Skin();

	// ---- neck to waist; the trousers come up over its foot
	const bump = (row: Point[], y: number, z: number, more = 0): Point[] => {
		const push = bustAt(b, y) + more;
		for (const q of row)
			if (q.p[2] > z + 0.03) q.p[2] += push * (Math.abs(q.p[0]) > 0.02 ? 1 : 0.72);
		return row;
	};
	const levels = [0.985, 1.045, 1.1, 1.18, 1.265, 1.33, 1.38, 1.415, 1.437, 1.46, 1.53];
	s.sheet(
		'torso',
		levels.map((y) => {
			const t = trunk(b, y);
			const tuck = y < 1.03 ? 0.012 : 0;
			const w: Weights =
				y > 1.5 ? { head: 1 } : y > 1.45 ? { chest: 0.6, head: 0.4 } : torsoWeights(y);
			return bump(round(12, [0, y, t.z], t.rx - tuck, t.rz - tuck, w, 0.94), y, t.z);
		}),
		levels
	);
	s.slope(0);
	const trunkEnd = s.index.length;

	// ---- head: a plain one, until shapeHead() gives it somebody's face
	/** Where on the head's texture an angle falls: headTurn backwards. */
	const unturn = (a: number): number => {
		let [low, high] = [-1, 1];
		for (let k = 0; k < 30; k++) {
			const t = (low + high) / 2;
			if (headTurn(t) < a) low = t;
			else high = t;
		}
		return (low + high + 2) / 4;
	};
	const spread = HEAD_TURNS.map(unturn);
	const skullFrom = s.weights.length;
	const plain: Look['face'] = { age: 0 };
	s.sheet(
		'head',
		HEAD_YS.map((y) =>
			HEAD_TURNS.map((a): Point => ({ p: sculpt(HEADS[0], plain, a, y), w: { head: 1 } }))
		),
		HEAD_YS,
		false,
		(i) => spread[i]
	);
	const skull: [number, number] = [skullFrom, s.weights.length];
	// Ears: a small fold each, painted with what the head has there.
	for (const side of [1, -1]) {
		const rows = [1.576, 1.603, 1.634];
		const folds = [82, 104, 113].map((d) => (d * side * Math.PI) / 180);
		if (side < 0) folds.reverse();
		s.sheet(
			'head',
			rows.map((y, j) =>
				folds.map((a): Point => {
					const lifted = Math.abs(Math.abs(a) - 1.815) < 0.01 ? [0.008, 0.019, 0.017][j] : 0;
					return {
						p: [(0.0765 + lifted) * Math.sin(a), y, 0.003 + 0.0875 * Math.cos(a)],
						w: { head: 1 }
					};
				})
			),
			rows,
			false,
			(i) => unturn(folds[i])
		);
	}

	// ---- limbs: the left one, then its mirror
	const X = armX(b);
	const looseLegs: (() => void)[] = [];
	const legRuns: [number, number][] = [];
	for (const side of [1, -1] as const) {
		const bones = (
			side > 0
				? ['armL', 'foreL', 'handL', 'thighL', 'shinL', 'footL', 'gripL']
				: ['armR', 'foreR', 'handR', 'thighR', 'shinR', 'footR', 'gripR']
		) as Bone[];
		const [arm, fore, hand, thigh, shin, foot, grip] = bones;
		const flip = side < 0;
		const mirror = (rows: Point[][]): Point[][] =>
			flip ? rows.map((row) => row.map(({ p, w }) => ({ p: [-p[0], p[1], p[2]], w }))) : rows;

		const legR = [
			[0.07, 0.042],
			[0.13, 0.045],
			[0.27, 0.057],
			[0.36, 0.061],
			[0.43, 0.056],
			[0.53, 0.061],
			[0.7, 0.077],
			[0.8, 0.083]
		] as const;
		/** Trousers: two tubes that spread into the hips, meeting down the middle from the crotch to the waistband. */
		const legRow = (y: number, ease: number): Point[] => {
			const r = b.limbs * curve(legR, y) + ease;
			const middle: V3 = [
				mix(HIP_X, HIP_X - 0.012, smooth(0.8, 0.1, y)),
				y,
				curve(
					[
						[0.07, -0.014],
						[0.3, -0.014],
						[0.5, 0.004],
						[0.8, 0]
					],
					y
				)
			];
			const hips = trunk(b, Math.max(y, 0.82));
			const join = smooth(0.74, 0.845, y);
			const share = legShare(y);
			const foot1 = smooth(0.13, 0.07, y);
			const k = smooth(0.42, 0.53, y);
			// Where each column of the tube goes on the hips, in degrees round from the front.
			const goes = [142, 180, NaN, 0, 38, 64, 90, 116, 142];
			return round(8, middle, r, r * 1.06, {}).map(({ p }, i): Point => {
				const g = (goes[i] * Math.PI) / 180;
				const on: V3 = Number.isNaN(g)
					? [0, y, 0]
					: [
							(hips.rx + 0.005 + ease) * Math.sin(g),
							y,
							hips.z + (hips.rz + 0.005 + ease) * Math.cos(g) * (Math.cos(g) < 0 ? 1.07 : 1)
						];
				// Between the legs the cloth stays with the hips, or the two would part up to the belt.
				const own = share * (1 - join * smooth(0.055, 0.01, Math.abs(on[0])));
				const w: Weights =
					y > 0.75
						? { chest: smooth(0.98, 1.2, y), hips: 1 - own, [thigh]: own }
						: foot1 > 0
							? { [shin]: 1 - foot1, [foot]: foot1 }
							: { [thigh]: k, [shin]: 1 - k };
				return { p: [mix(p[0], on[0], join), y, mix(p[2], on[2], join)], w };
			});
		};
		const legYs = [0.07, 0.13, 0.32, 0.43, 0.475, 0.53, 0.68, 0.79, 0.85, 0.92, 0.985, 1.04];
		const [legFrom, legIndex] = [s.weights.length, s.index.length];
		s.sheet('leg', mirror(legYs.map((y) => legRow(y, 0))), legYs, flip);
		s.soften(legFrom);
		legRuns.push([legIndex, s.index.length]);
		looseLegs.push(() => {
			const ys = [0.15, 0.45, 0.62, 0.76, 0.85];
			layer(
				'wide',
				'leg',
				mirror(
					ys.map((y) =>
						legRow(
							y,
							curve(
								[
									[0.15, 0.04],
									[0.62, 0.018],
									[0.85, 0.003]
								],
								y
							)
						)
					)
				),
				ys,
				flip
			);
		});

		const slices: [number, number, number][] = [
			[-0.074, 0, 0],
			[-0.072, 0.022, 0.04],
			[-0.052, 0.036, 0.082],
			[0.02, 0.04, 0.094],
			[0.085, 0.047, 0.058],
			[0.155, 0.044, 0.042],
			[0.182, 0.031, 0.026],
			[0.187, 0, 0]
		];
		const across = [0, 0.14, 0.35, 0.5, 0.65, 0.86, 1];
		// Rows here run heel to toe, so the texture is turned: u along the foot, v over it.
		const footRows = across.map((v) =>
			slices.map(([z, half, top]): Point => {
				const t = (v - 0.5) * 2;
				const x =
					Math.abs(t) > 0.9
						? Math.sign(t) * half
						: Math.sign(t) * half * Math.min(1, Math.abs(t) * 1.28);
				return {
					p: [HIP_X - 0.012 + x, Math.abs(t) > 0.9 ? 0 : top * (1 - 0.72 * Math.abs(t) ** 2.4), z],
					w: { [foot]: 1 }
				};
			})
		);
		s.sheet('foot', mirror(footRows), across, flip, (i) => (slices[i][0] + 0.074) / 0.261);

		// The shoulder slopes out of the neck and rounds over; most of its cap is inside the trunk.
		const arms: [y: number, r: number, inward: number][] = [
			[0.885, 0.027, 0],
			[0.97, 0.034, 0],
			[1.08, 0.04, 0],
			[1.135, 0.039, 0],
			[1.19, 0.043, 0],
			[1.3, 0.047, 0.001],
			[1.35, 0.042, 0.009],
			[1.385, 0.03, 0.022],
			[1.402, 0.004, 0.042]
		];
		const armFrom = s.weights.length;
		s.sheet(
			'arm',
			mirror(
				arms.map(([y, radius, inward]) => {
					const e = smooth(1.08, 1.19, y);
					const up = smooth(1.27, 1.39, y) * 0.78;
					const w: Weights = up > 0 ? { chest: up, [arm]: 1 - up } : { [arm]: e, [fore]: 1 - e };
					const r = b.limbs * radius;
					return round(7, [X - inward, y, -0.008], r, r * 1.08, w);
				})
			),
			arms.map(([y]) => y),
			flip
		);
		s.slope(armFrom);

		// A relaxed hand: the palm faces the leg, the fingers curl towards it, the first a little less.
		const fingers: [y: number, thick: number, wide: number, inward: number, z: number][] = [
			[0.712, 0.004, 0.014, 0.036, 0.0],
			[0.722, 0.0095, 0.027, 0.03, 0.0],
			[0.752, 0.0115, 0.033, 0.014, 0.001],
			[0.787, 0.0135, 0.037, 0.002, 0.002],
			[0.835, 0.0155, 0.035, 0, 0.002],
			[0.89, 0.024, 0.027, 0, -0.007]
		];
		s.sheet(
			'hand',
			mirror(
				fingers.map(([y, thick, wide, inward, z]) =>
					round(
						6,
						[X - inward, y, z],
						thick * b.limbs * 1.1,
						wide * b.limbs * 1.1,
						y < 0.76 ? { [grip]: 1 } : y < 0.8 ? { [grip]: 0.5, [hand]: 0.5 } : { [hand]: 1 },
						0.8
					)
				)
			),
			fingers.map(([y]) => y),
			flip
		);
		const thumb: [y: number, r: number, inward: number, z: number][] = [
			[0.752, 0.004, 0.022, 0.05],
			[0.768, 0.0105, 0.017, 0.049],
			[0.805, 0.0125, 0.008, 0.038],
			[0.845, 0.012, 0.004, 0.02]
		];
		s.sheet(
			'hand',
			mirror(
				thumb.map(([y, r, inward, z], j) =>
					round(
						4,
						[X - inward, y, z],
						r * b.limbs,
						r * b.limbs,
						j < 2 ? { [grip]: 0.45, [hand]: 0.55 } : { [hand]: 1 }
					)
				)
			),
			// Plain skin, off the painted fingers.
			thumb.map((_, j) => 0.8 + j * 0.02),
			flip
		);
	}
	const solid = {
		points: s.weights.length,
		index: s.index.length,
		trunk: trunkEnd,
		legs: legRuns,
		skull
	};
	const layers: Body['layers'] = [];
	function layer(name: Layer, ...sheet: Parameters<Skin['sheet']>): void {
		const [start, from] = [s.index.length, s.weights.length];
		s.sheet(...sheet);
		layers.push({
			name,
			part: sheet[0],
			start,
			count: s.index.length - start,
			from,
			to: s.weights.length
		});
	}

	// ---- the layers the texture cuts to shape
	looseLegs.forEach((add) => add());
	const coatYs = [0.8, 0.88, 0.96, 1.07, 1.18, 1.265, 1.33, 1.38, 1.412, 1.437, 1.456];
	const coatFrom = s.weights.length;
	layer(
		'coat',
		'coat',
		coatYs.map((y) => {
			const t = shell(b, y);
			return bump(round(14, [0, y, t.z], t.rx, t.rz, clothWeights, 0.94), y, t.z);
		}),
		coatYs
	);
	s.slope(coatFrom);
	const skirtYs = [0.09, 0.35, 0.58, 0.78, 0.92, 1.04];
	layer(
		'skirt',
		'skirt',
		skirtYs.map((y) => {
			const t = flare(b, y);
			return round(14, [0, y, t.z], t.rx, t.rz, clothWeights);
		}),
		skirtYs
	);

	// Things round the neck go up and over: outside foot, top, inside.
	const neck: Weights = { chest: 0.9, head: 0.1 };
	const stand = [
		[1.418, 0.108, 0.09],
		[1.497, 0.094, 0.095],
		[1.5, 0.084, 0.085],
		[1.43, 0.072, 0.07]
	];
	layer(
		'stand',
		'collar',
		stand.map(([y, rx, rz]) =>
			round(12, [0, y, -0.004], rx, rz, neck).map((q) => ({
				...q,
				// Higher behind than in front.
				p: [q.p[0], q.p[1] - (y > 1.45 ? 0.16 * Math.max(0, q.p[2]) : 0), q.p[2]] as V3
			}))
		),
		[0, 0.5, 0.56, 1]
	);
	const roll = [
		[1.41, 0.1, 0.075, -0.075, 0.045],
		[1.437, 0.122, 0.098, -0.03, 0.05],
		[1.474, 0.105, 0.09, 0.012, 0.03],
		[1.462, 0.072, 0.066, 0, 0]
	];
	layer(
		'hood',
		'collar',
		roll.map(([y, rx, rz, drop, out]) =>
			round(12, [0, y, -0.004], rx, rz, neck).map((q, i) => {
				const behind = (1 - Math.cos((i / 12 - 0.5) * TAU)) / 2;
				return {
					...q,
					p: [
						q.p[0],
						q.p[1] + drop * behind ** 2 - 0.018 * (1 - behind),
						q.p[2] - out * behind ** 2
					] as V3
				};
			})
		),
		[0, 0.35, 0.68, 1]
	);

	// ---- hair and hats
	const onHead: Weights = { head: 1 };
	const hairYs = [1.46, 1.53, 1.6, 1.66, 1.715, 1.747, 1.757];
	layer(
		'hair',
		'hair',
		hairYs.map((y) => {
			const r = curve(
				[
					[1.46, 0.68],
					[1.53, 0.88],
					[1.59, 1.01],
					[1.66, 1],
					[1.71, 0.89],
					[1.747, 0.58],
					[1.757, 0]
				],
				y
			);
			// The crown sits back and to one side.
			const up = smooth(1.66, 1.75, y);
			return round(
				12,
				[0.008 * up, y + 0.006 * up, -0.007 - 0.008 * up],
				0.0965 * r,
				0.111 * r,
				onHead,
				0.95
			);
		}),
		hairYs
	);
	const puffs: [y: number, r: number, at: number][] = [
		[1.51, 0.088, 1.5],
		[1.56, 0.112, 1.56],
		[1.62, 0.122, 1.625],
		[1.685, 0.125, 1.69],
		[1.74, 0.108, 1.715],
		[1.782, 0.068, 1.745],
		[1.796, 0, 1.765]
	];
	layer(
		'puff',
		'hair',
		puffs.map(([y, r], j) =>
			round(12, [0, y, -0.02], r, r * 1.02, onHead).map((q, i) => {
				// Round clumps, one out and one in, no two alike.
				const own = part1(Math.sin((i % 12) * 12.9 + j * 78.2) * 43758.5) - 0.5;
				const lump = 1 + (j > 4 ? 0.05 : 0.1) * ((i + j) % 2 ? 1 : -1) + 0.13 * own;
				return { ...q, p: [q.p[0] * lump, q.p[1], -0.02 + (q.p[2] + 0.02) * lump] as V3 };
			})
		),
		puffs.map(([, , at]) => at)
	);
	/** A pointed clump of hair or cloth: a small base on the head at `at`, running out to `tip`. */
	const clump = (
		name: Layer,
		at: V3,
		tip: V3,
		wide: number,
		uv: V3 = [0.4, 1.722, 1.708]
	): void => {
		const [from, to] = [new THREE.Vector3(...at), new THREE.Vector3(...tip)];
		const run = to.clone().sub(from).normalize();
		const out = new THREE.Vector3(at[0], 0.25 * (at[1] - 1.62), at[2] + 0.008).normalize();
		const side = run.clone().cross(out).normalize();
		const base = [-1, 0, 1].map((k) =>
			from
				.clone()
				.addScaledVector(side, k * wide)
				.addScaledVector(out, k ? -0.012 : 0.012)
				.toArray()
		) as V3[];
		layer(
			name,
			'hair',
			[base.map((p) => ({ p, w: onHead })), base.map(() => ({ p: tip, w: onHead }))],
			[uv[1], uv[2]],
			false,
			(i) => uv[0] + 0.05 * i
		);
	};
	/** A place on the head: degrees round from the front, height, how far off the skull. */
	const onSkull = (turn: number, y: number, off = 0): V3 => {
		const a = (turn * Math.PI) / 180;
		const r = curve(
			[
				[1.5, 0.8],
				[1.6, 1.01],
				[1.66, 1],
				[1.71, 0.88],
				[1.75, 0.52]
			],
			y
		);
		return [(0.0965 * r + off) * Math.sin(a), y, -0.007 + (0.111 * r + off) * Math.cos(a)];
	};
	// Short hair swept over to one side from a parting.
	for (const [turn, y, to, up, off] of [
		[-10, 1.722, -44, 1.7, 0.013],
		[14, 1.73, -14, 1.716, 0.017],
		[36, 1.722, 12, 1.704, 0.014],
		[-52, 1.7, -82, 1.67, 0.012],
		[60, 1.71, 84, 1.672, 0.012],
		[150, 1.63, 158, 1.56, 0.012],
		[-150, 1.63, -160, 1.56, 0.012]
	])
		clump('quiff', onSkull(turn, y, -0.004), onSkull(to, up, off), 0.024);
	// The ends of a bob flick out.
	for (const turn of [68, 98, 130, 165, -160, -128, -98, -68])
		clump(
			'tips',
			onSkull(turn, 1.565, -0.004),
			onSkull(turn + (turn > 0 ? 7 : -7), 1.512 + 0.006 * (turn % 3), 0.026),
			0.022,
			[0.4, 1.6, 1.56]
		);
	// A headwrap ends in a rolled knot, a little off the middle.
	layer(
		'knot',
		'hair',
		[
			[0.062, 0.03],
			[0.092, 0.036],
			[0.112, 0.024],
			[0.118, 0.002]
		].map(([z, r]) =>
			Array.from({ length: 7 }, (_, i): Point => {
				const a = (-i / 7) * TAU;
				const y = 1.716 + 0.42 * (z - 0.062);
				return { p: [0.022 + Math.cos(a) * r * 1.25, y + Math.sin(a) * r * 0.85, z], w: onHead };
			})
		),
		[1.69, 1.71, 1.725, 1.74],
		true
	);
	// Locs: separate ropes of uneven length from the crown and the sides.
	for (const [turn, from, low, off] of [
		[52, 1.68, 1.44, 0.012],
		[-62, 1.68, 1.385, 0.012],
		[74, 1.66, 1.33, 0.012],
		[96, 1.6, 1.27, 0.014],
		[158, 1.6, 1.28, 0.034],
		[-172, 1.6, 1.2, 0.04],
		[-108, 1.6, 1.22, 0.014],
		[-86, 1.66, 1.35, 0.012]
	]) {
		const a = (turn * Math.PI) / 180;
		const behind = Math.max(0, -Math.cos(a));
		const rows = [from, 1.46, low + 0.02, low].map((y, j) => {
			const reach =
				[from > 1.65 ? 0.082 : 0.07, 0.094, 0.1 + 0.055 * behind, 0.1 + 0.055 * behind][j] +
				(j ? off : 0);
			const head = smooth(1.36, 1.54, y);
			const r = [0.002, 0.0165, 0.0125, 0.001][j];
			return round(
				4,
				[reach * Math.sin(a) * 0.98, y, -0.01 + (reach + 0.012) * Math.cos(a)],
				r,
				r,
				{ head, chest: 1 - head }
			);
		});
		layer('locs', 'back', rows, [1.6, 1.46, 1.3, 1.24], true, (i, n) => 0.2 + (0.6 * i) / n);
	}
	const backYs = [1.2, 1.31, 1.42, 1.53, 1.64];
	layer(
		'back',
		'back',
		backYs.map((y) =>
			Array.from({ length: 6 }, (_, i): Point => {
				const t = (i / 5) * 2 - 1;
				const wide = curve(
					[
						[1.2, 0.098],
						[1.42, 0.105],
						[1.53, 0.098],
						[1.64, 0.085]
					],
					y
				);
				const behind = curve(
					[
						[1.2, 0.158],
						[1.31, 0.156],
						[1.42, 0.138],
						[1.53, 0.126],
						[1.64, 0.113]
					],
					y
				);
				const k = smooth(1.36, 1.54, y);
				return { p: [-t * wide, y, -behind * (1 - 0.32 * t * t)], w: { head: k, chest: 1 - k } };
			})
		),
		backYs,
		true
	);
	const bunRows = [0, 0.25, 0.6, 0.88, 1];
	layer(
		'bun',
		'bun',
		bunRows.map((v) => {
			// A knot low on the back of the head, clear of any hat.
			const r = Math.sqrt(Math.max(0, 1 - (v * 2 - 1) ** 2));
			return round(7, [0, 0, 0], 0.046 * r, 0.046 * r, onHead).map(({ p, w }) => ({
				p: [p[0], 1.612 + p[2] * 0.95 + v * 0.02, -0.098 - v * 0.07] as V3,
				w
			}));
		}),
		bunRows,
		true
	);
	const cap: [v: number, y: number, r: number, tip: number][] = [
		[0, 1.676, 0.099, 0],
		[0.34, 1.708, 0.098, 0],
		[0.62, 1.752, 0.126, 0.018],
		[0.78, 1.764, 0.112, 0.016],
		[1, 1.762, 0, 0.004]
	];
	layer(
		'captain',
		'hat',
		cap.map(([, y, r, tip]) =>
			round(12, [0, y, -0.008], r, r * 1.13, onHead).map((q) => ({
				...q,
				p: [q.p[0], q.p[1] + (tip * (q.p[2] + 0.02)) / 0.11 + 0.12 * (q.p[2] + 0.008), q.p[2]] as V3
			}))
		),
		cap.map(([v]) => v)
	);
	layer(
		'brim',
		'brim',
		[
			round(12, [0, 1.69, -0.008], 0.088, 0.103, onHead),
			round(12, [0, 1.684, -0.008], 0.14, 0.155, onHead),
			round(12, [0, 1.672, -0.008], 0.188, 0.2, onHead)
		],
		[0, 0.55, 1]
	);
	// A peak has a top, a lip and an underside.
	const peak = [
		[0, 1.692, 0],
		[1, 1.694, 0.6],
		[1, 1.685, 0.68],
		[0, 1.684, 1]
	];
	layer(
		'peak',
		'brim',
		peak.map(([out, y]) =>
			Array.from({ length: 7 }, (_, i): Point => {
				const a = ((i / 6 - 0.5) * 138 * Math.PI) / 180;
				const reach = 0.072 * out * Math.cos(a * 1.05) ** 0.7;
				return {
					p: [
						0.094 * Math.sin(a),
						y - 0.012 * out * Math.abs(Math.sin(a)) - 0.01 * out,
						-0.008 + 0.109 * Math.cos(a) + reach
					],
					w: onHead
				};
			})
		),
		peak.map(([, , v]) => v),
		true
	);

	const v = (x: number, y: number, z = 0): THREE.Vector3 => new THREE.Vector3(x, y, z);
	const body: Body = {
		kind,
		index: Uint16Array.from(s.index),
		uvs: Float32Array.from(s.uvs),
		rest: Float32Array.from(s.points),
		normals: Float32Array.from(s.normals),
		weights: s.weights,
		layers,
		solid,
		joints: {
			hips: v(0, 0.93),
			chest: v(0, 1.08),
			head: v(0, 1.48, -0.004),
			armL: v(X - 0.014, 1.352, -0.008),
			foreL: v(X, Y.elbow, -0.008),
			handL: v(X, Y.wrist, -0.006),
			armR: v(0.014 - X, 1.352, -0.008),
			foreR: v(-X, Y.elbow, -0.008),
			handR: v(-X, Y.wrist, -0.006),
			thighL: v(HIP_X, Y.hip),
			shinL: v(HIP_X - 0.006, Y.knee),
			footL: v(HIP_X - 0.012, Y.ankle, -0.012),
			thighR: v(-HIP_X, Y.hip),
			shinR: v(0.006 - HIP_X, Y.knee),
			footR: v(0.012 - HIP_X, Y.ankle, -0.012),
			held: v(-X, 0.79),
			gripL: v(X - 0.004, 0.787, 0.002),
			gripR: v(0.004 - X, 0.787, 0.002),
			hung: v(X - 0.012, 0.782, 0.004)
		}
	};
	made.set(kind, body);
	return body;
}

function packPulls(all: Weights[]): Pulls {
	const starts = [0];
	const bones: number[] = [];
	const weights: number[] = [];
	for (const w of all) {
		const used = BONES.filter((bone) => w[bone]);
		const total = used.reduce((sum, bone) => sum + w[bone]!, 0);
		for (const bone of used) {
			bones.push(BONES.indexOf(bone));
			weights.push(w[bone]! / total);
		}
		starts.push(bones.length);
	}
	return {
		starts: Uint32Array.from(starts),
		bones: Uint8Array.from(bones),
		weights: Float32Array.from(weights)
	};
}

// ------------------------------------------------------------------ things they carry

/** Build a thing on `skin`, for body `b`, using its `share` of the texture's strip. */
type Make = (skin: Skin, b: Build, share: readonly [number, number]) => void;

const ring = (n: number, i: number): number => (i / n) * TAU;
/** Rows of rings along a line from `a` to `b`: radii across it and away from the body, at each step. */
function along(
	n: number,
	a: V3,
	b: V3,
	steps: readonly (readonly [t: number, across: number, deep: number])[],
	w: Weights
): Point[][] {
	const d = new THREE.Vector3(...b).sub(new THREE.Vector3(...a));
	const side = new THREE.Vector3(0, 0, 1).cross(d);
	if (side.lengthSq() < 1e-8) side.set(1, 0, 0);
	side.normalize();
	const up = side.clone().cross(d).normalize();
	return steps.map(([t, across, deep]) =>
		Array.from({ length: n + 1 }, (_, i): Point => {
			const [c, s] = [Math.cos(ring(n, i)) * across, Math.sin(ring(n, i)) * deep];
			return {
				p: [0, 1, 2].map(
					(q) => a[q] + d.getComponent(q) * t + side.getComponent(q) * c + up.getComponent(q) * s
				) as V3,
				w
			};
		})
	);
}

/** The strap of a slung thing: one loop round body and coat, from a hip over the other shoulder (`low` is the hip's side). */
function strap(skin: Skin, b: Build, share: readonly [number, number], low: 1 | -1): void {
	const steps = 20;
	const middle = Array.from({ length: steps + 1 }, (_, j): V3 => {
		const c = Math.cos((j / steps) * TAU);
		const s = Math.sin((j / steps) * TAU);
		const y = 1.222 + 0.232 * c;
		const o = shell(b, y);
		const x = mix(o.rx + 0.004, -0.088, (c + 1) / 2);
		const depth = Math.sqrt(Math.max(0, 1 - Math.min(1, Math.abs(x) / (o.rx + 0.006)) ** 2.3));
		const bust = s > 0 ? bustAt(b, y) : 0;
		return [x * low, y, o.z + Math.sign(s) * ((o.rz + bust) * depth + 0.007)];
	});
	const rows = [-1, 1].map((k) =>
		middle.map((p, j): Point => {
			const [q, r] = [middle[(j + steps - 1) % steps], middle[(j + 1) % steps]];
			// Flat against the body all the way round, the hip included.
			const o = shell(b, p[1]);
			const across = new THREE.Vector3(r[0] - q[0], r[1] - q[1], r[2] - q[2])
				.cross(
					new THREE.Vector3(
						p[0] / o.rx ** 2,
						16 * smooth(1.36, 1.44, p[1]),
						(p[2] - o.z) / o.rz ** 2
					)
				)
				.normalize()
				.multiplyScalar(-k * 0.016);
			const at: V3 = [p[0] + across.x, p[1] + across.y, p[2] + across.z];
			return { p: at, w: torsoWeights(at[1]) };
		})
	);
	const [from, to] = share;
	skin.sheet('prop', rows, [0.3, 0.7], false, () => 0.5, [
		mix(from, to, 0.93),
		mix(from, to, 0.99)
	]);
}
/** The rest of a slung thing's share of the texture. */
const slung = ([from, to]: readonly [number, number]): [number, number] => [
	from,
	mix(from, to, 0.88)
];

const PROPS: Record<PropKind, Make> = {
	pack(skin, b, share) {
		const w: Weights = { chest: 1 };
		const z = shell(b, 1.2).z - shell(b, 1.2).rz - 0.058;
		const rows: [number, number, number, number][] = [
			[1.03, 0, 0, 0],
			[1.03, 0.115, 0.056, 0.03],
			[1.09, 0.13, 0.068, 0.16],
			[1.27, 0.128, 0.064, 0.62],
			[1.36, 0.108, 0.05, 0.86],
			[1.385, 0, 0, 1]
		];
		skin.sheet(
			'prop',
			rows.map(([y, rx, rz]) => round(8, [0, y, z], rx, rz, w, 0.6)),
			rows.map(([, , , v]) => v),
			false,
			undefined,
			share
		);
	},
	tube(skin, b, whole) {
		strap(skin, b, whole, 1);
		const share = slung(whole);
		const z = -shell(b, 1.25).rz - 0.045;
		const steps = [
			[0, 0, 0],
			[0, 0.037, 0.037],
			[0.13, 0.037, 0.037],
			[0.87, 0.037, 0.037],
			[1, 0.037, 0.037],
			[1, 0, 0]
		] as const;
		skin.sheet(
			'prop',
			along(7, [0.15, 0.98, z], [-0.17, 1.56, z + 0.02], steps, { chest: 1 }),
			steps.map(([t], j) => (j ? t : 0)),
			false,
			undefined,
			share
		);
	},
	lute(skin, b, whole) {
		strap(skin, b, whole, 1);
		const share = slung(whole);
		const z = -shell(b, 1.2).rz - 0.062;
		const steps = [
			[0, 0, 0],
			[0.03, 0.075, 0.035],
			[0.13, 0.142, 0.058],
			[0.25, 0.138, 0.055],
			[0.37, 0.07, 0.035],
			[0.45, 0.022, 0.017],
			[0.88, 0.017, 0.013],
			[0.9, 0.036, 0.014],
			[1, 0.03, 0.01],
			[1, 0, 0]
		] as const;
		skin.sheet(
			'prop',
			along(8, [0.15, 0.9, z], [-0.27, 1.68, z + 0.035], steps, { chest: 1 }),
			steps.map(([t]) => t),
			false,
			undefined,
			share
		);
	},
	basket(skin, b, share) {
		// Hung by its handle from the hand.
		const w: Weights = { hung: 1 };
		const at: V3 = [armX(b) - 0.012, -0.16, 0.004];
		const rows: [number, number, number][] = [
			[0.665, 0, 0],
			[0.665, 0.085, 0.06],
			[0.765, 0.115, 0.42],
			[0.78, 0.12, 0.49]
		];
		skin.sheet(
			'prop',
			rows.map(([y, r]) => round(9, [at[0], y + at[1], at[2]], r * 0.8, r * 1.2, w)),
			rows.map(([, , v]) => v),
			false,
			undefined,
			share
		);
		// A handle as thick as a thumb from every side.
		const arc = Array.from({ length: 7 }, (_, j) => {
			const a = (j / 6) * Math.PI;
			return Array.from({ length: 4 }, (_, q): Point => {
				const t = (-q / 3) * TAU;
				const r = 0.088 + 0.011 * Math.cos(t);
				return {
					p: [
						at[0] + Math.cos(a) * r,
						0.772 + at[1] + Math.sin(a) * (r + 0.082),
						at[2] + 0.011 * Math.sin(t)
					],
					w
				};
			});
		});
		skin.sheet(
			'prop',
			arc,
			arc.map((_, j) => 0.06 + 0.05 * j),
			false,
			undefined,
			share
		);
		// Three crossed sprays of leaf and bloom.
		for (const [turn, lean] of [
			[0.3, 0.02],
			[1.35, -0.02],
			[2.4, 0.03]
		]) {
			const spray = [0.75, 0.925].map((y, j) =>
				[-1, 1].map((t): Point => ({
					p: [
						at[0] + Math.cos(turn) * 0.11 * t * (1 + 0.25 * j) + lean * j,
						y + at[1],
						at[2] + Math.sin(turn) * 0.14 * t * (1 + 0.25 * j)
					],
					w
				}))
			);
			skin.sheet('prop', spray, [0.53, 1], false, undefined, share);
		}
	},
	pouch(skin, b, share) {
		const t = trunk(b, 0.95);
		const rows: [number, number, number][] = [
			[0.79, 0, 0],
			[0.795, 0.9, 0.04],
			[0.975, 1, 0.54]
		];
		const at: V3 = [-t.rx - 0.036, 0, -0.012];
		skin.sheet(
			'prop',
			rows.map(([y, k]) => round(6, [at[0], y, at[2]], 0.047 * k, 0.112 * k, { hips: 1 }, 0.7)),
			rows.map(([, , v]) => v),
			false,
			undefined,
			share
		);
		const tools = [0.965, 1.085].map((y) =>
			[-1, 1].map((k): Point => ({ p: [at[0] - 0.008, y, at[2] + 0.1 * k], w: { hips: 1 } }))
		);
		skin.sheet('prop', tools, [0.56, 1], false, undefined, share);
	},
	satchel(skin, b, whole) {
		strap(skin, b, whole, -1);
		const share = slung(whole);
		const t = shell(b, 0.92);
		const rows: [number, number, number][] = [
			[0.8, 0, 0],
			[0.8, 0.95, 0.05],
			[0.99, 1, 0.92],
			[1.0, 0, 1]
		];
		skin.sheet(
			'prop',
			rows.map(([y, k]) =>
				round(6, [-t.rx - 0.035, y, -0.02], 0.04 * k, 0.13 * k, { hips: 1 }, 0.55)
			),
			rows.map(([, , v]) => v),
			false,
			undefined,
			share
		);
	},
	phones(skin, b, share) {
		const w: Weights = { chest: 1 };
		// The band lies round the back of the neck, a cup on each collarbone.
		const rows = Array.from({ length: 8 }, (_, j) => {
			const a = ((j / 7) * 250 - 35) * (Math.PI / 180);
			const [x, z] = [Math.cos(a) * 0.104, -Math.sin(a) * 0.098 - 0.004];
			const [ox, oz] = [Math.cos(a), -Math.sin(a)];
			const y = 1.468 + 0.24 * Math.max(-0.05, -z) - 0.17 * Math.max(0, z);
			return Array.from({ length: 5 }, (_, i): Point => {
				const [c, s] = [Math.cos(ring(4, i)) * 0.009, Math.sin(ring(4, i)) * 0.014];
				return { p: [x + ox * c, y + s, z + oz * c], w };
			});
		});
		skin.sheet(
			'prop',
			rows,
			rows.map((_, j) => 0.05 + j * 0.04),
			false,
			undefined,
			share
		);
		for (const k of [1, -1]) {
			const from: V3 = [k * 0.074, 1.424, 0.07 + b.bust * 0.3];
			const to: V3 = [k * 0.082, 1.45, 0.096 + b.bust * 0.3];
			const steps = [
				[0, 0, 0],
				[0, 0.031, 0.031],
				[0.8, 0.031, 0.031],
				[1, 0.024, 0.024],
				[1, 0, 0]
			] as const;
			skin.sheet(
				'prop',
				along(8, from, to, steps, w),
				[0.55, 0.6, 0.7, 0.85, 0.95],
				false,
				(i, n) => (i / n) * 0.9,
				share
			);
		}
	},
	cane(skin, b, share) {
		const x = -armX(b);
		const w: Weights = { held: 1 };
		const line: [y: number, z: number, r: number, v: number][] = [
			[-0.2, 0.004, 0.009, 0],
			[0.3, -0.004, 0.0105, 0.4],
			[0.76, 0.002, 0.012, 0.8],
			[0.812, 0.012, 0.017, 0.88],
			[0.822, 0.05, 0.017, 0.94],
			[0.806, 0.075, 0.004, 1]
		];
		skin.sheet(
			'prop',
			line.map(([y, z, r]) => round(5, [x, y, z], r, r, w)),
			line.map(([, , , v]) => v),
			false,
			undefined,
			share
		);
	},
	towel(skin, b, share) {
		const x = 0.1 * b.shoulders;
		const front = (y: number): number => trunk(b, y).rz + trunk(b, y).z + bustAt(b, y);
		const rows: [y: number, z: number, wide: number][] = [
			[1.15, front(1.15) + 0.002, 0.052],
			[1.27, front(1.27) + 0.004, 0.045],
			[1.38, 0.082, 0.034],
			[1.445, 0.004, 0.03],
			[1.39, -0.104, 0.034],
			[1.25, -trunk(b, 1.25).rz - 0.016, 0.05]
		];
		skin.sheet(
			'prop',
			rows.map(([y, z, wide], j) =>
				// Two deep folds, and corners that hang unevenly.
				[-1, -0.35, 0.2, 1].map((k, i): Point => ({
					p: [
						x + k * wide,
						y - (j === 0 ? [0, 0.03, 0.008, 0.045][i] : 0) - (k === 1 ? 0.012 : 0),
						z +
							Math.sign(z) * (i % 2 ? (z > 0 ? 0.02 : 0.01) : 0.004) -
							(k === 1 && z > 0.02 ? 0.02 : 0)
					],
					w: { chest: 1 }
				}))
			),
			rows.map((_, j) => j / 5),
			false,
			undefined,
			share
		);
	},
	bow(skin, b, share) {
		// Tied in the small of the back: two loops and two tails.
		const w: Weights = { hips: 0.7, chest: 0.3 };
		const z = trunk(b, 1.045).z - trunk(b, 1.045).rz - 0.012;
		for (const k of [1, -1]) {
			const loop: [x: number, up: number, out: number][] = [
				[0, 0.012, 0],
				[0.045, 0.036, 0.022],
				[0.088, 0.026, 0.01],
				[0.094, 0, 0.004]
			];
			const tail: [x: number, y: number, out: number][] = [
				[0.004, 1.045, 0],
				[0.026, 0.98, 0.022],
				[0.04, 0.905, 0.03]
			];
			const sheet = (rows: Point[][]): void =>
				skin.sheet(
					'prop',
					rows,
					rows.map((_, j) => j / (rows.length - 1)),
					k > 0,
					undefined,
					share
				);
			sheet(
				loop.map(([x, up, out]) =>
					[-1, 0, 1].map((t): Point => ({
						p: [k * x, 1.05 - 0.12 * x + up * t, z - out - (t ? 0 : 0.014)],
						w
					}))
				)
			);
			sheet(
				tail.map(([x, y, out]) =>
					[-1, 1].map((t): Point => ({ p: [k * x + 0.017 * t * k, y + 0.012 * t, z - out], w }))
				)
			);
		}
	},
	gauge(skin, b, share) {
		const rows = [0.925, 0.93, 1.0, 1.005];
		skin.sheet(
			'prop',
			rows.map((y, j) => {
				const r = (j === 0 || j === 3 ? 0.03 : 0.046) * b.limbs;
				return round(7, [armX(b), y, -0.008], r, r * 1.06, { foreL: 1 });
			}),
			[0, 0.1, 0.9, 1],
			false,
			undefined,
			share
		);
	}
};

export type Figure = {
	look: Look;
	body: Body;
	geometry: THREE.BufferGeometry;
	scale: number;
	height: number;
	/** How many of its points are bare body, and which are cloth hanging from the waist. */
	solid: number;
	cloth: [from: number, to: number];
	rest: Float32Array;
	normals: Float32Array;
	pulls: Pulls;
	paint: Uint8Array;
	/** Height of the seat under someone sitting (m), measured by poseFigure. */
	seatY?: number;
};

/** One person's geometry: their body, the layers they wear and what they carry, until poseFigure() moves it. */
export function makeFigure(look: Look): Figure {
	const body = bodyOf(look.body);
	const paint = paintLook(look);
	const things = new Skin();
	const props = look.props ?? [];
	props.forEach(({ kind }, i) =>
		PROPS[kind](things, BODIES[look.body], [
			i / props.length + 0.004,
			(i + 1) / props.length - 0.004
		])
	);
	const worn = body.layers.filter(({ name }) => wears(look, name));
	const base = body.solid.points;
	const picked: number[] = [];
	for (let k = 0; k < body.solid.index; k += 3)
		if (!hidden(look, body, k)) picked.push(...body.index.subarray(k, k + 3));
	const from: number[] = Array.from({ length: base }, (_, i) => i);
	let cloth: [number, number] = [0, 0];
	let shirt: [number, number] = [0, 0];
	let knot: [number, number] = [0, 0];
	for (const { name, start, count, from: first, to } of worn) {
		const shift = from.length - first;
		if (name === 'skirt') cloth = [from.length, from.length + to - first];
		if (name === 'coat') shirt = [from.length, from.length + to - first];
		if (name === 'bun' && !look.hat) knot = [from.length, from.length + to - first];
		for (let i = first; i < to; i++) from.push(i);
		for (let k = start; k < start + count; k += 3) {
			const corners = [...body.index.subarray(k, k + 3)];
			if (shows(paint, body.uvs, corners)) picked.push(...corners.map((i) => i + shift));
		}
	}
	const points = from.length;
	for (const i of things.index) picked.push(i + points);
	const take = (all: Float32Array, size: number, more: number[]): Float32Array => {
		const out = new Float32Array(points * size + more.length);
		from.forEach((i, at) => out.set(all.subarray(i * size, (i + 1) * size), at * size));
		out.set(more, points * size);
		return out;
	};
	const rest = take(body.rest, 3, things.points);
	const normals = take(body.normals, 3, things.normals);
	shapeHead(rest, normals, look, body, from);
	// Without a hat in the way, a bun sits high enough to be seen from the front.
	for (let i = knot[0]; i < knot[1]; i++) {
		rest[i * 3 + 1] += 0.125;
		rest[i * 3 + 2] += 0.062;
	}
	tailor(rest, look, BODIES[look.body], cloth);
	const uvs = take(body.uvs, 2, things.uvs);
	const all: [Float32Array, number][] = [
		[rest, 3],
		[normals, 3],
		[uvs, 2]
	];
	const { coat, skirt, apron } = look;
	const hems = [skirt?.hem, apron?.hem, coat && coat.hem < 0.82 ? coat.hem : undefined];
	hemmed('skirt', Math.min(...hems.filter((h) => h !== undefined)), ...cloth, all);
	if (coat && coat.hem > 0.82) hemmed('coat', coat.hem, ...shirt, all);
	const pulls = packPulls([...from.map((i) => body.weights[i]), ...things.weights]);
	const geometry = new THREE.BufferGeometry();
	geometry.setIndex(new THREE.BufferAttribute(Uint16Array.from(picked), 1));
	geometry.setAttribute('position', new THREE.BufferAttribute(rest.slice(), 3));
	geometry.setAttribute('normal', new THREE.BufferAttribute(normals.slice(), 3));
	geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
	const height = BODIES[look.body].height * (look.tall ?? 1);
	const scale = height / REST_HEIGHT;
	return { look, body, geometry, height, scale, solid: base, cloth, rest, normals, pulls, paint };
}

/** The skirt layer's shape at height `y`: a skirt that flares to its hem. */
function flare(b: Build, y: number): Oval {
	const t = trunk(b, Math.max(y, 0.88));
	const k = smooth(0.95, 0.09, y);
	const out = 0.011 + 0.006 * smooth(1.04, 0.92, y);
	return {
		rx: mix(t.rx + out, 0.228 * mix(1, b.hips, 0.6), k),
		rz: mix(t.rz * 1.05 + out, 0.196, k),
		z: t.z
	};
}

/** Cut that layer for what this person wears: coat tails, an apron, or a skirt under a coat. */
function tailor(rest: Float32Array, look: Look, b: Build, [first, to]: [number, number]): void {
	const { coat, apron, skirt, top } = look;
	const over = coat?.hem ?? (top.loose ? 0.875 : 2);
	for (let i = first; i < to; i++) {
		const [x, y, z] = rest.subarray(i * 3, i * 3 + 3);
		const was = flare(b, y);
		const now = { ...was };
		if (over < 0.82) {
			// Tails carry on the line of the coat, and open a little to the hem.
			const above = shell(b, Math.max(y, 0.8));
			const wider = mix(1, 1.13, smooth(0.8, 0.35, y));
			const clear = mix(0.001, 0.007, smooth(0.93, 0.8, y));
			now.rx = (above.rx + clear) * wider;
			now.rz = (above.rz + clear) * wider;
			now.z = above.z;
		} else if (apron) {
			const k = mix(1, 0.85, smooth(0.95, 0.45, y));
			now.rx *= k;
			now.rz *= k * k;
		} else if (skirt && y > over - 0.02) {
			now.rx *= 0.92;
			now.rz *= 0.9;
		}
		rest[i * 3] = (x / was.rx) * now.rx;
		rest[i * 3 + 2] = now.z + ((z - was.z) / was.rz) * now.rz;
	}
}

/** Give the shared head this person's own face, and fit the ears, hair and hat to it. */
function shapeHead(
	rest: Float32Array,
	normals: Float32Array,
	look: Look,
	body: Body,
	from: number[]
): void {
	const head = HEADS[headOf(look)];
	const [first, last] = body.solid.skull;
	const columns = HEAD_TURNS.length;
	from.forEach((source, at) => {
		const share = body.weights[source].head ?? 0;
		if (!share) return;
		if (source >= first && source < last) {
			const [row, column] = [Math.floor((source - first) / columns), (source - first) % columns];
			rest.set(sculpt(head, look.face, HEAD_TURNS[column], HEAD_YS[row]), at * 3);
		} else if (source >= last && share === 1)
			rest[at * 3] *= curve(
				[
					[1.601, head.cheek],
					[1.66, head.crown]
				],
				Math.max(rest[at * 3 + 1], 1.61)
			);
		// Larger, from the top of the neck up.
		const size = 1 + (HEAD_SIZE - 1) * share;
		rest[at * 3] *= size;
		rest[at * 3 + 1] = 1.492 + (rest[at * 3 + 1] - 1.492) * size - 0.01 * share;
		rest[at * 3 + 2] *= size;
	});
	// Light the face it has now, not the plain one.
	normals.fill(0, first * 3, last * 3);
	for (let k = 0; k < body.solid.index; k += 3) {
		const [a, b, c] = body.index.subarray(k, k + 3);
		if (a < first || a >= last) continue;
		const u = [0, 1, 2].map((q) => rest[b * 3 + q] - rest[a * 3 + q]);
		const v = [0, 1, 2].map((q) => rest[c * 3 + q] - rest[a * 3 + q]);
		for (const i of [a, b, c]) {
			normals[i * 3] += u[1] * v[2] - u[2] * v[1];
			normals[i * 3 + 1] += u[2] * v[0] - u[0] * v[2];
			normals[i * 3 + 2] += u[0] * v[1] - u[1] * v[0];
		}
	}
	for (let i = first; i < last; i += columns) {
		// The seam down the back is one line.
		const end = i + columns - 1;
		for (let q = 0; q < 3; q++)
			normals[i * 3 + q] = normals[end * 3 + q] = normals[i * 3 + q] + normals[end * 3 + q];
	}
	for (let i = first; i < last; i++) {
		const l = Math.hypot(normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2]);
		if (l) for (let q = 0; q < 3; q++) normals[i * 3 + q] /= l;
		else normals[i * 3 + 1] = 1;
	}
}

/** Whether any pixel under a triangle is painted: the rest of a layer is not worth drawing. */
function shows(paint: Uint8Array, uvs: Float32Array, corners: number[]): boolean {
	const [us, vs] = [0, 1].map((q) => corners.map((i) => uvs[i * 2 + q] * TEXTURE_SIZE - 0.5));
	for (let y = Math.floor(Math.min(...vs)); y <= Math.ceil(Math.max(...vs)); y++)
		for (let x = Math.floor(Math.min(...us)); x <= Math.ceil(Math.max(...us)); x++)
			if (paint[(y * TEXTURE_SIZE + x) * 4 + 3]) return true;
	return false;
}

/** Whether the bare body's triangle at `k` is always under clothes, and so not worth drawing. */
function hidden(
	{ top, coat, skirt, legs }: Look,
	{ index, rest, solid }: Body,
	k: number
): boolean {
	const corners = [0, 1, 2].map((q) => index[k + q] * 3);
	const between = (low: number, high: number): boolean =>
		corners.every((i) => rest[i + 1] > low && rest[i + 1] < high);
	if (k < solid.trunk) {
		if (!coat && !top.loose) return false;
		const open = coat ? coat.gap + 0.45 : 0;
		return (
			between(0, 1.39) &&
			corners.every((i) => Math.abs(Math.atan2(rest[i], rest[i + 2])) >= open - 1e-6)
		);
	}
	if (!solid.legs.some(([a, b]) => k >= a && k < b)) return false;
	if (skirt) return between(skirt.hem + 0.05, 2);
	return Boolean(legs.wide) && between(0.3, 0.83);
}

/** Bring the lowest row of a hanging layer up to its hem: nothing see-through is left to shimmer below it. */
function hemmed(
	part: 'coat' | 'skirt',
	hem: number,
	first: number,
	to: number,
	all: [Float32Array, number][]
): void {
	const row = 15;
	const [at] = all[0];
	for (let i = first; i + row < to; i += row) {
		const [low, high] = [at[i * 3 + 1], at[(i + row) * 3 + 1]];
		if (!(low < hem && high > hem)) continue;
		const t = (hem - (SPANS[part][1] - SPANS[part][0]) / RECTS[part][3] - low) / (high - low);
		if (t <= 0) return;
		for (let k = i; k < i + row; k++)
			for (const [values, size] of all)
				for (let q = k * size; q < (k + 1) * size; q++)
					values[q] = mix(values[q], values[q + row * size], t);
		return;
	}
}

/**
 * The texture at half size and half again, each colour weighed by how solid it is. It stops at 32 pixels: any smaller
 * and the parts blur into each other, which shows as dots along see-through edges.
 */
export function smaller(paint: Uint8Array): { data: Uint8Array; width: number; height: number }[] {
	const levels = [{ data: paint, width: TEXTURE_SIZE, height: TEXTURE_SIZE }];
	for (let size = TEXTURE_SIZE / 2; size >= 32; size /= 2) {
		const from = levels[levels.length - 1].data;
		const data = new Uint8Array(size * size * 4);
		for (let j = 0; j < size; j++)
			for (let i = 0; i < size; i++) {
				const at = (j * size + i) * 4;
				const four = [0, 1, 2 * size, 2 * size + 1].map((k) => (4 * j * size + 2 * i + k) * 4);
				const solid = four.reduce((sum, k) => sum + from[k + 3], 0);
				for (let c = 0; c < 3; c++)
					data[at + c] = Math.sqrt(
						four.reduce((sum, k) => sum + from[k + c] ** 2 * (solid ? from[k + 3] : 1), 0) /
							(solid || 4)
					);
				data[at + 3] = solid / 4;
			}
		levels.push({ data, width: size, height: size });
	}
	return levels;
}

/** The person's painted texture: hard pixels up close, smoothed far away. */
export function makeTexture(
	{ look, paint: base }: Figure,
	saying: Mouth = 'rest'
): THREE.DataTexture {
	const paint = saying === 'rest' ? base : paintFace(look, base, saying);
	const map = new THREE.DataTexture(paint, TEXTURE_SIZE, TEXTURE_SIZE);
	map.colorSpace = THREE.SRGBColorSpace;
	map.magFilter = THREE.NearestFilter;
	map.minFilter = THREE.LinearMipmapLinearFilter;
	map.mipmaps = smaller(paint);
	map.generateMipmaps = false;
	map.anisotropy = 16;
	map.needsUpdate = true;
	return map;
}

/**
 * What the painted people are drawn with. On a half-covered pixel the texture is read inside the triangle (`centroid`);
 * otherwise see-through cloth seen edge-on picks up solid cloth from beyond its edge, and leaves dots in the air.
 */
export function makeMaterial(map: THREE.Texture): THREE.MeshStandardMaterial {
	const material = new THREE.MeshStandardMaterial({
		map,
		alphaTest: 0.5,
		side: THREE.DoubleSide,
		roughness: 0.9
	});
	material.onBeforeCompile = (shader) => {
		const inside = (chunk: string): string =>
			chunk.replace('varying vec2 vMapUv', 'centroid varying vec2 vMapUv');
		shader.vertexShader = shader.vertexShader.replace(
			'#include <uv_pars_vertex>',
			inside(THREE.ShaderChunk.uv_pars_vertex)
		);
		shader.fragmentShader = shader.fragmentShader.replace(
			'#include <uv_pars_fragment>',
			inside(THREE.ShaderChunk.uv_pars_fragment)
		);
	};
	return material;
}

// ------------------------------------------------------------------ poses

type Turn = { x?: number; y?: number; z?: number };
/** Turns (degrees) of the bones; x swings a hanging limb forward (+) or back, z lifts it sideways (+ is away from the body). */
export type Pose = Partial<Record<Bone, Turn>> & {
	/** Where the hips have moved to from the rest pose (m). */
	at?: V3;
	/** Where a basket has been put down, instead of on the arm (m). */
	down?: V3;
	/** Its feet are already on the ground. */
	planted?: boolean;
};
/** `lean` is back against a wall, `rail` forward on a railing. */
export type Doing = 'stand' | 'walk' | 'talk' | 'sit' | 'lean' | 'rail';

/**
 * Standing with the weight on one leg: the pelvis over that foot and tipped, the shoulders tipped the other way, the
 * free knee loose and its foot turned out; breathing and looking about. `t` in seconds, `seed` sets people apart.
 */
export function standPose(t: number, seed = 0): Pose {
	const breath = Math.sin(t * 1.5 + seed * 2.1);
	const sway = Math.sin(t * 0.45 + seed * 1.3);
	const look = Math.sin(t * 0.31 + seed * 4) + 0.6 * Math.sin(t * 0.83 + seed * 7);
	const side = seed % 2 ? -1 : 1;
	const tilt = (8.5 + 0.6 * sway) * side;
	// The hips lean out over the firm leg, so both legs slant back under them.
	const [firm, free] = [
		{ thigh: { x: -1, z: -8.5 }, shin: { x: -1 }, foot: { x: 1, y: 6, z: 1 } },
		{ thigh: { x: 18, z: 13, y: 18 }, shin: { x: -32 }, foot: { x: 14, y: 12 } }
	];
	const [l, r] = side > 0 ? [firm, free] : [free, firm];
	return {
		hips: { z: tilt, y: -5 * side },
		chest: { x: 0.8 * breath - 1, z: -1.85 * tilt, y: 9 * side },
		head: { y: 9 * look - 9 * side, x: 2 * Math.sin(t * 0.6 + seed), z: 0.9 * tilt },
		thighL: l.thigh,
		shinL: l.shin,
		footL: l.foot,
		thighR: r.thigh,
		shinR: r.shin,
		footR: r.foot,
		armL: { x: 1 + breath, z: 7 + 0.8 * tilt, y: 10 },
		foreL: { x: 17 + 4 * side },
		armR: { x: 3 + breath, z: 7 - 0.8 * tilt, y: 10 },
		foreR: { x: 19 - 4 * side }
	};
}

/** One leg from the hip, as it looks from outside (degrees): how far forward, how far out, and the foot's turn. */
type Leg = { fore: number; out: number; turn: number };
/**
 * A way of standing. `tilt` raises the left hip (and puts the weight on that leg) or, below zero, the right; `push`
 * brings the hips forward; the chest and head are turned against the hips.
 */
type Stance = {
	tilt: number;
	push: number;
	firm: Leg;
	free: Leg;
	chest: Turn;
	head: Turn;
};
const STANCES = {
	// Feet planted, chest out, chin up.
	proud: {
		tilt: 8,
		push: 4,
		firm: { fore: 1, out: 2, turn: 14 },
		free: { fore: 14, out: 15, turn: 26 },
		chest: { x: -5, y: 10, z: -14 },
		head: { x: 3, y: -8, z: 9 }
	},
	// Leaning back and away from a load in the left hand.
	laden: {
		tilt: -9,
		push: 6,
		firm: { fore: 0, out: -2, turn: 14 },
		free: { fore: 20, out: 13, turn: 28 },
		chest: { x: -2, y: -8, z: 17 },
		head: { x: 4, y: 10, z: -12 }
	},
	// Composed, one foot ahead and turned out, a tilt of the head.
	poised: {
		tilt: 9,
		push: 4,
		firm: { fore: -2, out: 1, turn: 12 },
		free: { fore: 21, out: 13, turn: 32 },
		chest: { x: -1, y: 11, z: -15 },
		head: { x: 6, y: -13, z: 11 }
	},
	// A hip thrown out to one side.
	sassy: {
		tilt: 12,
		push: 5,
		firm: { fore: -1, out: -5, turn: 10 },
		free: { fore: 19, out: 20, turn: 28 },
		chest: { x: 1, y: 9, z: -21 },
		head: { x: -2, y: -12, z: 13 }
	},
	// Feet apart, square to whoever is asking.
	busy: {
		tilt: -8,
		push: 3,
		firm: { fore: 2, out: 4, turn: 14 },
		free: { fore: 13, out: 15, turn: 26 },
		chest: { x: -3, y: -9, z: 14 },
		head: { x: 0, y: 7, z: -9 }
	},
	// Hips forward, back curved, weight hung on one leg.
	slouched: {
		tilt: 9,
		push: 10,
		firm: { fore: 3, out: -3, turn: 10 },
		free: { fore: 22, out: 15, turn: 24 },
		chest: { x: 16, y: 7, z: -16 },
		head: { x: -7, y: -10, z: 11 }
	},
	// Easy and open, the shoulders rolled the other way.
	loose: {
		tilt: -10,
		push: 7,
		firm: { fore: 0, out: -7, turn: 12 },
		free: { fore: 23, out: 14, turn: 32 },
		chest: { x: -1, y: -10, z: 18 },
		head: { x: -2, y: 12, z: -10 }
	},
	// Bowed over a cane.
	bowed: {
		tilt: -4,
		push: -5,
		firm: { fore: 2, out: 1, turn: 14 },
		free: { fore: 13, out: 6, turn: 18 },
		chest: { x: 7, y: -5, z: 6 },
		head: { x: -9, y: 7, z: -5 }
	}
} satisfies Record<string, Stance>;
const STANCE_FOR: Partial<Record<Idle, keyof typeof STANCES>> = {
	hips: 'proud',
	basket: 'laden',
	clasp: 'poised',
	towel: 'sassy',
	folded: 'busy',
	pouch: 'slouched',
	strap: 'slouched',
	gaze: 'loose',
	sling: 'loose',
	cane: 'bowed'
};
const EASY = ['loose', 'poised', 'sassy', 'slouched'] as const;

/** Stand like that, both feet flat on the ground, breathing and looking about. */
function stancePose(stance: Stance, t: number, seed: number): Pose {
	const deg = THREE.MathUtils.DEG2RAD;
	const breath = Math.sin(t * 1.5 + seed * 2.1);
	const sway = 1 + 0.13 * Math.sin(t * 0.45 + seed * 1.3);
	const look = Math.sin(t * 0.31 + seed * 4) + 0.6 * Math.sin(t * 0.83 + seed * 7);
	const tilt = stance.tilt * sway;
	const left = tilt > 0;
	const { firm, free, chest, head, push } = stance;
	const [thigh, shin] = [Y.hip - Y.knee, Y.knee - Y.ankle];
	// The firm leg is all but straight; the free knee bends until its foot comes down to the same ground.
	const down =
		(thigh * Math.cos(firm.fore * deg) + shin * Math.cos((firm.fore - 3) * deg)) *
		Math.cos(firm.out * deg);
	const room = down - 2 * HIP_X * Math.sin(Math.abs(tilt) * deg);
	const lower = (room / Math.cos(free.out * deg) - thigh * Math.cos(free.fore * deg)) / shin;
	const back = -Math.acos(clamp01(lower)) / deg;
	const leg = ({ fore, out, turn }: Leg, shank: number, side: 1 | -1): [Turn, Turn, Turn] => [
		{ x: fore - push, z: out - side * tilt, y: turn },
		{ x: shank - fore },
		{ x: -shank, z: -out }
	];
	const [l, r] = left
		? [leg(firm, firm.fore - 3, 1), leg(free, back, -1)]
		: [leg(free, back, 1), leg(firm, firm.fore - 3, -1)];
	return {
		hips: { x: -push, z: tilt, y: left ? -6 : 6 },
		chest: { x: chest.x! + 0.8 * breath, y: chest.y, z: chest.z! * sway },
		head: { x: head.x! + 2 * Math.sin(t * 0.6 + seed), y: head.y! + 7 * look, z: head.z },
		thighL: l[0],
		shinL: l[1],
		footL: l[2],
		thighR: r[0],
		shinR: r[1],
		footR: r[2],
		armL: { x: 2 + breath, z: 8 + 0.6 * tilt, y: 10 },
		foreL: { x: 20 },
		armR: { x: 3 + breath, z: 8 - 0.6 * tilt, y: 10 },
		foreR: { x: 18 }
	};
}

/** Ways of sitting: the chest's lean and turn, thighs and shins, and where the palms go (null: chest upright metres). */
type Sit = {
	lean: number;
	/** A curved back: how far the hips tip back and the chest comes forward again. */
	curl?: number;
	turn: number;
	l: [number, number, number];
	r: [number, number, number];
};
const SITS: readonly Sit[] = [
	// Forward, elbows on the knees.
	{ lean: 34, turn: 0, l: [84, 13, -84], r: [84, 13, -76] },
	// Slouched, back curved, feet apart.
	{ lean: -6, curl: 17, turn: 4, l: [80, 13, -46], r: [82, 9, -66] },
	// Leaning back on one arm, a leg stretched out.
	{ lean: -21, turn: 16, l: [90, 22, -106], r: [76, 6, -14] },
	// Upright, one foot tucked back.
	{ lean: 6, turn: -8, l: [86, 5, -72], r: [86, 7, -104] },
	// One knee over the other.
	{ lean: -4, turn: -10, l: [84, 0, -82], r: [101, -16, -76] },
	// Knees wide, a fist on one of them.
	{ lean: 3, turn: 12, l: [84, 18, -92], r: [84, 12, -72] },
	// Turned right round to a neighbour, telling them something.
	{ lean: 6, turn: 32, l: [86, 20, -90], r: [86, -4, -78] },
	// Half round to something on the bench beside them.
	{ lean: 9, turn: 24, l: [86, 24, -86], r: [84, 4, -66] },
	// Bowed forward over a cane.
	{ lean: 24, curl: 9, turn: -8, l: [86, 7, -74], r: [86, 7, -98] }
];
/** Those with a habit have a way of sitting that goes with it. */
const SIT_FOR: Partial<Record<Idle, number>> = {
	cane: 8,
	folded: 0,
	pouch: 1,
	strap: 1,
	sling: 2,
	basket: 7,
	clasp: 4,
	hips: 5,
	towel: 6
};

/** Sitting on a bench 0.45 m high, looking round; figurePose() places the hands. */
export function sitPose(t: number, seed = 0): Pose {
	const breath = Math.sin(t * 1.4 + seed * 2.1);
	const look = Math.sin(t * 0.33 + seed * 4) + 0.5 * Math.sin(t * 0.9 + seed * 7);
	const { lean, curl = 0, turn, l, r } = SITS[seed % SITS.length];
	const tip = 0.35 * lean - curl;
	const foot = (thigh: number, shin: number): Turn => ({ x: -(thigh + shin) * 0.75 - 2 });
	return {
		hips: { x: tip },
		chest: { x: lean - tip + 0.8 * breath, y: turn },
		head: { y: 14 * look - turn, x: -0.75 * lean + 3 * Math.sin(t * 0.5 + seed), z: 3 },
		thighL: { x: l[0] + tip, z: l[1] },
		shinL: { x: l[2] },
		footL: foot(l[0], l[2]),
		thighR: { x: r[0] + tip, z: r[1] },
		shinR: { x: r[2] },
		footR: foot(r[0], r[2]),
		armL: { x: 20, z: 8 },
		foreL: { x: 50 },
		armR: { x: 20, z: 8 },
		foreR: { x: 50 }
	};
}

const PARENT: Record<Bone, Bone | null> = {
	hips: null,
	chest: 'hips',
	head: 'chest',
	armL: 'chest',
	foreL: 'armL',
	handL: 'foreL',
	armR: 'chest',
	foreR: 'armR',
	handR: 'foreR',
	thighL: 'hips',
	shinL: 'thighL',
	footL: 'shinL',
	thighR: 'hips',
	shinR: 'thighR',
	footR: 'shinR',
	held: 'handR',
	gripL: 'handL',
	gripR: 'handR',
	hung: 'handL'
};
const _e = new THREE.Euler();
const _t = new THREE.Matrix4();
const _v = new THREE.Vector3();

function boneTurn(m: THREE.Matrix4, body: Body, bone: Bone, turn: Turn): THREE.Matrix4 {
	const deg = THREE.MathUtils.DEG2RAD;
	const side = bone.endsWith('R') ? -1 : 1;
	const limb = /^(arm|fore|hand|thigh|shin|foot|grip)/.test(bone);
	_e.set(
		(turn.x ?? 0) * deg * (limb ? -1 : 1),
		(turn.y ?? 0) * deg * (limb ? side : 1),
		(turn.z ?? 0) * deg * side,
		'ZXY'
	);
	const j = body.joints[bone];
	return m
		.makeRotationFromEuler(_e)
		.premultiply(_t.makeTranslation(j.x, j.y, j.z))
		.multiply(_t.makeTranslation(-j.x, -j.y, -j.z));
}

/** The other way round: the turns that give a bone this rotation. */
function turnOf(bone: Bone, m: THREE.Matrix4): Turn {
	const deg = THREE.MathUtils.RAD2DEG;
	const side = bone.endsWith('R') ? -1 : 1;
	_e.setFromRotationMatrix(m, 'ZXY');
	return { x: -_e.x * deg, y: _e.y * deg * side, z: _e.z * deg * side };
}

// ---- legs: the turns that keep the feet where they are planted while the hips move

/** Where a foot is: its ankle (rest pose metres), which way it faces, and which way the knee points. */
type Foot = { ankle: THREE.Vector3; turned: THREE.Matrix4; knee: THREE.Vector3 };
const SHANK = Math.hypot(Y.knee - Y.ankle, 0.012);
const THIGH = Y.hip - Y.knee;

function legTo(
	body: Body,
	side: 'L' | 'R',
	hips: THREE.Matrix4,
	{ ankle, turned, knee }: Foot
): Pick<Pose, Bone> {
	const top = body.joints[`thigh${side}`].clone().applyMatrix4(hips);
	const down = ankle.clone().sub(top);
	const far = Math.min(down.length(), 0.9995 * (THIGH + SHANK));
	down.normalize();
	const ahead = knee.clone().addScaledVector(down, -knee.dot(down)).normalize();
	const angle = (near: number, off: number): number =>
		Math.acos(clamp01((near * near + far * far - off * off) / (2 * near * far)));
	const [a, b] = [angle(THIGH, SHANK), angle(SHANK, THIGH)];
	const z = ahead.clone().multiplyScalar(Math.cos(a)).addScaledVector(down, -Math.sin(a));
	const y = down.clone().multiplyScalar(-Math.cos(a)).addScaledVector(ahead, -Math.sin(a));
	const thigh = new THREE.Matrix4().makeBasis(y.clone().cross(z), y, z);
	// The ankle sits a little behind the shin.
	const bend = a + b - Math.atan2(0.012, Y.knee - Y.ankle);
	const shin = thigh.clone().multiply(new THREE.Matrix4().makeRotationX(bend));
	const back = (m: THREE.Matrix4): THREE.Matrix4 =>
		new THREE.Matrix4().extractRotation(m).transpose();
	return {
		[`thigh${side}`]: turnOf(`thigh${side}`, back(hips).multiply(thigh)),
		[`shin${side}`]: { x: -bend * THREE.MathUtils.RAD2DEG },
		[`foot${side}`]: turnOf(`foot${side}`, back(shin).multiply(turned))
	} as Pick<Pose, Bone>;
}

const hipsOf = (body: Body, turn: Turn, [x, y, z]: V3): THREE.Matrix4 =>
	boneTurn(new THREE.Matrix4(), body, 'hips', turn).premultiply(
		new THREE.Matrix4().makeTranslation(x, y, z)
	);

/** Move the hips of a standing pose and leave its feet where they are. */
function shiftHips(body: Body, pose: Pose, turn: Turn, at: V3): void {
	const before = hipsOf(body, pose.hips ?? {}, [0, 0, 0]);
	const feet = (['L', 'R'] as const).map((side): Foot => {
		const of = (bone: Bone, parent: THREE.Matrix4): THREE.Matrix4 =>
			boneTurn(new THREE.Matrix4(), body, bone, pose[bone] ?? {}).premultiply(parent);
		const thigh = of(`thigh${side}`, before);
		const shin = of(`shin${side}`, thigh);
		const foot = of(`foot${side}`, shin);
		return {
			ankle: body.joints[`foot${side}`].clone().applyMatrix4(shin),
			turned: new THREE.Matrix4().extractRotation(foot),
			knee: new THREE.Vector3().setFromMatrixColumn(thigh, 2).setY(0).normalize()
		};
	});
	const now = pose.hips ?? {};
	pose.hips = {
		x: (now.x ?? 0) + (turn.x ?? 0),
		y: (now.y ?? 0) + (turn.y ?? 0),
		z: (now.z ?? 0) + (turn.z ?? 0)
	};
	pose.at = at;
	const after = hipsOf(body, pose.hips, at);
	Object.assign(pose, legTo(body, 'L', after, feet[0]), legTo(body, 'R', after, feet[1]));
}

/** The sole of a foot from its ankle: every point's height and place forward, and what it rolls over at each end. */
type Sole = { points: [y: number, z: number][]; heel: [number, number]; toe: [number, number] };
const soles = new Map<BodyKind, Sole>();
/** A point of the sole once the foot slopes by `slope` degrees (toes up is above zero). */
function sloped([y, z]: readonly [number, number], slope: number): [y: number, z: number] {
	const a = slope * THREE.MathUtils.DEG2RAD;
	return [y * Math.cos(a) + z * Math.sin(a), z * Math.cos(a) - y * Math.sin(a)];
}
function soleOf(body: Body): Sole {
	const known = soles.get(body.kind);
	if (known) return known;
	const j = body.joints.footL;
	const points: [number, number][] = [];
	for (let i = 0; i < body.solid.points; i++)
		if ((body.weights[i].footL ?? 0) > 0.95)
			points.push([body.rest[i * 3 + 1] - j.y, body.rest[i * 3 + 2] - j.z]);
	const lowest = (slope: number): [number, number] =>
		points.reduce((a, b) => (sloped(b, slope)[0] < sloped(a, slope)[0] ? b : a));
	const sole = { points, heel: lowest(20), toe: lowest(-30) };
	soles.set(body.kind, sole);
	return sole;
}

/** One foot of somebody walking, `p` through its own stride. */
function stepOf(body: Body, side: 'L' | 'R', p: number, g: Gait): Foot {
	const sole = soleOf(body);
	const { z, up, slope } = footAt(p, g);
	const pivot = slope > 0 ? sole.heel : sole.toe;
	const low = Math.min(...sole.points.map((q) => sloped(q, slope)[0]));
	const sign = side === 'L' ? 1 : -1;
	const out = sign * g.toes * THREE.MathUtils.DEG2RAD;
	const turned = new THREE.Matrix4()
		.makeRotationY(out)
		.multiply(new THREE.Matrix4().makeRotationX(-slope * THREE.MathUtils.DEG2RAD));
	return {
		ankle: new THREE.Vector3(
			sign * (HIP_X - 0.012) * g.lane,
			up - low,
			z + pivot[1] - sloped(pivot, slope)[1]
		),
		turned,
		knee: new THREE.Vector3(Math.sin(out * 0.7), 0, Math.cos(out * 0.7))
	};
}

/** Back against a wall with the feet out in front, or forward with both forearms on a railing. */
function leanPose(figure: Figure, doing: 'lean' | 'rail', t: number, seed: number): Pose {
	const { body, look } = figure;
	const side = seed % 2 ? -1 : 1;
	const breath = 0.8 * Math.sin(t * 1.5 + seed * 2.1);
	const looks = Math.sin(t * 0.31 + seed * 4) + 0.6 * Math.sin(t * 0.83 + seed * 7);
	const sole = soleOf(body);
	const flat = -Math.min(...sole.points.map(([y]) => y));
	const foot = (k: 1 | -1, z: number, out: number): Foot => {
		const turned = new THREE.Matrix4().makeRotationY(k * out * THREE.MathUtils.DEG2RAD);
		const knee = new THREE.Vector3().setFromMatrixColumn(turned, 2);
		return { ankle: new THREE.Vector3(k * 0.085, flat, z), turned, knee };
	};
	const wall = doing === 'lean';
	const hips = wall ? { x: -7, z: 2 * side } : { x: 5, z: -3 * side };
	const at: V3 = wall ? [0, -0.05, 0] : [0.015 * side, -0.04, -0.06];
	const m = hipsOf(body, hips, at);
	const [near, far] = wall ? [0.2, 0.29] : [-0.08, -0.24];
	const pose: Pose = {
		...{ at, hips, planted: true },
		...legTo(body, 'L', m, foot(1, side > 0 ? near : far, 9)),
		...legTo(body, 'R', m, foot(-1, side > 0 ? far : near, 9))
	};
	if (!wall) {
		pose.chest = { x: 27 + breath, z: 3 * side };
		pose.head = { x: -20 + 3 * Math.sin(t * 0.5 + seed), y: 13 * looks };
		for (const k of ['L', 'R'] as const) {
			pose[`arm${k}`] = { x: 40, z: 9 };
			pose[`fore${k}`] = { x: 82, y: -26 };
			pose[`grip${k}`] = { z: -24 };
		}
		return pose;
	}
	pose.chest = { x: 1 + breath };
	pose.head = { x: 5 + 2 * Math.sin(t * 0.5 + seed), y: 12 * looks };
	const own = habitOf(look.idle ?? 'easy', BODIES[look.body]);
	const habit = own.left && own.right ? own : habitOf('folded', BODIES[look.body]);
	for (const [k, held] of [
		['L', own.left ?? habit.left!],
		['R', own.right ?? habit.right!]
	] as const) {
		const { arm, fore } = reach(body, k, held.at, held.close);
		pose[`arm${k}`] = arm;
		pose[`fore${k}`] = fore;
		pose[`grip${k}`] = { z: -held.grip };
	}
	return pose;
}

const heights = new WeakMap<Gait, Partial<Record<BodyKind, number>>>();
const ahead = (g: Gait, phase: number): V3 => [
	g.sway * Math.sin((phase - 0.05) * TAU),
	riseAt(phase, g) - g.low,
	0
];
/** How high somebody carries their hips to walk like that: as high as lets both legs reach the ground all the way round. */
function hipHeight(body: Body, g: Gait): number {
	const known = heights.get(g) ?? {};
	heights.set(g, known);
	return (known[body.kind] ??= Math.min(
		...Array.from({ length: 48 }, (_, i) => {
			const phase = i / 48;
			const { hips } = trunkAt(phase, g, 0, 0);
			const m = hipsOf(body, hips, ahead(g, phase));
			return Math.min(
				...(['L', 'R'] as const).map((side) => {
					const { ankle } = stepOf(body, side, (phase + (side === 'L' ? 0 : 0.5)) % 1, g);
					const top = body.joints[`thigh${side}`].clone().applyMatrix4(m);
					const flat = Math.hypot(top.x - ankle.x, top.z - ankle.z);
					return ankle.y + Math.sqrt((0.993 * (THIGH + SHANK)) ** 2 - flat ** 2) - top.y;
				})
			);
		})
	));
}

/** One stride (two steps) at phase 0 to 1: the hips go smoothly, the feet plant, and the knees follow from that. */
export function walkPose(body: Body, g: Gait, phase: number, t = 0, seed = 0): Pose {
	const { hips, chest, head, left, right } = trunkAt(phase, g, t, seed);
	const at = ahead(g, phase);
	at[1] += hipHeight(body, g);
	const m = hipsOf(body, hips, at);
	return {
		...{ at, hips, chest, head, planted: true },
		...{ armL: left.arm, foreL: left.fore, armR: right.arm, foreR: right.fore },
		...legTo(body, 'L', m, stepOf(body, 'L', phase, g)),
		...legTo(body, 'R', m, stepOf(body, 'R', (phase + 0.5) % 1, g))
	};
}

// ---- reaching: the turns of an arm that bring the palm to a place

type Reach = { arm: Turn; fore: Turn };
const reaches = new Map<string, Reach>();
const _arm = new THREE.Matrix4();
const _fore = new THREE.Matrix4();

const _w = new THREE.Vector3();

/** Turns for one arm that put its palm at `target` (the rest pose's metres, chest upright), the elbow out and back. */
function reach(body: Body, side: 'L' | 'R', target: V3, close = false): Reach {
	const key = `${body.kind}${side}${close}${target.map((v) => v.toFixed(3))}`;
	const known = reaches.get(key);
	if (known) return known;
	const sign = side === 'L' ? 1 : -1;
	const palm = new THREE.Vector3(sign * (armX(BODIES[body.kind]) - 0.012), 0.8, 0.004);
	const elbow = body.joints[`fore${side}`];
	const limits = [
		[-55, 100],
		[-85, 85],
		[-4, 60],
		[4, 150]
	];
	const cost = (q: number[]): number => {
		boneTurn(_arm, body, `arm${side}`, { x: q[0], y: q[1], z: q[2] });
		boneTurn(_fore, body, `fore${side}`, { x: q[3] }).premultiply(_arm);
		_v.copy(palm).applyMatrix4(_fore);
		const miss = Math.hypot(_v.x - target[0], _v.y - target[1], _v.z - target[2]);
		_v.copy(elbow).applyMatrix4(_arm);
		// Elbows like to hang, a little out from the ribs.
		const strain =
			Math.abs(_v.x * sign - Math.abs(elbow.x) - 0.03) + Math.max(0, _v.y - elbow.y - 0.02);
		// The forearm goes round the body, not through it.
		let within = 0;
		for (const k of [0.15, 0.4, 0.65]) {
			_w.copy(elbow).lerp(palm, k).applyMatrix4(_fore);
			const o = shell(BODIES[body.kind], _w.y);
			const depth = 1 - Math.hypot(_w.x / (o.rx + 0.03), (_w.z - o.z) / (o.rz + 0.03));
			if (_w.y > 0.95 && _w.y < 1.42) within += Math.max(0, depth);
		}
		return miss + 0.06 * strain + (close ? 0 : 0.12 * within);
	};
	let best = [20, 20, 12, 60];
	let least = cost(best);
	for (let step = 24; step > 0.4; step *= 0.7)
		for (let again = 0; again < 3; again++)
			for (let k = 0; k < 4; k++)
				for (const d of [-step, step]) {
					const q = best.slice();
					q[k] = Math.min(limits[k][1], Math.max(limits[k][0], q[k] + d));
					const c = cost(q);
					if (c < least) [best, least] = [q, c];
				}
	const found = { arm: { x: best[0], y: best[1], z: best[2] }, fore: { x: best[3] } };
	reaches.set(key, found);
	return found;
}

/** A hand's place (rest pose metres, chest upright), and how far its fingers close (degrees); `close` lets the arm press into the body. */
type Hold = { at: V3; grip: number; close?: boolean };
type Habit = {
	left?: Hold;
	right?: Hold;
	/** Changes to the pose that go with it. */
	chest?: Turn;
	head?: Turn;
	/** Kept up while walking, or while talking. */
	walking?: 'left' | 'right';
};

/** What each person does with themselves when standing about. */
function habitOf(idle: Idle, b: Build): Habit {
	const hip = shell(b, 0.97);
	const chest = shell(b, 1.24);
	const front = chest.rz + chest.z + bustAt(b, 1.24);
	const fist = (side: 1 | -1): Hold => ({
		at: [side * (hip.rx - 0.014), 0.995, 0.04],
		grip: 92
	});
	switch (idle) {
		case 'clasp':
			return {
				left: { at: [0.03, 1.0, hip.rz + 0.05], grip: 48 },
				right: { at: [-0.024, 0.985, hip.rz + 0.072], grip: 40 }
			};
		case 'strap':
			// Thumbs hooked in the straps of a rucksack, elbows back.
			return {
				right: { at: [-0.145, 1.17, chest.rz + 0.005], grip: 70 },
				left: { at: [0.145, 1.19, chest.rz + 0.005], grip: 70 },
				walking: 'right'
			};
		case 'gaze':
			// A hand over the eyes, looking out to sea.
			return {
				right: { at: [-0.075, 1.665, 0.15], grip: 4 },
				head: { x: 6 }
			};
		case 'sling':
			return {
				right: { at: [-0.004, 1.3, front + 0.012], grip: 88 },
				left: { at: [hip.rx - 0.045, 0.985, 0.085], grip: 50 },
				walking: 'right'
			};
		case 'towel':
			return { left: { at: [0.1 * b.shoulders, 1.2, front + 0.02], grip: 84 }, right: fist(-1) };
		case 'folded':
			// Arms folded on the chest, each hand at the other elbow.
			return {
				right: { at: [0.15, 1.165, front + 0.035], grip: 60, close: true },
				left: { at: [-0.1, 1.185, front + 0.07], grip: 74, close: true }
			};
		case 'belt':
			return { left: fist(1) };
		case 'hips':
			return { left: fist(1), right: fist(-1) };
		case 'cane':
			return {
				right: { at: [-0.03, 0.985, hip.rz + 0.17], grip: 86 },
				left: { at: [0.02, 1.0, hip.rz + 0.15], grip: 52 },
				chest: { x: 9 },
				head: { x: -4 },
				walking: 'right'
			};
		case 'basket':
			return {
				left: { at: [0.2 * b.hips + 0.05, 1.03, 0.2], grip: 88 },
				walking: 'left'
			};
		case 'pouch':
			return {
				left: { at: [0.05, 0.975, hip.rz - 0.085], grip: 10 },
				right: { at: [-0.05, 0.975, hip.rz - 0.085], grip: 10 }
			};
		case 'easy':
			return {};
	}
}

const _frame = new THREE.Matrix4();

/** `way` above 0 tries other ways of walking and talking; `mixed` is for passers-by, who draw their walk by seed. */
export type Manner = {
	way?: number;
	mixed?: boolean;
	/** For somebody who really gets somewhere: their walk, and how far through its stride they are. */
	gait?: Gait;
	phase?: number;
	/** How much of a talker's speech shows, 0 to 1: the rest is how they stand and listen. */
	say?: number;
};

/** The walk this person uses, by name, and how fast it carries them (m a second). */
export function walkFor(
	{ look, scale }: Figure,
	seed = 0,
	{ way = 0, mixed = false }: Manner = {}
): { name: string; speed: number } {
	const [name, g] = walkOf(look.idle ?? 'easy', way, seed, mixed);
	return { name, speed: strideOf(g) * g.rate * scale };
}

const blendTurn = (a: Turn = {}, b: Turn = {}, k: number): Turn => ({
	x: mix(a.x ?? 0, b.x ?? 0, k),
	y: mix(a.y ?? 0, b.y ?? 0, k),
	z: mix(a.z ?? 0, b.z ?? 0, k)
});

/** How this person does something: the common pose, with their own habit of the hands. */
export function figurePose(
	figure: Figure,
	doing: Doing,
	t: number,
	seed = 0,
	manner: Manner = {}
): Pose {
	const { look, body } = figure;
	const b = BODIES[look.body];
	const idle = look.idle ?? 'easy';
	const { way = 0, mixed = false } = manner;
	if (doing === 'talk') return speechPose(figure, t, seed, way, manner.say ?? 1);
	if (doing === 'lean' || doing === 'rail') return leanPose(figure, doing, t, seed);
	const g = manner.gait ?? walkOf(idle, way, seed, mixed)[1];
	const phase = manner.phase ?? (t * g.rate + seed * 0.37) % 1;
	const pose =
		doing === 'walk'
			? walkPose(body, g, phase, t, seed)
			: doing === 'sit'
				? sitPose(t, seed)
				: stancePose(STANCES[STANCE_FOR[idle] ?? EASY[seed % EASY.length]], t, seed);
	const hold = (side: 'L' | 'R', { at, grip, close }: Hold): void => {
		const { arm, fore } = reach(body, side, at, close);
		pose[`arm${side}`] = arm;
		pose[`fore${side}`] = fore;
		pose[`hand${side}`] = {};
		pose[`grip${side}`] = { z: -grip };
	};
	const add = (bone: 'chest' | 'head', { x = 0, y = 0 }: Turn): void => {
		const now = pose[bone] ?? {};
		pose[bone] = { ...now, x: (now.x ?? 0) + x, y: (now.y ?? 0) + y };
	};
	if (doing === 'sit') {
		const kind = SIT_FOR[idle] ?? seed % SITS.length;
		const { lean, curl = 0, turn } = SITS[kind];
		const tip = 0.35 * lean - curl;
		if (kind !== seed % SITS.length) Object.assign(pose, sitPose(t, kind));
		// Places in the room, taken back to the upright chest the arms reach from.
		boneTurn(_frame, body, 'chest', { x: lean - tip, y: turn });
		_frame.premultiply(boneTurn(new THREE.Matrix4(), body, 'hips', { x: tip })).invert();
		const place = (side: 'L' | 'R', at: V3, grip: number): void =>
			hold(side, {
				at: _v
					.set(...at)
					.applyMatrix4(_frame)
					.toArray() as V3,
				grip
			});
		/** On top of a thigh, so far across and forward. */
		const lap = (x: number, z: number): V3 => [x, 0.908 + 0.083 * b.limbs - 0.09 * z, z];
		if (idle === 'cane') {
			place('R', [-0.03, 1.09, 0.53], 86);
			place('L', [0.025, 1.105, 0.51], 52);
		} else if (idle === 'basket') {
			// A hand on its handle.
			place('L', [armX(b) + 0.18, 1.06, 0.03], 84);
			place('R', lap(-0.1, 0.32), 26);
		} else if (kind === 0) {
			place('L', [0.04, 0.99, 0.55], 46);
			place('R', [-0.035, 0.975, 0.57], 38);
		} else if (kind === 1) {
			place('L', lap(0.13, 0.3), 26);
			place('R', lap(-0.09, 0.27), 26);
		} else if (kind === 2) {
			place('L', [0.3, 0.828, -0.1], 0);
			place('R', lap(-0.1, 0.3), 26);
		} else if (kind === 4) {
			place('L', [0.03, 1.06, 0.33], 30);
			place('R', [-0.04, 1.075, 0.35], 24);
		} else if (kind === 5) {
			place('L', [0.27, 0.826, 0.1], 0);
			place('R', lap(-0.12, 0.3), 26);
		} else if (kind === 6) {
			place('L', [0.42, 1.2, 0.3], -4);
			place('R', lap(-0.1, 0.3), 26);
			pose.foreL = { ...pose.foreL, x: (pose.foreL?.x ?? 0) + 9 * Math.sin(t * 2.3 + seed) };
		} else {
			place('L', lap(0.115, 0.25), 26);
			place('R', lap(-0.115, 0.33), 26);
		}
		// A basket stands on the bench.
		if (idle === 'basket') pose.down = [0.2, 0.31, 0.02];
		return pose;
	}
	const habit = habitOf(idle, b);
	if (doing === 'stand') {
		if (habit.left) hold('L', habit.left);
		if (habit.right) hold('R', habit.right);
		if (habit.head) {
			// Eyes on what the hands are doing.
			pose.head = { ...pose.head, y: 0.25 * (pose.head?.y ?? 0) };
			add('head', habit.head);
		}
	} else {
		// Out walking, only what must be held is held.
		const free = { L: habit.walking !== 'left', R: habit.walking !== 'right' };
		if (!free.L && habit.left) hold('L', habit.left);
		if (!free.R && habit.right)
			hold(
				'R',
				idle === 'cane' ? { at: [-shell(b, 0.95).rx - 0.05, 0.99, 0.2], grip: 86 } : habit.right
			);
		// The cane goes forward with the left foot.
		if (idle === 'cane')
			pose.armR = { ...pose.armR, x: (pose.armR?.x ?? 0) + 8 * Math.cos(phase * TAU) };
		const low = shell(b, 0.95);
		if (g.hands === 'behind' && free.L && free.R) {
			hold('L', { at: [0.035, 0.98, low.z - low.rz - 0.05], grip: 40 });
			hold('R', { at: [-0.035, 0.965, low.z - low.rz - 0.075], grip: 40 });
		} else if (g.hands === 'pockets' && free.L && free.R) {
			for (const [side, k] of [
				['L', 1],
				['R', -1]
			] as const) {
				hold(side, { at: [k * (low.rx - 0.012), 0.93, 0.075], grip: 16 });
				// They still give a little with the step.
				pose[`arm${side}`] = {
					...pose[`arm${side}`],
					x: (pose[`arm${side}`]?.x ?? 0) - 3 * k * Math.cos(phase * TAU)
				};
			}
		} else if (g.hands === 'device' && free.L) hold('L', { at: [-0.02, 1.2, 0.3], grip: 30 });
		else if (g.hands === 'wave' && free.R) {
			// Up it goes every few seconds, a few waves, and down again.
			const into = (t + seed * 1.7) % 5.2;
			const up = smooth(0, 0.55, into) * smooth(2.7, 2.1, into);
			const swung = { arm: pose.armR, fore: pose.foreR };
			hold('R', { at: [-0.33, 1.63, 0.16], grip: -4 });
			pose.armR = blendTurn(swung.arm, pose.armR, up);
			pose.foreR = blendTurn(swung.fore, pose.foreR, up);
			pose.gripR = blendTurn({}, { z: 4 }, up);
			pose.foreR.z = (pose.foreR.z ?? 0) + 17 * up * Math.sin(into * 13);
			add('head', { y: -9 * up, x: -3 * up });
		}
	}
	if (habit.chest) add('chest', habit.chest);
	return pose;
}

/**
 * Somebody talking: from one gesture into the next, the weight going from foot to foot, the knees and head keeping time.
 * Whatever must be held stays held.
 */
function speechPose(figure: Figure, t: number, seed: number, way: number, say: number): Pose {
	const { look, body } = figure;
	const idle = look.idle ?? 'easy';
	const pose = figurePose(figure, 'stand', t, seed);
	const { now, before, share, life } = speechAt(idle, t, seed, way);
	const busy = { basket: 'L', strap: 'R', sling: 'R', cane: 'R' }[idle as string];
	type Arm = { arm: Turn; fore: Turn; grip: Turn };
	type Moment = { L: Arm; R: Arm; chest: Turn; head: Turn; dip: number };
	const moment = (phrase: Phrase): Moment => {
		const { said, mirrored, share: part, size } = phrase;
		const since = phrase.since * phrase.pace;
		const own = (side: 'L' | 'R'): Arm => ({
			arm: pose[`arm${side}`] ?? {},
			fore: pose[`fore${side}`] ?? {},
			grip: pose[`grip${side}`] ?? {}
		});
		// Listening: a nod now and then.
		const nods = 5 * smooth(0.5, 1, Math.sin(t * 0.9 + seed)) * Math.sin(t * 8);
		const still: Moment = { L: own('L'), R: own('R'), chest: {}, head: { x: nods }, dip: 0 };
		if (!said) return still;
		const g: Gesture = GESTURES[said];
		const near: Gesture = GESTURES[phrase.towards];
		const first = busy ? (busy === 'L' ? 'R' : 'L') : mirrored ? 'R' : 'L';
		const [sign, second] = first === 'L' ? [1, 'R' as const] : [-1, 'L' as const];
		const arm = (side: 'L' | 'R', path: Gesture['one'], also = path, late = 0): Arm => {
			const k = side === 'L' ? 1 : -1;
			const s = size * strokeAt(g, since, life, late);
			const along = ({ from, to, grip }: Gesture['one']): Arm => {
				const [a, b] = [from, to].map(([x, y, z]) => reach(body, side, [k * x, y, z]));
				return {
					arm: blendTurn(a.arm, b.arm, s),
					fore: blendTurn(a.fore, b.fore, s),
					grip: { z: -grip }
				};
			};
			const [plain, leant] = [along(path), along(also)];
			return {
				arm: blendTurn(plain.arm, leant.arm, part),
				fore: blendTurn(plain.fore, leant.fore, part),
				grip: plain.grip
			};
		};
		const s = strokeAt(g, since, life);
		const calm = idle === 'cane' ? 0.3 : 1;
		return {
			...still,
			[first]: arm(first, g.one, near.one),
			...(g.other &&
				!busy && {
					[second]: arm(second, g.other, near.other, g.apart ? 0.5 : 0)
				}),
			chest: {
				x: calm * life * (g.lean ?? 0) * (0.55 + 0.45 * s),
				y: calm * life * sign * (g.turn ?? 0) * (s - 0.35)
			},
			head: { x: life * (g.nod ?? 0) * (s - 0.4), z: -sign * (g.tip ?? 0) },
			dip: (g.dip ?? 0.005) * life * (1 - s)
		};
	};
	const [was, is] = [moment(before), moment(now)];
	for (const side of ['L', 'R'] as const) {
		if (side === busy) continue;
		for (const part of ['arm', 'fore', 'grip'] as const) {
			const bone = `${part}${side}` as const;
			pose[bone] = blendTurn(pose[bone], blendTurn(was[side][part], is[side][part], share), say);
		}
	}
	const plus = (a: Turn = {}, b: Turn): Turn => ({
		x: (a.x ?? 0) + say * (b.x ?? 0),
		y: (a.y ?? 0) + say * (b.y ?? 0),
		z: (a.z ?? 0) + say * (b.z ?? 0)
	});
	pose.chest = plus(pose.chest, blendTurn(was.chest, is.chest, share));
	pose.head = plus(pose.head, blendTurn(was.head, is.head, share));
	// The weight wanders from foot to foot, and settles on each.
	const lean = Math.sin(t * 0.8 * life + seed * 2.1);
	const over = Math.sign(lean) * Math.min(1, 1.6 * Math.abs(lean));
	const calm = idle === 'cane' ? 0.35 : 1;
	const dip = 0.008 + mix(was.dip, is.dip, share);
	shiftHips(body, pose, { y: 5 * say * calm * over, z: -1.5 * say * calm * over }, [
		0.024 * say * calm * over,
		-dip * say,
		0
	]);
	pose.chest = plus(pose.chest, { z: 1.8 * calm * over });
	return pose;
}

/** Where every bone of a posed body is, before its size and the ground. */
function worldOf(body: Body, pose: Pose): Record<Bone, THREE.Matrix4> {
	const { joints } = body;
	const world = {} as Record<Bone, THREE.Matrix4>;
	for (const bone of BONES) {
		const parent = PARENT[bone];
		if (bone === 'held' || bone === 'hung') {
			// Carried along by the arm, but it stays upright.
			const j = joints[bone];
			if (bone === 'hung' && pose.down) _v.set(...pose.down);
			else _v.copy(j).applyMatrix4(world[parent!]).sub(j);
			world[bone] = new THREE.Matrix4().makeTranslation(_v.x, _v.y, _v.z);
			continue;
		}
		const m = boneTurn(new THREE.Matrix4(), body, bone, pose[bone] ?? {});
		if (!parent && pose.at) m.premultiply(_t.makeTranslation(...pose.at));
		world[bone] = parent ? m.premultiply(world[parent]) : m;
	}
	return world;
}

const treads = new Map<BodyKind, THREE.Vector3[]>();
/** The undersides of both feet, in the rest pose. */
function treadsOf(body: Body): THREE.Vector3[] {
	const known = treads.get(body.kind);
	if (known) return known;
	const all: THREE.Vector3[] = [];
	for (let i = 0; i < body.solid.points; i++)
		if ((body.weights[i].footL ?? 0) > 0.95 && body.rest[i * 3 + 1] < 0.02)
			all.push(new THREE.Vector3().fromArray(body.rest, i * 3));
	treads.set(body.kind, all);
	return all;
}

/** Numbers that boneRows() writes for one person: three rows of four for each bone. */
export const BONE_FLOATS = BONES.length * 12;
/**
 * The same pose for the graphics chip to carry out: each bone's matrix, by rows, with the person's size in it and their
 * feet on the ground. Skirts and aprons only follow the bones here; poseFigure() also lays them over the legs.
 */
export function boneRows({ body, scale }: Figure, pose: Pose, out: Float32Array, from = 0): void {
	const world = worldOf(body, pose);
	let low = 0;
	if (!pose.planted) {
		low = Infinity;
		for (const p of treadsOf(body)) {
			for (const [bone, side] of [
				['footL', 1],
				['footR', -1]
			] as const) {
				const e = world[bone].elements;
				low = Math.min(low, e[1] * side * p.x + e[5] * p.y + e[9] * p.z + e[13]);
			}
		}
	}
	BONES.forEach((bone, n) => {
		const e = world[bone].elements;
		for (let row = 0; row < 3; row++)
			for (let k = 0; k < 4; k++)
				out[from + n * 12 + row * 4 + k] =
					scale * (e[k * 4 + row] - (row === 1 && k === 3 ? low : 0));
	});
}

/** Move `figure` into `pose`, standing on (or sitting above) y = 0, points and normals both. */
export function poseFigure(figure: Figure, pose: Pose): void {
	const { body, scale, rest, normals, pulls } = figure;
	const { joints } = body;
	const out = figure.geometry.getAttribute('position').array as Float32Array;
	const facing = figure.geometry.getAttribute('normal').array as Float32Array;
	const world = worldOf(body, pose);
	const m = BONES.map((bone) => world[bone].elements);
	let low = Infinity;
	for (let i = 0; i < pulls.starts.length - 1; i++) {
		const [px, py, pz] = [rest[i * 3], rest[i * 3 + 1], rest[i * 3 + 2]];
		const [nx, ny, nz] = [normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2]];
		let [x, y, z, u, v, w] = [0, 0, 0, 0, 0, 0];
		for (let k = pulls.starts[i]; k < pulls.starts[i + 1]; k++) {
			const e = m[pulls.bones[k]];
			const share = pulls.weights[k];
			x += share * (e[0] * px + e[4] * py + e[8] * pz + e[12]);
			y += share * (e[1] * px + e[5] * py + e[9] * pz + e[13]);
			z += share * (e[2] * px + e[6] * py + e[10] * pz + e[14]);
			u += share * (e[0] * nx + e[4] * ny + e[8] * nz);
			v += share * (e[1] * nx + e[5] * ny + e[9] * nz);
			w += share * (e[2] * nx + e[6] * ny + e[10] * nz);
		}
		out[i * 3] = x * scale;
		out[i * 3 + 1] = y * scale;
		out[i * 3 + 2] = z * scale;
		facing[i * 3] = u;
		facing[i * 3 + 1] = v;
		facing[i * 3 + 2] = w;
		// The feet stand on the ground, whatever hangs lower.
		if (i < figure.solid && y * scale < low) low = y * scale;
	}
	for (let i = 1; i < out.length; i += 3) out[i] -= low;
	if (figure.look.apron && (pose.thighL?.x ?? 0) < 60) {
		// An apron rides over whichever leg comes forward.
		const at = (bone: Bone, parent: Bone): THREE.Vector3 =>
			joints[bone]
				.clone()
				.applyMatrix4(world[parent])
				.multiplyScalar(scale)
				.sub(_v.set(0, low, 0));
		const legs = [
			[at('thighL', 'hips'), at('shinL', 'thighL'), at('footL', 'shinL')],
			[at('thighR', 'hips'), at('shinR', 'thighR'), at('footR', 'shinR')]
		];
		const round = 0.115 * BODIES[body.kind].limbs * scale;
		const [from, to] = figure.cloth;
		for (let i = from; i < to; i++) {
			const [x, y, z] = [out[i * 3], out[i * 3 + 1], out[i * 3 + 2]];
			if (z < 0) continue;
			for (const [hip, knee, ankle] of legs) {
				const [a, b] = y > knee.y ? [hip, knee] : [knee, ankle];
				const t = clamp01((a.y - y) / (a.y - b.y || 1));
				const off = (x - mix(a.x, b.x, t)) / round;
				if (Math.abs(off) < 1)
					out[i * 3 + 2] = Math.max(
						out[i * 3 + 2],
						mix(a.z, b.z, t) + round * Math.sqrt(1 - off * off)
					);
			}
		}
	}
	// The seat is just under the thighs.
	const seat = (_v.copy(joints.thighL).applyMatrix4(world.hips).y - 0.088) * scale - low;
	figure.seatY = seat;
	if ((pose.thighL?.x ?? 0) > 60) {
		// Cloth lies on the bench instead of passing through it.
		const [from, to] = figure.cloth;
		for (let i = from; i < to; i++)
			if (out[i * 3 + 2] < 0.27 * scale) out[i * 3 + 1] = Math.max(out[i * 3 + 1], seat + 0.004);
		// And clear of the thighs, from the lap to the knees.
		for (let i = from; i < to; i++)
			if (out[i * 3 + 2] > 0.12 * scale && out[i * 3 + 1] > seat + 0.06)
				out[i * 3 + 1] += 0.02 * scale;
		for (let i = from; i < to; i++) {
			const [x, y, z] = [out[i * 3], out[i * 3 + 1], out[i * 3 + 2]];
			if (!figure.look.skirt && !figure.look.apron) {
				// The tails of a coat fall open and lie beside the legs.
				if (z < 0.04 * scale) continue;
				out[i * 3] = Math.sign(x) * Math.max(Math.abs(x), 0.215 * scale);
				out[i * 3 + 1] = mix(y, seat + 0.03, 0.75);
				out[i * 3 + 2] = mix(z, 0.1 * scale, 0.6);
			} else {
				if (figure.look.apron) {
					// An apron lies along the thighs, falls off either side, and hangs straight down past the knees.
					const [hip, knee] = [joints.thighL, joints.shinL].map((p, q) =>
						new THREE.Vector3()
							.copy(p)
							.applyMatrix4(q ? world.thighL : world.hips)
							.multiplyScalar(scale)
					);
					// Its waistband stays at the waist; from there it is one flat sheet, so its hem is straight.
					const down = Math.max(0, 1.02 - rest[i * 3 + 1]);
					const lie = smooth(0.01, 0.06, rest[i * 3 + 2]) * smooth(0.02, 0.13, down);
					const edge = knee.z + 0.1 * scale;
					const far = hip.z + (0.09 + 1.1 * down) * scale;
					const over = Math.max(0, far - edge);
					const along = clamp01((far - hip.z) / (knee.z - hip.z));
					const lap = mix(hip.y, knee.y, along) - low + 0.1 * scale;
					const off = over ? 0 : Math.max(0, Math.abs(x) - 0.17 * scale);
					out[i * 3] = Math.sign(x) * Math.min(Math.abs(x), 0.215 * scale);
					out[i * 3 + 1] = mix(y, lap - over - 1.3 * off, lie);
					out[i * 3 + 2] = mix(z, far - over * 0.94, lie);
					continue;
				}
				// A skirt bends down over the knees.
				const past = Math.max(0, z - 0.53 * scale);
				out[i * 3 + 1] += 0.024 * scale * smooth(0.2, 0.4, z / scale) - 1.5 * past;
				out[i * 3 + 2] -= 0.4 * past;
			}
		}
	}
}
