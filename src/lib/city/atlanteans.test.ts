import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FIRST_CAST, mixLook } from './atlanteanLooks.ts';
import { RECTS, TEXTURE_SIZE, paintLook, wears, type BodyKind } from './atlanteanPaint.ts';
import { ALL_WALKS, WALKS, strideOf } from './atlanteanMotion.ts';
import {
	BODIES,
	bodyOf,
	figurePose,
	makeFigure,
	poseFigure,
	walkFor,
	walkPose
} from './atlanteans.ts';

const kinds = Object.keys(BODIES) as BodyKind[];
const crowd = Array.from({ length: 24 }, (_, i) => mixLook(i));

test('there are four bodies, laid out alike so any paint fits any of them', () => {
	assert.equal(kinds.length, 4);
	const [first, ...others] = kinds.map(bodyOf);
	for (const body of others) {
		assert.deepEqual(body.uvs, first.uvs);
		assert.deepEqual(body.index, first.index);
	}
});

test('nobody takes more than 2,400 triangles close up, and most take fewer than 2,150', () => {
	const counts = [...FIRST_CAST, ...crowd].map(
		(look) => makeFigure(look).geometry.index!.count / 3
	);
	assert.ok(Math.max(...counts) <= 2400, `the most: ${Math.max(...counts)}`);
	assert.ok(
		counts.sort((a, b) => a - b)[counts.length >> 1] < 2150,
		`the middle: ${counts[counts.length >> 1]}`
	);
});

test('every point faces somewhere: one that does not is an invalid pixel, which the night glow spreads over the page', () => {
	for (const look of [...FIRST_CAST, ...crowd]) {
		const { normals } = makeFigure(look);
		for (let i = 0; i < normals.length; i += 3) {
			const long = Math.hypot(normals[i], normals[i + 1], normals[i + 2]);
			assert.ok(Math.abs(long - 1) < 0.01, `point ${i / 3}: ${long}`);
		}
	}
});

test('a layer is left out only when its paint is all see-through', () => {
	for (const look of [...FIRST_CAST, ...crowd]) {
		const paint = paintLook(look);
		for (const { name, part } of bodyOf(look.body).layers) {
			// Two shapes can share a part of the texture; one of them shows it.
			const twins = bodyOf(look.body).layers.filter((l) => l.part === part);
			if (name === 'wide') continue;
			const [x, y, w, h] = RECTS[part];
			let seen = false;
			for (let j = y; j < y + h; j++)
				for (let i = x; i < x + w; i++) seen ||= paint[(j * TEXTURE_SIZE + i) * 4 + 3] > 0;
			assert.equal(
				twins.some((l) => wears(look, l.name)),
				seen,
				`${look.id}: ${part}`
			);
		}
	}
});

test('the faces of the body point outwards', () => {
	for (const kind of kinds) {
		const { index, rest, solid } = bodyOf(kind);
		let volume = 0;
		const p = (i: number, k: number): number => rest[index[i] * 3 + k];
		for (let t = 0; t < solid.index; t += 3)
			volume +=
				(p(t, 0) * (p(t + 1, 1) * p(t + 2, 2) - p(t + 1, 2) * p(t + 2, 1)) +
					p(t, 1) * (p(t + 1, 2) * p(t + 2, 0) - p(t + 1, 0) * p(t + 2, 2)) +
					p(t, 2) * (p(t + 1, 0) * p(t + 2, 1) - p(t + 1, 1) * p(t + 2, 0))) /
				6;
		assert.ok(volume > 0.03 && volume < 0.12, `${kind}: ${volume} cubic metres`);
	}
});

test('everyone holds together in every pose, with their feet on the ground', () => {
	for (const look of [...FIRST_CAST, ...crowd]) {
		const figure = makeFigure(look);
		for (const name of ['stand', 'walk', 'talk', 'sit'] as const) {
			poseFigure(figure, figurePose(figure, name, 1.3, 2));
			const at = figure.geometry.getAttribute('position').array;
			let [low, high] = [Infinity, -Infinity];
			for (let i = 1; i < figure.solid * 3; i += 3) {
				low = Math.min(low, at[i]);
				high = Math.max(high, at[i]);
			}
			assert.ok(Math.abs(low) < 1e-5, `${look.id} ${name} stands at ${low}`);
			assert.ok(high > (name === 'sit' ? 1.05 : 1.5) && high < 2, `${look.id} ${name}: ${high} m`);
			if (name === 'sit')
				assert.ok(figure.seatY! > 0.33 && figure.seatY! < 0.52, `${look.id}: seat ${figure.seatY}`);
		}
	}
});

test('no two parts of the texture overlap or leave it', () => {
	const taken = new Uint8Array(TEXTURE_SIZE * TEXTURE_SIZE);
	for (const [part, [x, y, w, h]] of Object.entries(RECTS)) {
		assert.ok(x + w <= TEXTURE_SIZE && y + h <= TEXTURE_SIZE, part);
		for (let j = y; j < y + h; j++)
			for (let i = x; i < x + w; i++) assert.equal(taken[j * TEXTURE_SIZE + i]++, 0, part);
	}
});

test('the same person is painted the same way twice, and 24 passers-by all differ', () => {
	assert.deepEqual(paintLook(FIRST_CAST[0]), paintLook(FIRST_CAST[0]));
	const looks = crowd.map(({ skin, hair, top, legs, tide }) =>
		JSON.stringify({ skin, hair, top, legs, tide })
	);
	assert.equal(new Set(looks).size, 24);
});

test('nobody bounces as they walk: one soft rise a step, and planted feet that do not slide', () => {
	const steps = 96;
	for (const name of [...ALL_WALKS, 'cane'] as const) {
		const g = WALKS[name];
		for (const look of FIRST_CAST.slice(0, 4)) {
			const figure = makeFigure(look);
			const at = figure.geometry.getAttribute('position').array;
			const of = (bone: 'hips' | 'footL'): number[] =>
				figure.body.weights.flatMap((w, i) =>
					i < figure.solid && (w[bone] ?? 0) > 0.95 ? [i] : []
				);
			const [hips, foot] = [of('hips'), of('footL')];
			const high: number[] = [];
			const drift: number[] = [];
			const before = new Float32Array(at.length);
			for (let k = 0; k <= steps; k++) {
				poseFigure(figure, walkPose(figure.body, g, (k / steps) % 1));
				high.push(hips.reduce((s, i) => s + at[i * 3 + 1], 0) / hips.length);
				// Whatever touches the ground goes back at the speed of the walk.
				const down = foot.filter((i) => at[i * 3 + 1] < 0.002 && before[i * 3 + 1] < 0.002);
				if (k && k < 0.55 * steps && down.length) {
					const moved =
						down.reduce((s, i) => s + at[i * 3 + 2] - before[i * 3 + 2], 0) / down.length;
					drift.push(Math.abs(moved + (strideOf(g) * figure.scale) / steps));
				}
				before.set(at);
			}
			const range = Math.max(...high) - Math.min(...high);
			assert.ok(range < 0.034, `${name}, ${look.id}: hips travel ${range}`);
			let turns = 0;
			for (let k = 1; k < steps; k++)
				if ((high[k] - high[k - 1]) * (high[(k % steps) + 1] - high[k]) < -1e-12) turns++;
			assert.ok(turns <= 4, `${name}, ${look.id}: hips change direction ${turns} times`);
			assert.ok(Math.max(...drift) < 0.004, `${name}, ${look.id}: slides ${Math.max(...drift)}`);
		}
	}
});

test('talk flows: no jumps between gestures, and a crowd that walks differently', () => {
	for (const look of FIRST_CAST) {
		const figure = makeFigure(look);
		const at = figure.geometry.getAttribute('position').array;
		const before = new Float32Array(at.length);
		let most = 0;
		for (let k = 0; k < 400; k++) {
			poseFigure(figure, figurePose(figure, 'talk', 3 + k / 60, 2));
			if (k)
				for (let i = 0; i < figure.solid * 3; i += 3)
					most = Math.max(
						most,
						Math.hypot(at[i] - before[i], at[i + 1] - before[i + 1], at[i + 2] - before[i + 2])
					);
			before.set(at);
		}
		assert.ok(most > 0.008 && most < 0.075, `${look.id}: fastest point ${most} m a frame`);
	}
	const walks = crowd.map((look, i) => walkFor(makeFigure(look), i, { mixed: true }).name);
	assert.ok(new Set(walks).size >= 8, walks.join());
});
