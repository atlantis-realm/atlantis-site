import * as THREE from 'three';
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {
	EASE_RATE,
	EASE_SNAP_DROP,
	HERO_FRAME_END,
	HERO_FRAME_START,
	dropEase,
	dropGate,
	dropPose,
	easeToward,
	frameToTime,
	safeFrameFov,
	scrollToFrame,
	UPRIGHT_HALF_TAN,
	UPRIGHT_TILT_DEG,
	uprightness
} from './heroCamera.ts';
import {
	DEFAULT_LOADING,
	PACKAGES,
	createGlbLoader,
	loadPackages,
	type Loading,
	type PackageName,
	type Progress
} from './packages.ts';
import { QUALITY_LEVELS, createQualityMeter, stepsDown, type QualityMeter } from './quality.ts';
import { loadProps, type HeroProps, type Vec3 } from './props.ts';
import { createSky, setSkyMoon, setSkySun, type Sky } from './sky.ts';
import {
	DAY_MIX,
	NIGHT_GLOW_SCALE,
	fadeToward,
	mixMode,
	nightEmissive,
	nightGlow
} from './night.ts';
import {
	LANTERN_HEART_MATERIAL,
	clipInsideHeart,
	createLanternEnergy,
	findLanternHeart,
	heartGlow,
	prepareHeartMaterial,
	setHeart,
	type LanternEnergy
} from './lanternBeam.ts';
import { createBlimps, type Airships } from './blimps.ts';
import { applyWater, setWaterLights, setWaterNight, setWaterTime, waterLights } from './water.ts';
import {
	CONVO_GROUPS,
	IDLE_LEANERS,
	IDLE_LEANERS_MOBILE,
	IDLE_SITTERS,
	IDLE_SITTERS_MOBILE,
	PEOPLE_PER_PATH,
	PEOPLE_PER_PATH_MOBILE,
	WALK_SPEED,
	createPeople,
	type People
} from './people.ts';
import {
	LOOKS,
	LOOKS_MOBILE,
	createAtlanteans,
	disposeAtlanteans,
	makeCast,
	type AtlanteanCast
} from './atlanteanCrowd.ts';
import { createLanternBody, type LanternBody } from './lanternBody.ts';
import { createCityLight, type CityLight } from './cityLight.ts';
import { applyPalette } from './palette.ts';
import { createLettering, type Lettering } from './lettering.ts';
import { createSway, type Sway } from './sway.ts';
import { createTideGarden, type TideGarden } from './tideGarden.ts';
import { createTram, type Tram } from './tram.ts';
import {
	LOOKOUTS,
	STROLL_GROUPS,
	STROLL_GROUPS_MOBILE,
	errandRoutes,
	strollRoute
} from './streetLife.ts';
import { buildOccluders } from './occluder.ts';
import { buildShadowProxy, installShadowLayer } from './shadowProxy.ts';
import {
	createRobots,
	loadRobotAsset,
	type RobotAsset,
	type RobotState,
	type Robots
} from './robot.ts';
import { CART_COUNT, CART_COUNT_MOBILE, createCarts, type Carts } from './carts.ts';
import { createDrones, type DroneState, type Drones } from './drones.ts';
import {
	MINIBOT_TALKERS,
	MINIBOT_WALKERS,
	MINIBOT_WALKERS_MOBILE,
	canMakeMinibots,
	createMinibots,
	type MinibotState,
	type Minibots
} from './minibots.ts';

export const MAX_PIXEL_RATIO = 1.5;
export const HERO_CAMERA_NODE = 'HeroCamera';
export const HERO_CLIP = 'Hero';
export const ROBOT_GLB_URL = '/city/robot.glb';
export const ROBOT_META_URL = '/city/robot_meta.json';
export const OPENING_PITCH_DEG = 3.6;
export const OPENING_AIM_FADE_FRAMES = 60;
/** On an upright phone the camera starts to look further up from this frame on (scrolling down to 1). */
const UPRIGHT_FROM_FRAME = 170;

const SUN_COLOR = 0xffdfa8;
const SUN_INTENSITY = 5.2;
const MOON_COLOR = 0xb4c4ff;
/** The moonlight's rise per metre along the ground. */
const MOON_LIGHT_RISE = 1.2;
const ENV_INTENSITY = 0.54;
const NIGHT_ENV_GAIN = 50;
const SHADOW_HALF_SIZE = 150;
/** The shadow map is centred this far up the avenue (m): nothing behind the camera needs shadows. */
const SHADOW_AHEAD = 85;
const SHADOW_MAP_SIZE = 2048;
/** World area of a shadow-map texel (m2). */
const SHADOW_TEXEL = ((2 * SHADOW_HALF_SIZE) / SHADOW_MAP_SIZE) ** 2;
/** Triangles smaller than this cast no shadow worth drawing; nor do those covering less than the second in the map. */
const SHADOW_MIN_AREA = 3 * SHADOW_TEXEL;
const SHADOW_MIN_COVER = 2 * SHADOW_TEXEL;
const SHADOW_LIGHT_DISTANCE = 600;
/** What closes the well's shaft to the sun: radius, foot and top (m, world), just outside its drum (well.py DRUM). */
const SHAFT_SLEEVE = [13.6, -16.5, 7.5];
const SHADOW_BIAS = -0.0004;
const SHADOW_NORMAL_BIAS = 0.05;
const BLOOM_RADIUS = 0;
const BLOOM_THRESHOLD = 2.0 * NIGHT_GLOW_SCALE;
const BLOOM_MOBILE_SCALE = 0.5;
/** Samples a pixel for smooth edges, before the lighter mode; the phone tried held 60 frames a second at 4. */
const SMOOTHING = 4;
const SMOOTHING_MOBILE = 2;
/** The avenue takes about this many times as long to draw as the opening, which is what gets timed (a rig shows the avenue itself). */
const AVENUE_COST = 1.3;
/** A package that arrives after the opening fades in over this long (ms). */
const ARRIVAL_FADE_MS = 700;

type NightMaterial = {
	material: THREE.MeshStandardMaterial;
	emissive: [number, number, number, number];
};

export type CityHeroOptions = {
	reducedMotion: boolean;
	mobile: boolean;
	rig?: CityRig;
	/** Hold this quality level (0 is full) instead of stepping down when the device can't keep up. */
	quality?: number;
};

export type CityLoadOptions = {
	/** Wait for the whole city, or open on the well and let the rest fade in. */
	loading?: Loading;
	onProgress?: (progress: Progress) => void;
};

/** What a package brings: its model, and with the people their cast and the robots. */
type Arrival = { gltf: GLTF | null; cast: AtlanteanCast | null; robot: RobotAsset | null };

export type CityRigPose = {
	frame: number;
	city: boolean;
};

export interface CityRig {
	pose(camera: THREE.PerspectiveCamera, delta: number): CityRigPose;
	render(
		renderer: THREE.WebGLRenderer,
		camera: THREE.PerspectiveCamera,
		drawCity: () => void
	): void;
	onResize(renderer: THREE.WebGLRenderer, camera: THREE.PerspectiveCamera): void;
}

export type CityHeroMode = 'day' | 'night';

/** `upright` (0 to 1): how far the end view is the phone's (heroCamera.ts uprightness). */
export function safeHalfTanAt(
	frame: number,
	safe: HeroProps['safe_half_tan'],
	upright = 0
): number {
	const u = THREE.MathUtils.clamp(
		(frame - HERO_FRAME_START) / (HERO_FRAME_END - HERO_FRAME_START),
		0,
		1
	);
	const end = safe.f1 + (Math.min(safe.f1, UPRIGHT_HALF_TAN) - safe.f1) * upright;
	return end + (safe.f250 - end) * u;
}

/** The camera's near plane (m). */
const CAMERA_NEAR = 0.8;

export class CityHeroScene {
	private readonly canvas: HTMLCanvasElement;
	private readonly opts: CityHeroOptions;
	private readonly scene = new THREE.Scene();
	private readonly renderer: THREE.WebGLRenderer;
	private readonly timer = new THREE.Timer();
	private readonly sky: Sky;
	private readonly sun: THREE.DirectionalLight;
	private readonly sunColor = new THREE.Color(SUN_COLOR);
	private readonly moonColor = new THREE.Color(MOON_COLOR);
	private readonly sunDir = new THREE.Vector3(0, 1, 0);
	/** Where the moon's light comes from: above the moon in the sky, whose own light would only graze the roofs. */
	private readonly moonLightDir = new THREE.Vector3(0, 1, 0);
	private readonly shadowCentre = new THREE.Vector3();
	private readonly plaza = new THREE.Vector3();
	private readonly eye = new THREE.Vector3();
	private nightMaterials: NightMaterial[] = [];
	private lanternEnergy: LanternEnergy | null = null;
	private lanternBody: LanternBody | null = null;
	private composer: EffectComposer | null = null;
	private bloomPass: UnrealBloomPass | null = null;
	private blimps: Airships | null = null;
	private people: People | null = null;
	private robot: Robots | null = null;
	private drones: Drones | null = null;
	private cityLight: CityLight | null = null;
	private tram: Tram | null = null;
	private carts: Carts | null = null;
	private readonly sways: Sway[] = [];
	private lettering: Lettering | null = null;
	private garden: TideGarden | null = null;
	private minibots: Minibots | null = null;
	private readonly frustum = new THREE.Frustum();
	private readonly viewProjection = new THREE.Matrix4();
	private readonly probe = new THREE.Vector3();
	private readonly inView = (p: Vec3): boolean =>
		this.frustum.containsPoint(this.probe.set(p[0], p[1], p[2]));
	private water: THREE.Material | null = null;
	private readonly shadowProxies: THREE.Mesh[] = [];
	private readonly ready: PackageName[] = [];
	private veil: HTMLCanvasElement | null = null;
	/** Settles when every package stands in the scene (in preload, when load() does). */
	whole: Promise<void> = Promise.resolve();
	private uninstallShadowLayer: (() => void) | null = null;
	private camera: THREE.PerspectiveCamera;
	private mixer: THREE.AnimationMixer | null = null;
	private action: THREE.AnimationAction | null = null;
	private envTarget: THREE.WebGLRenderTarget | null = null;
	private envGain = 1;
	private animationFrameId: number | null = null;
	private destroyed = false;

	private aspect = 16 / 9;
	private frame = HERO_FRAME_END;
	private targetFrame = HERO_FRAME_END;
	private drop = 0;
	private targetDrop = 0;
	private groundY: number | null = null;
	private paused = false;
	private readonly animPos = new THREE.Vector3();
	private readonly animQuat = new THREE.Quaternion();
	private animSaved = false;
	private readonly dropPos = new THREE.Vector3();
	private readonly dropQuat = new THREE.Quaternion();
	private readonly dropEuler = new THREE.Euler(0, 0, 0, 'YXZ');
	private readonly dropMatrix = new THREE.Matrix4();
	private readonly parentInverse = new THREE.Matrix4();
	private readonly dropScale = new THREE.Vector3();
	private motionTime = 0;
	private readonly meter: QualityMeter;
	/** Samples a pixel at full quality, and in use now. */
	private fullSmoothing: number;
	private smoothing: number;
	private mode: CityHeroMode = 'day';
	private night = 0;
	private nightTarget = 0;

	private loadedProps: HeroProps | null = null;
	private loadedRoot: THREE.Group | null = null;

	constructor(canvas: HTMLCanvasElement, opts: CityHeroOptions) {
		this.canvas = canvas;
		this.opts = opts;
		this.fullSmoothing = opts.mobile ? SMOOTHING_MOBILE : SMOOTHING;

		this.renderer = new THREE.WebGLRenderer({ canvas, antialias: !opts.mobile && !!opts.rig });
		this.renderer.setPixelRatio(this.pixelRatio(0));
		this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
		this.renderer.outputColorSpace = THREE.SRGBColorSpace;
		this.renderer.shadowMap.enabled = !opts.mobile;
		this.renderer.shadowMap.type = THREE.PCFShadowMap;
		this.renderer.info.autoReset = false;

		this.camera = new THREE.PerspectiveCamera(33, this.aspect, 0.2, 8000);
		this.meter = createQualityMeter();
		this.meter.level = THREE.MathUtils.clamp(opts.quality ?? 0, 0, QUALITY_LEVELS.length - 1);
		this.smoothing = this.allowedSmoothing();

		this.sky = createSky();
		this.scene.add(this.sky.mesh);

		this.sun = new THREE.DirectionalLight(SUN_COLOR, SUN_INTENSITY);
		this.scene.add(this.sun, this.sun.target);

		this.timer.connect(document);

		const { clientWidth, clientHeight } = canvas;
		if (clientWidth > 0 && clientHeight > 0) this.resize(clientWidth, clientHeight);
		this.start();
	}

	/** Tell the lettering's marble that a rig has moved the letters (lettering.ts). */
	moveLettering(moved: THREE.Matrix4): void {
		this.lettering?.setMoved(moved);
	}

	/** The quality level in use: 0 is full, see QUALITY_LEVELS. */
	get quality(): number {
		return this.meter.level;
	}

	/** Go to a lower quality level by hand (tools/city-device-test). Shadows and people don't come back on the way up. */
	setQuality(level: number): void {
		this.meter.level = THREE.MathUtils.clamp(level, 0, QUALITY_LEVELS.length - 1);
		this.applyQuality();
	}

	/** How long the graphics take over one frame as it stands (s), whatever the screen's own rate. Holds the page up. */
	timeFrame(): number {
		const gl = this.renderer.getContext();
		const pixel = new Uint8Array(4);
		let best = Infinity;
		// The first one sets the shaders and textures up.
		for (let i = 0; i < 3; i++) {
			const from = performance.now();
			this.show(0);
			this.renderer.setRenderTarget(null);
			gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel); // waits until it is drawn
			if (i) best = Math.min(best, performance.now() - from);
		}
		return best / 1000;
	}

	/** Pick the level to open at while the loading picture still covers the scene: a slow device never shows a crawl. */
	private chooseQuality(): void {
		if (this.opts.quality !== undefined || this.destroyed || this.paused) return;
		const last = QUALITY_LEVELS.length - 1;
		while (this.meter.level < last) {
			const steps = stepsDown(this.timeFrame() * (this.opts.rig ? 1 : AVENUE_COST));
			if (!steps) break;
			this.meter.level = Math.min(this.meter.level + steps, last);
			this.applyQuality();
		}
		this.meter.settle();
	}

	/** Samples a pixel for smooth edges at full quality; 0 is none. The lighter mode may allow fewer. */
	setSmoothing(samples: number): void {
		this.fullSmoothing = samples;
		this.applySmoothing();
	}

	private allowedSmoothing(): number {
		return Math.min(this.fullSmoothing, QUALITY_LEVELS[this.meter.level].smoothing);
	}

	private applySmoothing(): void {
		const samples = this.allowedSmoothing();
		if (samples === this.smoothing) return;
		this.smoothing = samples;
		if (!this.composer) return;
		for (const target of [this.composer.renderTarget1, this.composer.renderTarget2]) {
			target.samples = samples;
			target.dispose();
		}
	}

	/** Pixels drawn for each CSS pixel, until the quality level next changes. */
	setPixelRatio(ratio: number): void {
		if (ratio === this.renderer.getPixelRatio()) return;
		this.renderer.setPixelRatio(ratio);
		this.composer?.setPixelRatio(ratio);
	}

	private pixelRatio(level: number): number {
		return Math.min(window.devicePixelRatio, MAX_PIXEL_RATIO) * QUALITY_LEVELS[level].sharpness;
	}

	/** Bring the scene to the present quality level. */
	private applyQuality(): void {
		const { liveShadows, glossy, walkers, drones } = QUALITY_LEVELS[this.meter.level];
		this.setPixelRatio(this.pixelRatio(this.meter.level));
		this.applySmoothing();
		this.cityLight?.setGlossy(glossy);
		this.people?.thin?.(walkers);
		this.drones?.thin(drones);
		if (liveShadows || this.opts.mobile) return;
		// Only the still city casts from here on, so its shadow map needs drawing only when the light turns.
		this.scene.traverse((o) => {
			if (o.castShadow && (o as THREE.Mesh).isMesh && !this.shadowProxies.includes(o as THREE.Mesh))
				o.castShadow = false;
		});
		this.sun.shadow.autoUpdate = false;
		this.sun.shadow.needsUpdate = true;
	}

	get props(): HeroProps | null {
		return this.loadedProps;
	}

	get webglRenderer(): THREE.WebGLRenderer {
		return this.renderer;
	}

	addToScene(object: THREE.Object3D): void {
		this.scene.add(object);
	}

	get root(): THREE.Group | null {
		return this.loadedRoot;
	}

	/** Resolves once the opening can be shown: with the whole city, or with its first package when streaming. */
	async load(
		packagesUrl: string,
		propsUrl: string,
		{ loading = DEFAULT_LOADING, onProgress }: CityLoadOptions = {}
	): Promise<void> {
		const [packages, props] = await Promise.all([loadPackages(packagesUrl), loadProps(propsUrl)]);
		let fraction = 0;
		const report = (): void => onProgress?.({ fraction, ready: [...this.ready] });
		const loader = createGlbLoader(packages, (f) => {
			fraction = f;
			report();
		});
		const bring = async (name: PackageName): Promise<Arrival> => {
			if (name === 'people') {
				const [cast, robot] = await Promise.all([
					castAtlanteans(this.opts.mobile ? LOOKS_MOBILE : LOOKS),
					loadRobotAsset(loader, ROBOT_GLB_URL, ROBOT_META_URL)
				]);
				return { gltf: null, cast, robot };
			}
			return { gltf: await loader.loadAsync(packages[name][0].url), cast: null, robot: null };
		};
		const settle = async (name: PackageName, arrival: Arrival, late: boolean): Promise<void> => {
			if (!this.destroyed) await this.attach(name, arrival, props, late);
			if (this.destroyed) return disposeArrival(arrival);
			this.ready.push(name);
			report();
		};
		const [first, ...rest] = PACKAGES;

		if (loading === 'preload') {
			const arrivals = await Promise.all(PACKAGES.map(bring));
			for (const [i, name] of PACKAGES.entries()) await settle(name, arrivals[i], false);
			this.chooseQuality();
			return;
		}
		const opening = await bring(first);
		// One download at a time from here, nearest first, each while the one before is being set up.
		let line: Promise<unknown> = Promise.resolve();
		const coming = rest.map((name) => {
			const arrival = line.then(() => bring(name));
			line = arrival.catch(() => {});
			return arrival;
		});
		for (const c of coming) c.catch(() => {});
		await settle(first, opening, false);
		this.chooseQuality();
		this.whole = (async () => {
			for (const [i, name] of rest.entries()) {
				try {
					await settle(name, await coming[i], true);
				} catch (err) {
					console.warn(`City hero: the "${name}" package is missing.`, err);
				}
			}
		})();
	}

	/** Put a package in the scene. `late`: the opening is on show already, so fade it in. */
	private async attach(
		name: PackageName,
		{ gltf, cast, robot }: Arrival,
		props: HeroProps,
		late: boolean
	): Promise<void> {
		const root = gltf?.scene ?? new THREE.Group();
		applyPalette(root);
		if (name === 'well') this.setupOpening(gltf!, props);
		// What moves must not leave its shadow in the static shadow mesh; clear water casts none.
		this.prepareMaterials(root, name !== 'traffic', name === 'well' ? this.garden?.clear : []);
		this.nightMaterials.push(...collectNightMaterials(root));
		this.sways.push(createSway(root));
		if (name === 'core') this.setupLantern(root, props);
		else if (name === 'people') this.setupPeople(root, props, cast, robot);
		else if (name === 'traffic') this.setupTraffic(root, props);
		this.cityLight?.apply(root);

		// What moves hides nothing; the rest is in its final materials only now.
		if (name !== 'traffic' && name !== 'people') root.add(...buildOccluders(root));

		// Off the main thread, or the first frame would build every shader at once and stop the page (a tablet: six seconds).
		await this.compile(root);
		if (this.destroyed) return;
		if (late) this.dropVeil();
		this.loadedRoot!.add(root);
		root.updateMatrixWorld(true);
		if (name === 'avenue') this.relight();
		this.updateMotion();
		this.applyMix();
		this.applyQuality();
		this.meter.settle();
		if (late) this.liftVeil();
	}

	/** The well with its camera, and everything the rest of the city hangs on. */
	private setupOpening(gltf: GLTF, props: HeroProps): void {
		const root = gltf.scene;
		const camera = findCamera(root.getObjectByName(HERO_CAMERA_NODE));
		if (!camera)
			throw new Error(`the well package has no perspective camera "${HERO_CAMERA_NODE}"`);
		const clip = THREE.AnimationClip.findByName(gltf.animations, HERO_CLIP);
		if (!clip) throw new Error(`the well package has no animation clip "${HERO_CLIP}"`);

		this.loadedProps = props;
		this.loadedRoot = new THREE.Group();
		this.scene.add(this.loadedRoot);
		this.camera = camera;
		// Nothing comes nearer than this, and the skyline 2 km off needs the depth precision.
		camera.near = Math.max(camera.near, CAMERA_NEAR);
		camera.updateProjectionMatrix();

		this.mixer = new THREE.AnimationMixer(root);
		this.action = this.mixer.clipAction(clip);
		this.action.play();
		this.action.paused = true;

		this.plazaCentre(root, this.plaza);
		this.water = applyWater(root, props.well_water);
		this.garden = createTideGarden(root, this.plaza, this.water);
		if (props.avenue) this.cityLight = createCityLight(root, props.avenue, this.plaza);
		this.lettering = createLettering(root);

		this.sunDir.set(...props.sun.dir).normalize();
		setSkySun(this.sky, this.sunDir);
		this.groundY = this.groundUnderEnd(root);
		this.setFrameTime(this.frame);
		this.sky.uniforms.uCityDir.value.copy(this.cityDirection(props));
		setSkyMoon(this.sky, this.sky.uniforms.uCityDir.value);
		this.moonLightDir.copy(this.sky.uniforms.uMoonDir.value).setY(MOON_LIGHT_RISE).normalize();
		this.shadowCentre
			.copy(this.plaza)
			.addScaledVector(this.sky.uniforms.uCityDir.value, SHADOW_AHEAD);
		this.setupShadows();
		if (this.opts.rig) {
			this.camera = new THREE.PerspectiveCamera(camera.fov, this.aspect, camera.near, camera.far);
			this.camera.rotation.order = 'YXZ';
			this.poseRig(this.opts.rig, 0);
		}
		this.bakeEnvironment();
		this.resize(this.canvas.clientWidth || 1, this.canvas.clientHeight || 1);
	}

	/** The tram, the airships and the drones. */
	private setupTraffic(root: THREE.Group, props: HeroProps): void {
		if (props.avenue) {
			this.tram = createTram(root, props.avenue);
			this.carts = createCarts(props.avenue, {
				shadows: !this.opts.mobile,
				count: this.opts.mobile ? CART_COUNT_MOBILE : CART_COUNT
			});
			root.add(this.carts.mesh);
		}
		this.blimps = createBlimps(props.blimps, props.lantern);
		root.add(this.blimps.object);
		this.drones = createDrones(props.drone_spots, props.drone_sky, { shadows: !this.opts.mobile });
		if (this.drones) root.add(this.drones.object);
	}

	private setupPeople(
		root: THREE.Group,
		props: HeroProps,
		cast: AtlanteanCast | null,
		robot: RobotAsset | null
	): void {
		const shadows = !this.opts.mobile;
		const peopleOpts = {
			perPath: this.opts.mobile ? PEOPLE_PER_PATH_MOBILE : PEOPLE_PER_PATH,
			speed: WALK_SPEED,
			idle: this.opts.mobile
				? { sit: IDLE_SITTERS_MOBILE, lean: IDLE_LEANERS_MOBILE }
				: { sit: IDLE_SITTERS, lean: IDLE_LEANERS },
			idleSpots: props.idle_spots,
			lookouts: LOOKOUTS,
			convos: CONVO_GROUPS,
			talkSpots: props.talk_spots,
			routes: props.avenue && [
				strollRoute(props.avenue, this.opts.mobile ? STROLL_GROUPS_MOBILE : STROLL_GROUPS),
				...errandRoutes(props.doors ?? [], props.avenue)
			],
			botSlots:
				robot && canMakeMinibots(robot.scene, robot.animations, robot.meta) ? MINIBOT_TALKERS : 0
		};
		this.people = cast
			? createAtlanteans(props.walk_paths, peopleOpts, cast)
			: createPeople(props.walk_paths, peopleOpts);
		for (const mesh of this.people.meshes) {
			mesh.castShadow = mesh.receiveShadow = shadows;
			root.add(mesh);
		}
		if (!robot) return;
		this.minibots = createMinibots(
			robot.scene,
			robot.animations,
			robot.meta,
			props.walk_paths,
			this.people.slots ?? [],
			{
				shadows,
				walkers: this.opts.mobile ? MINIBOT_WALKERS_MOBILE : MINIBOT_WALKERS
			}
		);
		if (this.minibots) {
			root.add(this.minibots.mesh);
			this.people.giveWayTo?.(this.minibots.passers);
		}
		this.robot = createRobots(robot.scene, robot.animations, robot.meta, props.robot_routes, {
			shadows
		});
		if (this.robot) root.add(this.robot.object);
		else disposeObject(robot.scene);
	}

	/** The lamps and lit shops have arrived: light the street and the water by them. */
	private relight(): void {
		const root = this.loadedRoot!;
		this.cityLight?.relight(root);
		if (!this.water) return;
		const lights = waterLights(root, this.plaza.toArray()).map((l) => ({
			...l,
			color: l.color.map((c) => c * NIGHT_GLOW_SCALE) as Vec3
		}));
		// With the garden the lamps glint in its pools; the sea has its own night light, clear of the words.
		setWaterLights(this.garden?.water ?? this.water, lights);
	}

	/** Compile what `root` needs off the main thread, for the target it will be drawn to. */
	private async compile(root: THREE.Object3D): Promise<void> {
		this.ensureComposer();
		const before = this.renderer.getRenderTarget();
		this.renderer.setRenderTarget(this.composer!.renderTarget1);
		const done = this.renderer.compileAsync(root, this.camera, this.scene);
		this.renderer.setRenderTarget(before);
		await done;
	}

	/** Hold the present frame over the canvas while a package goes in under it. */
	private dropVeil(): void {
		if (this.paused) return;
		if (!this.veil) {
			this.veil = document.createElement('canvas');
			this.veil.setAttribute('aria-hidden', 'true');
			this.veil.style.cssText =
				'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
			this.canvas.after(this.veil);
		}
		const { veil, canvas } = this;
		veil.width = canvas.width;
		veil.height = canvas.height;
		this.show(0);
		veil.getContext('2d')!.drawImage(canvas, 0, 0);
		veil.style.transition = 'none';
		veil.style.opacity = '1';
	}

	private liftVeil(): void {
		const veil = this.veil;
		if (!veil) return;
		requestAnimationFrame(() =>
			requestAnimationFrame(() => {
				veil.style.transition = `opacity ${ARRIVAL_FADE_MS}ms ease`;
				veil.style.opacity = '0';
			})
		);
	}

	setScroll(progress: number, drop = 0): void {
		this.targetFrame = scrollToFrame(progress);
		this.targetDrop = THREE.MathUtils.clamp(drop, 0, 1);
	}

	setPaused(paused: boolean): void {
		if (paused === this.paused || this.destroyed) return;
		this.paused = paused;
		if (paused) {
			if (this.animationFrameId != null) cancelAnimationFrame(this.animationFrameId);
			this.animationFrameId = null;
		} else {
			this.frame = this.targetFrame;
			this.drop = this.targetDrop * dropGate(this.frame);
			this.setFrameTime(this.frame);
			this.updateProjection();
			this.stepNight(Infinity);
			this.updateMotion();
			this.draw(0);
			this.timer.reset();
			this.meter.settle();
			this.start();
		}
	}

	resize(w: number, h: number): void {
		if (w <= 0 || h <= 0) return;
		this.aspect = w / h;
		this.renderer.setSize(w, h, false);
		this.composer?.setSize(w, h);
		this.updateProjection();
		this.opts.rig?.onResize(this.renderer, this.camera);
	}

	setMode(mode: CityHeroMode): void {
		this.mode = mode;
		this.nightTarget = mode === 'night' ? 1 : 0;
		if (this.opts.reducedMotion || !this.loadedRoot) this.stepNight(Infinity);
	}

	getMode(): CityHeroMode {
		return this.mode;
	}

	stats(): { calls: number; triangles: number } {
		const { calls, triangles } = this.renderer.info.render;
		return { calls, triangles };
	}

	robotState(): RobotState[] {
		return this.robot?.state() ?? [];
	}

	minibotState(): MinibotState[] {
		return this.minibots?.state() ?? [];
	}

	droneState(): DroneState[] {
		return this.drones?.state() ?? [];
	}

	getFrame(): number {
		return this.frame;
	}

	getDrop(): number {
		return this.drop;
	}

	getGround(): number | null {
		return this.groundY;
	}

	private updateProjection(): void {
		this.camera.aspect = this.aspect;
		const props = this.loadedProps;
		if (props) {
			const halfTan = safeHalfTanAt(this.frame, props.safe_half_tan, uprightness(this.aspect));
			this.camera.fov = safeFrameFov(this.aspect, props.base_vfov_deg, halfTan);
		}
		this.camera.updateProjectionMatrix();
	}

	private setFrameTime(frame: number): void {
		if (!this.mixer || !this.action) return;
		const t = THREE.MathUtils.clamp(frameToTime(frame), 0, this.action.getClip().duration);
		if (this.animSaved) {
			this.camera.position.copy(this.animPos);
			this.camera.quaternion.copy(this.animQuat);
		}
		this.action.time = t;
		this.mixer.update(0);
		this.animPos.copy(this.camera.position);
		this.animQuat.copy(this.camera.quaternion);
		this.animSaved = true;
		const aim = THREE.MathUtils.smoothstep(
			frame,
			HERO_FRAME_END - OPENING_AIM_FADE_FRAMES,
			HERO_FRAME_END
		);
		if (aim > 0) this.camera.rotateX(THREE.MathUtils.degToRad(OPENING_PITCH_DEG * aim));
		const tilt =
			uprightness(this.aspect) *
			(1 - THREE.MathUtils.smoothstep(frame, HERO_FRAME_START, UPRIGHT_FROM_FRAME));
		if (tilt > 0) this.camera.rotateX(THREE.MathUtils.degToRad(UPRIGHT_TILT_DEG * tilt));
		if (this.drop > 0) this.applyDrop();
	}

	private applyDrop(): void {
		const cam = this.camera;
		cam.updateMatrixWorld();
		cam.matrixWorld.decompose(this.dropPos, this.dropQuat, this.dropScale);
		this.dropEuler.setFromQuaternion(this.dropQuat, 'YXZ');
		const pose = dropPose(
			this.dropPos.y,
			this.groundY ?? this.dropPos.y,
			this.dropEuler.x,
			this.drop
		);
		this.dropPos.y = pose.y;
		this.dropEuler.x = pose.pitch;
		this.dropEuler.z *= 1 - dropEase(this.drop);
		this.dropQuat.setFromEuler(this.dropEuler);
		this.dropMatrix.compose(this.dropPos, this.dropQuat, this.dropScale);
		if (cam.parent) {
			this.dropMatrix.premultiply(this.parentInverse.copy(cam.parent.matrixWorld).invert());
		}
		this.dropMatrix.decompose(cam.position, cam.quaternion, cam.scale);
		cam.updateMatrixWorld();
	}

	private groundUnderEnd(root: THREE.Object3D): number | null {
		this.setFrameTime(HERO_FRAME_START);
		root.updateMatrixWorld(true);
		const from = this.camera.getWorldPosition(new THREE.Vector3());
		const ray = new THREE.Raycaster(from, new THREE.Vector3(0, -1, 0));
		const hit = ray.intersectObject(root, true).find((h) => (h.object as THREE.Mesh).isMesh);
		if (!hit)
			console.warn('City hero: no floor under the frame-1 camera; the drop only levels it.');
		return hit ? hit.point.y : null;
	}

	private prepareMaterials(root: THREE.Object3D, still: boolean, clear: THREE.Mesh[] = []): void {
		const castShadows = !this.opts.mobile;
		const shadowSphere = new THREE.Sphere(this.shadowCentre, SHADOW_HALF_SIZE * Math.SQRT2);
		root.traverse((obj) => {
			const mesh = obj as THREE.Mesh;
			if (!mesh.isMesh) return;
			if (mesh.geometry.getAttribute('color')) {
				for (const m of materialsOf(mesh)) {
					if (!m.vertexColors) {
						m.vertexColors = true;
						m.needsUpdate = true;
					}
				}
			}
			if (!castShadows) return;
			mesh.receiveShadow = true;
			mesh.castShadow = false;
		});
		if (!castShadows || !still) return;
		const parents = clear.map((mesh) => mesh.parent!);
		for (const mesh of clear) mesh.removeFromParent();
		const built = buildShadowProxy(root, shadowSphere, THREE.DoubleSide, SHADOW_MIN_AREA, {
			centre: this.shadowCentre,
			half: SHADOW_HALF_SIZE,
			dirs: [this.sunDir, this.moonLightDir],
			minArea: SHADOW_MIN_COVER
		});
		clear.forEach((mesh, i) => parents[i].add(mesh));
		if (!built) return;
		this.shadowProxies.push(built.proxy);
		root.add(built.proxy);
		this.uninstallShadowLayer ??= installShadowLayer(this.renderer);
		this.closeShaft(root, built.proxy);
	}

	/** Only the inside of the well's shaft is modelled: low sun would come in from the side, at its foot. */
	private closeShaft(root: THREE.Object3D, proxy: THREE.Mesh): void {
		const water = this.loadedProps && root.getObjectByName(this.loadedProps.well_water);
		if (!water) return;
		const [radius, foot, top] = SHAFT_SLEEVE;
		const sleeve = new THREE.Mesh(
			new THREE.CylinderGeometry(radius, radius, top - foot, 48, 1, true),
			proxy.material
		);
		new THREE.Box3().setFromObject(water).getCenter(sleeve.position);
		sleeve.position.y = (top + foot) / 2;
		sleeve.name = 'WellSleeve';
		sleeve.layers.mask = proxy.layers.mask;
		sleeve.castShadow = true;
		this.shadowProxies.push(sleeve);
		root.add(sleeve);
	}

	private setupLantern(root: THREE.Object3D, props: HeroProps): void {
		const found = findLanternHeart(root, props.night_nodes);
		if (!found) return;
		for (const mesh of found.heart) {
			for (const m of materialsOf(mesh))
				if (m.name === LANTERN_HEART_MATERIAL) prepareHeartMaterial(m);
		}
		clipInsideHeart(found.others, found.bounds);
		setHeart(0, found.bounds);
		// The glass narrows upwards; the energy keeps to the width it has at the top.
		this.lanternEnergy = createLanternEnergy({
			...found.bounds,
			radius: found.bounds.radius * 0.8
		});
		root.add(this.lanternEnergy.object);
		this.lanternBody = createLanternBody(root, found.bounds);
		root.add(this.lanternBody.object);
	}

	private plazaCentre(root: THREE.Object3D, centre: THREE.Vector3): THREE.Vector3 {
		root.updateMatrixWorld(true);
		centre.set(0, 0, 0);
		const water = this.loadedProps && root.getObjectByName(this.loadedProps.well_water);
		return water ? new THREE.Box3().setFromObject(water).getCenter(centre) : centre;
	}

	private cityDirection(props: HeroProps): THREE.Vector3 {
		const from = this.camera.getWorldPosition(new THREE.Vector3());
		const dir = new THREE.Vector3(...props.lantern).sub(from);
		dir.y = 0;
		return dir.lengthSq() > 1e-6 ? dir.normalize() : new THREE.Vector3(0, 0, -1);
	}

	private placeLight(dir: THREE.Vector3): void {
		this.sun.position.copy(this.shadowCentre).addScaledVector(dir, SHADOW_LIGHT_DISTANCE);
		this.sun.target.position.copy(this.shadowCentre);
		this.sun.target.updateMatrixWorld();
	}

	private setupShadows(): void {
		if (this.opts.mobile) return;

		this.sun.castShadow = true;
		const shadow = this.sun.shadow;
		shadow.mapSize.set(SHADOW_MAP_SIZE, SHADOW_MAP_SIZE);
		shadow.bias = SHADOW_BIAS;
		shadow.normalBias = SHADOW_NORMAL_BIAS;
		const cam = shadow.camera;
		cam.left = cam.bottom = -SHADOW_HALF_SIZE;
		cam.right = cam.top = SHADOW_HALF_SIZE;
		cam.near = 1;
		cam.far = SHADOW_LIGHT_DISTANCE * 2;
		cam.updateProjectionMatrix();
	}

	private stepNight(delta: number): void {
		if (this.night === this.nightTarget) return;
		this.night = fadeToward(this.night, this.nightTarget, delta);
		this.applyMix();
		if (this.night === this.nightTarget && this.loadedRoot) this.bakeEnvironment();
	}

	private applyMix(): void {
		const t = this.night;
		const mix = mixMode(t);

		this.sun.intensity = (SUN_INTENSITY * mix.sun) / DAY_MIX.sun;
		this.sun.color.lerpColors(this.sunColor, this.moonColor, t);
		const dir = new THREE.Vector3().lerpVectors(this.sunDir, this.moonLightDir, t);
		this.placeLight(dir.lengthSq() > 1e-6 ? dir.normalize() : this.sunDir);
		if (!this.sun.shadow.autoUpdate) this.sun.shadow.needsUpdate = true;

		this.updateEnvIntensity(mix.ambient);
		const glow = nightGlow(t);
		for (const { material, emissive } of this.nightMaterials) {
			material.emissive.setRGB(emissive[0], emissive[1], emissive[2]);
			material.emissiveIntensity =
				material.name === LANTERN_HEART_MATERIAL
					? heartGlow(t)
					: emissive[3] * nightGlow(t, material.name);
		}
		this.lanternEnergy?.setNight(t);
		this.lanternBody?.setNight(t);
		setHeart(t);
		this.sky.setMix(t);
		this.cityLight?.setNight(t);
		this.lettering?.setNight(t);
		this.renderer.toneMappingExposure = mix.exposure;
		if (this.water) setWaterNight(this.water, mix.emissive);
		if (this.garden?.water) setWaterNight(this.garden.water, mix.emissive);
		this.garden?.setNight(t);
		this.robot?.setNight(glow);
		this.minibots?.setNight(glow);
		this.drones?.setNight(glow);
		this.carts?.setNight(glow);
		this.blimps?.setNight(glow);

		const strength = mix.bloom * (this.opts.mobile ? BLOOM_MOBILE_SCALE : 1);
		if (strength > 0) this.ensureComposer().strength = strength;
		else if (this.bloomPass) this.bloomPass.strength = 0;
	}

	private ensureComposer(): UnrealBloomPass {
		if (this.bloomPass) return this.bloomPass;
		const size = this.renderer.getSize(new THREE.Vector2());
		const ratio = this.renderer.getPixelRatio();
		const target = new THREE.WebGLRenderTarget(size.x * ratio, size.y * ratio, {
			type: THREE.HalfFloatType,
			samples: this.smoothing
		});
		const composer = new EffectComposer(this.renderer, target);
		composer.setPixelRatio(ratio);
		composer.setSize(size.x, size.y);
		const bloom = new UnrealBloomPass(size.clone(), 0, BLOOM_RADIUS, BLOOM_THRESHOLD);
		composer.addPass(new RenderPass(this.scene, this.camera));
		composer.addPass(bloom);
		composer.addPass(new OutputPass());
		this.composer = composer;
		this.bloomPass = bloom;
		return bloom;
	}

	private draw(delta: number): void {
		this.renderer.info.reset();
		const bloom = (this.bloomPass?.strength ?? 0) > 0;
		// By day too, though nothing blooms: the canvas's own antialiasing made edges against the sky jump from frame to
		// frame, and going from one to the other builds every shader again, which stopped a tablet for seven seconds.
		this.ensureComposer().enabled = bloom;
		const composer = this.composer!;
		(composer.passes[0] as RenderPass).camera = this.camera;
		composer.render(delta);
	}

	private updateMotion(): void {
		this.sky.update(this.motionTime);
		if (this.water) setWaterTime(this.water, this.motionTime);
		if (this.garden?.water) setWaterTime(this.garden.water, this.motionTime);
		this.garden?.setTime(this.motionTime);
		this.people?.update(this.motionTime, this.camera);
		this.tram?.update(this.motionTime);
		this.carts?.update(this.motionTime);
		for (const sway of this.sways) sway.setTime(this.motionTime);
		this.lettering?.setTime(this.motionTime);
		this.minibots?.update(this.motionTime);
		this.lanternEnergy?.update(this.motionTime);
		this.lanternBody?.update(this.motionTime);
		const eye = this.camera.getWorldPosition(this.eye);
		if (this.robot) this.robot.update(this.motionTime, this.frame, [eye.x, eye.y, eye.z]);
		if (this.drones) {
			this.camera.updateMatrixWorld();
			this.frustum.setFromProjectionMatrix(
				this.viewProjection.multiplyMatrices(
					this.camera.projectionMatrix,
					this.camera.matrixWorldInverse
				)
			);
			this.drones.update(this.motionTime, this.frame, [eye.x, eye.y, eye.z], this.inView);
		}
		this.blimps?.update(this.motionTime);
	}

	private bakeEnvironment(): void {
		const pmrem = new THREE.PMREMGenerator(this.renderer);
		const skyScene = new THREE.Scene();
		skyScene.add(this.sky.cloneMesh());
		const target = pmrem.fromScene(skyScene);
		pmrem.dispose();
		this.envTarget?.dispose();
		this.envTarget = target;
		this.scene.environment = target.texture;
		this.envGain = THREE.MathUtils.lerp(1, NIGHT_ENV_GAIN, this.night);
		this.updateEnvIntensity(mixMode(this.night).ambient);
	}

	private updateEnvIntensity(ambient: number): void {
		this.scene.environmentIntensity = ENV_INTENSITY * ambient * this.envGain;
	}

	private tick = (timestamp: number): void => {
		if (this.destroyed) return;

		this.timer.update(timestamp);
		const delta = this.timer.getDelta();
		if (this.loadedRoot && this.opts.quality === undefined && this.meter.frame(delta))
			this.applyQuality();

		const rig = this.opts.rig;
		let showCity = true;
		if (rig) {
			showCity = this.poseRig(rig, delta);
		} else {
			const prev = this.frame;
			const prevDrop = this.drop;
			this.frame = this.opts.reducedMotion
				? this.targetFrame
				: easeToward(this.frame, this.targetFrame, delta);
			const dropTarget = this.targetDrop * dropGate(this.frame);
			this.drop = this.opts.reducedMotion
				? dropTarget
				: easeToward(this.drop, dropTarget, delta, EASE_RATE, EASE_SNAP_DROP);
			if (this.frame !== prev || this.drop !== prevDrop) {
				this.setFrameTime(this.frame);
				this.updateProjection();
			}
		}

		if (!this.opts.reducedMotion) this.motionTime += delta;
		if (showCity) this.updateMotion();
		this.stepNight(delta);

		this.show(delta);
		this.animationFrameId = requestAnimationFrame(this.tick);
	};

	private show(delta: number): void {
		const rig = this.opts.rig;
		if (rig) rig.render(this.renderer, this.camera, () => this.draw(delta));
		else this.draw(delta);
	}

	private poseRig(rig: CityRig, delta: number): boolean {
		const pose = rig.pose(this.camera, delta);
		if (pose.frame !== this.frame) {
			this.frame = pose.frame;
			this.updateProjection();
			rig.onResize(this.renderer, this.camera);
		}
		return pose.city;
	}

	start(): void {
		if (this.animationFrameId != null || this.paused) return;
		this.animationFrameId = requestAnimationFrame(this.tick);
	}

	destroy(): void {
		if (this.destroyed) return;
		this.destroyed = true;

		if (this.animationFrameId != null) {
			cancelAnimationFrame(this.animationFrameId);
			this.animationFrameId = null;
		}

		this.timer.disconnect();
		this.mixer?.stopAllAction();
		if (this.loadedRoot) disposeObject(this.loadedRoot);
		if (this.blimps) disposeObject(this.blimps.object);
		this.people?.dispose();
		this.robot?.dispose();
		this.minibots?.dispose();
		this.drones?.dispose();
		this.carts?.dispose();
		this.cityLight?.dispose();
		this.garden?.dispose();
		this.lanternEnergy?.dispose();
		this.lanternBody?.dispose();
		for (const proxy of this.shadowProxies) disposeObject(proxy);
		this.veil?.remove();
		this.uninstallShadowLayer?.();
		this.sky.dispose();
		this.envTarget?.dispose();
		this.sun.dispose();
		for (const pass of this.composer?.passes ?? []) pass.dispose();
		this.composer?.dispose();
		this.scene.clear();
		this.scene.environment = null;
		this.renderer.dispose();
		this.renderer.forceContextLoss();
	}
}

/** The people are made here, not downloaded; without them plain figures walk. */
async function castAtlanteans(count: number): Promise<AtlanteanCast | null> {
	try {
		return await makeCast(count);
	} catch (err) {
		console.warn('City hero: no Atlanteans, walking capsules instead.', err);
		return null;
	}
}

function disposeArrival({ gltf, cast, robot }: Arrival): void {
	if (gltf) disposeObject(gltf.scene);
	if (cast) disposeAtlanteans(cast);
	if (robot) disposeObject(robot.scene);
}

function findCamera(node: THREE.Object3D | undefined): THREE.PerspectiveCamera | null {
	let found: THREE.PerspectiveCamera | null = null;
	node?.traverse((obj) => {
		if (!found && (obj as THREE.PerspectiveCamera).isPerspectiveCamera) {
			found = obj as THREE.PerspectiveCamera;
		}
	});
	return found;
}

function collectNightMaterials(root: THREE.Object3D): NightMaterial[] {
	const found = new Map<THREE.Material, NightMaterial>();
	root.traverse((obj) => {
		const mesh = obj as THREE.Mesh;
		if (!mesh.isMesh) return;
		for (const m of materialsOf(mesh)) {
			if (found.has(m) || !(m as THREE.MeshStandardMaterial).isMeshStandardMaterial) continue;
			const emissive = nightEmissive(m);
			if (emissive) found.set(m, { material: m as THREE.MeshStandardMaterial, emissive });
		}
	});
	return [...found.values()];
}

function materialsOf(mesh: THREE.Mesh): THREE.Material[] {
	return Array.isArray(mesh.material) ? mesh.material : [mesh.material];
}

const TEXTURE_KEYS = [
	'map',
	'normalMap',
	'roughnessMap',
	'metalnessMap',
	'aoMap',
	'emissiveMap'
] as const;

function disposeObject(root: THREE.Object3D): void {
	root.traverse((obj) => {
		const mesh = obj as THREE.Mesh;
		if (!mesh.isMesh) return;
		mesh.geometry.dispose();
		for (const m of materialsOf(mesh)) {
			const rec = m as unknown as Record<string, THREE.Texture | null | undefined>;
			for (const key of TEXTURE_KEYS) rec[key]?.dispose();
			m.dispose();
		}
	});
}
