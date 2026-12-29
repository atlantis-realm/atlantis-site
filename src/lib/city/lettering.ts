// The "Welcome to Atlantis" lettering as kintsugi: pale veined marble, broken
// and mended with raised seams of gold. All of it is drawn in the material's own
// shader from world position, so it needs no pictures and no draw calls. At
// night a warm lamp and the water's blue light the letters, and the gold glows
// with a slow shimmer that stops with the scene clock (reduced motion).

import * as THREE from 'three';

/** The export's material for the lettering. */
export const TEXT_MATERIAL = 'HERO_TextPale';
/** Up along the leaning letters, in world space: the patterns lie in this plane, the seams run straight through. */
const TEXT_UP = new THREE.Vector3(0, 0.263, -0.965);
/** Size of the broken pieces, and the half width of the seams (m). */
const SHARD_M = 0.95;
const SEAM_M = 0.024;
/** The gold's glow at full night: a deep gold, kept short of white by the tone mapping. */
const SEAM_GLOW = 1.35;

export type Lettering = {
	setNight(night: number): void;
	setTime(t: number): void;
	/** The letters have been moved: `moved` takes them from where the export put them to where they are now. */
	setMoved(moved: THREE.Matrix4): void;
};

/** Noise and cracks for mended marble, shared with the tide garden's lip (tideGarden.ts). */
export const KINTSUGI_GLSL = /* glsl */ `
vec2 textHash( vec2 p ) {
	vec3 q = fract( p.xyx * vec3( 0.1031, 0.103, 0.0973 ) );
	q += dot( q, q.yzx + 33.33 );
	return fract( ( q.xx + q.yz ) * q.zy );
}
float textNoise( vec2 p ) {
	vec2 i = floor( p ), f = fract( p );
	f = f * f * ( 3.0 - 2.0 * f );
	return mix( mix( textHash( i ).x, textHash( i + vec2( 1.0, 0.0 ) ).x, f.x ),
		mix( textHash( i + vec2( 0.0, 1.0 ) ).x, textHash( i + 1.0 ).x, f.x ), f.y );
}
float textFbm( vec2 p ) {
	return 0.5 * textNoise( p ) + 0.3 * textNoise( p * 2.1 + 7.3 ) + 0.2 * textNoise( p * 4.3 + 1.9 );
}
// Distance from p to the nearest border between the broken pieces, in pieces.
float textCrack( vec2 p ) {
	vec2 n = floor( p ), f = fract( p ), near = vec2( 0.0 ), cell = vec2( 0.0 );
	float best = 8.0;
	for ( int j = -1; j <= 1; j ++ ) for ( int i = -1; i <= 1; i ++ ) {
		vec2 g = vec2( float( i ), float( j ) );
		vec2 r = g + textHash( n + g ) - f;
		float d = dot( r, r );
		if ( d < best ) { best = d; near = r; cell = g; }
	}
	best = 8.0;
	for ( int j = -2; j <= 2; j ++ ) for ( int i = -2; i <= 2; i ++ ) {
		vec2 g = cell + vec2( float( i ), float( j ) );
		vec2 r = g + textHash( n + g ) - f - near;
		if ( dot( r, r ) > 1e-5 ) best = min( best, dot( near + 0.5 * r, normalize( r ) ) );
	}
	return best;
}
`;

const PARS = /* glsl */ `
varying vec3 vTextPos;
uniform mat4 textHome;
uniform float textNight;
uniform float textTime;
${KINTSUGI_GLSL}`;

const COLOR_MAIN = /* glsl */ `
#include <color_fragment>
vec2 textP = vec2( vTextPos.x, dot( vTextPos, vec3( ${TEXT_UP.toArray().join(', ')} ) ) );
vec2 textBend = vec2( textFbm( textP * 1.3 ), textFbm( textP * 1.3 + 31.0 ) ) - 0.5;
float textEdge = textCrack( ( textP + 0.55 * textBend ) / ${SHARD_M.toFixed(2)} ) * ${SHARD_M.toFixed(2)};
// The seams swell and thin out along their length.
float textWide = ${SEAM_M.toFixed(3)} * ( 0.6 + 0.8 * textNoise( textP * 2.3 + 11.0 ) );
float textAA = max( fwidth( textEdge ), 1e-4 );
float textGold = 1.0 - smoothstep( textWide - textAA, textWide + textAA, textEdge );
// Hairline cracks branch off here and there.
float textHair = textCrack( ( textP + 0.3 * textBend ) / 0.42 + 40.0 ) * 0.42;
float textHairAA = max( fwidth( textHair ), 1e-4 );
float textSome = smoothstep( 0.5, 0.62, textNoise( textP * 0.9 + 23.0 ) );
textGold = max( textGold, 0.85 * textSome * ( 1.0 - smoothstep( 0.008 - textHairAA, 0.008 + textHairAA, textHair ) ) );
float textVein = pow( 1.0 - abs( 2.0 * textFbm( textP * vec2( 1.1, 1.9 ) + 1.6 * textBend + 3.0 ) - 1.0 ), 9.0 );
float textFine = pow( 1.0 - abs( 2.0 * textFbm( textP * 3.4 + 2.4 * textBend + 19.0 ) - 1.0 ), 14.0 );
vec3 textMarble = mix( vec3( 0.9, 0.875, 0.83 ), vec3( 0.36, 0.41, 0.46 ), 0.55 * textVein + 0.28 * textFine );
diffuseColor.rgb *= mix( textMarble / vec3( 0.92, 0.9, 0.85 ), vec3( 1.05, 0.58, 0.14 ), textGold );
`;

const NORMAL_MAIN = /* glsl */ `
#include <normal_fragment_maps>
{
	// The gold stands a little proud of the marble.
	float h = 0.35 * ${SEAM_M.toFixed(3)} * ( 1.0 - smoothstep( 0.0, 1.6 * textWide, textEdge ) );
	vec3 px = dFdx( - vViewPosition ), py = dFdy( - vViewPosition );
	vec3 r1 = cross( py, normal ), r2 = cross( normal, px );
	float det = dot( px, r1 );
	vec3 grad = sign( det ) * ( dFdx( h ) * r1 + dFdy( h ) * r2 );
	normal = normalize( abs( det ) * normal - grad );
}
`;

const GLOW_MAIN = /* glsl */ `
#include <emissivemap_fragment>
if ( textNight < 1.0 ) {
	// By day the low sun misses the bottom of the shaft; light off the plaza's marble finds the letters instead.
	vec3 n = mat3( textHome ) * inverseTransformDirection( normal, viewMatrix );
	float sky = 0.25 + 0.75 * max( dot( n, normalize( vec3( 0.45, 0.8, 0.4 ) ) ), 0.0 );
	totalEmissiveRadiance += diffuseColor.rgb * vec3( 1.0, 0.92, 0.78 ) * ( 0.95 * sky * ( 1.0 - textNight ) );
}
if ( textNight > 0.0 ) {
	vec3 n = mat3( textHome ) * inverseTransformDirection( normal, viewMatrix );
	float lamp = max( dot( n, normalize( vec3( - 0.45, 0.8, 0.5 ) ) ), 0.0 );
	float pool = max( dot( n, normalize( vec3( 0.7, - 0.15, 0.7 ) ) ), 0.0 );
	vec3 lit = vec3( 1.0, 0.76, 0.5 ) * 0.78 * lamp + vec3( 0.1, 0.5, 0.62 ) * 0.55 * pool;
	totalEmissiveRadiance += diffuseColor.rgb * lit * textNight;
	float shimmer = 0.72 + 0.28 * sin( 1.1 * textP.x + 0.7 * textP.y - 0.9 * textTime );
	totalEmissiveRadiance += vec3( 1.0, 0.4, 0.05 ) * ( textGold * shimmer * ${SEAM_GLOW.toFixed(2)} * textNight );
}
`;

/** Turn the lettering under `root` into kintsugi marble; null when the export has none. Call before the street light. */
export function createLettering(root: THREE.Object3D): Lettering | null {
	const uniforms = {
		textNight: { value: 0 },
		textTime: { value: 0 },
		/** Back to where the export put them: the marble and its light are drawn as if they still lay there. */
		textHome: { value: new THREE.Matrix4() }
	};
	let found = false;
	root.traverse((obj) => {
		const m = (obj as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined;
		if (!m || m.name !== TEXT_MATERIAL || !m.isMeshStandardMaterial) return;
		found = true;
		m.onBeforeCompile = (shader) => {
			Object.assign(shader.uniforms, uniforms);
			shader.vertexShader =
				'varying vec3 vTextPos;\nuniform mat4 textHome;\n' +
				shader.vertexShader.replace(
					'#include <project_vertex>',
					'#include <project_vertex>\nvTextPos = ( textHome * modelMatrix * vec4( transformed, 1.0 ) ).xyz;'
				);
			shader.fragmentShader =
				PARS +
				shader.fragmentShader
					.replace('#include <color_fragment>', COLOR_MAIN)
					.replace(
						'#include <roughnessmap_fragment>',
						'#include <roughnessmap_fragment>\nroughnessFactor = mix( 0.32, 0.24, textGold );'
					)
					.replace(
						'#include <metalnessmap_fragment>',
						'#include <metalnessmap_fragment>\nmetalnessFactor = 0.5 * textGold;'
					)
					.replace('#include <normal_fragment_maps>', NORMAL_MAIN)
					.replace('#include <emissivemap_fragment>', GLOW_MAIN);
		};
		m.customProgramCacheKey = () => 'lettering';
		m.needsUpdate = true;
	});
	if (!found) return null;
	return {
		setNight(night) {
			uniforms.textNight.value = night;
		},
		setTime(t) {
			uniforms.textTime.value = t;
		},
		setMoved(moved) {
			uniforms.textHome.value.copy(moved).invert();
		}
	};
}
