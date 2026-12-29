<script lang="ts">
	import { onMount } from 'svelte';
	import type { HomeScene } from '#lib/home/HomeScene.js';
	import { getLoadingTracker } from '#lib/loading.svelte.js';
	import { cityMode } from '#lib/city/cityMode.svelte.js';

	/** The loading cover lifts when the city is ready, or after this long (ms), onto a picture of the opening view. */
	const COVER_MAX_MS = 8000;
	/** The city's share of the cover's bar, in steps. */
	const COVER_STEPS = 12;
	/** The scroll cue goes for good after this much scrolling (px). */
	const CUE_GONE_PX = 12;

	let canvas: HTMLCanvasElement | undefined = $state();
	let track: HTMLDivElement | undefined = $state();
	/** How far through the ride the camera has tilted down to the city (HomeScene.ts). */
	let cityAt = 0;
	let live = $state(false);
	/** The live scene can't run here: a picture of the avenue by night stands in for it. */
	let failed = $state(false);
	const still = $derived(failed ? 'avenue' : cityMode.current);
	const loading = getLoadingTracker();
	let scrolled = $state(false);
	let scene: HomeScene | undefined = $state.raw();

	$effect(() => scene?.setMode(cityMode.current));

	/** The cue at the foot of the opening view: down to the city. */
	function enter(): void {
		if (!track) return;
		const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
		window.scrollTo({ top: cityAt * track.offsetHeight, behavior: calm ? 'auto' : 'smooth' });
	}

	onMount(() => {
		const unfollow = cityMode.follow();
		let disposed = false;

		const onScroll = (): void => {
			if (window.scrollY > CUE_GONE_PX) scrolled = true;
			if (!scene || !track) return;
			const ride = track.offsetHeight;
			const rest = document.documentElement.scrollHeight - window.innerHeight - ride;
			scene.setProgress(window.scrollY / ride, rest > 0 ? (window.scrollY - ride) / rest : 0);
		};
		const onResize = (): void => {
			scene?.resize();
			onScroll();
		};
		window.addEventListener('scroll', onScroll, { passive: true });
		window.addEventListener('resize', onResize);
		onScroll();

		const steps = Array.from({ length: COVER_STEPS }, () => Promise.withResolvers<void>());
		for (const step of steps) loading?.track(step.promise);
		const report = (fraction: number): void =>
			steps.slice(0, Math.floor(fraction * COVER_STEPS)).forEach((step) => step.resolve());
		const coverTimeout = setTimeout(() => report(1), COVER_MAX_MS);

		const fail = (err: unknown): void => {
			console.warn('City hero: showing the still instead of the live scene.', err);
			scene?.destroy();
			scene = undefined;
			failed = true;
			report(1);
		};

		void import('#lib/home/HomeScene.js')
			.then(async ({ HomeScene, CITY_PROGRESS }) => {
				if (disposed || !canvas) return;
				// In development, ?load=stream or preload tries either way of loading, ?quality=0 to 5 holds a level.
				const query = import.meta.env.DEV ? new URLSearchParams(location.search) : null;
				const level = query?.get('quality');
				cityAt = CITY_PROGRESS;
				const ride = new HomeScene(canvas, level ? Number(level) : undefined);
				scene = ride;
				if (import.meta.env.DEV) (window as unknown as { __home?: HomeScene }).__home = ride;
				onResize();
				const asked = query?.get('load');
				await ride.load({
					loading: asked === 'stream' || asked === 'preload' ? asked : undefined,
					// The last step waits for the first picture.
					onProgress: ({ fraction }) => report(fraction * (1 - 1 / COVER_STEPS))
				});
				await ride.warmUp();
				if (disposed) return;
				onResize();
				live = true;
				report(1);
			})
			.catch(fail);

		return () => {
			disposed = true;
			unfollow();
			clearTimeout(coverTimeout);
			report(1);
			window.removeEventListener('scroll', onScroll);
			window.removeEventListener('resize', onResize);
			scene?.destroy();
			scene = undefined;
		};
	});
</script>

<svelte:head>
	<title>Atlantis · City</title>
</svelte:head>

<div class="stage">
	<canvas bind:this={canvas} aria-hidden="true"></canvas>
	<picture>
		<source media="(max-aspect-ratio: 1007/1000)" srcset="/city/still-{still}-tall.webp" />
		<img
			class="still"
			class:hidden={live}
			src="/city/still-{still}.webp"
			alt={failed
				? 'The avenue of Atlantis by night, from the plaza to the Lantern'
				: '“Welcome to Atlantis” in marble and gold, in the sky over the city'}
		/>
	</picture>
</div>
<h1 class="visually-hidden">Atlantis city</h1>
<div class="track" class:still-only={failed} bind:this={track}></div>
<section class="below">
	<div class="copy">
		<h2>The city on the sea</h2>
		<p>
			Atlantis does not sit on the sea floor. It floats, a raft of terraces and gardens riding the
			open ocean, and parts of it travel: outer districts unmoor and drift off for a season, then
			come home with new neighbours aboard.
		</p>
		<p>
			At its centre is Old Town, the oldest decks of the city, gathered round the Lantern. Its heart
			glows day and night, and every avenue leads back to it.
		</p>
		<p>
			Around Old Town, the neighbourhoods are cultural quarters, each building in its own way: its
			own rooflines, colours and courtyards, its own way of letting plants and light in. Walk a few
			streets and the city changes its voice.
		</p>
		<p>
			It is a hopeful place, built to be shared, repaired and grown, with room left over for whoever
			arrives next.
		</p>
	</div>
</section>
<button
	type="button"
	class="cue"
	class:gone={!live || scrolled}
	inert={!live || scrolled}
	onclick={enter}
>
	Enter the city
	<svg viewBox="0 0 24 44" aria-hidden="true"><path d="M12 1v41M3 33l9 9 9-9" /></svg>
</button>

<style>
	.stage {
		position: fixed;
		inset: 0;
		z-index: -1;
		background: linear-gradient(#7f8e9d, #a3acb3);
	}

	canvas,
	.still {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		display: block;
	}

	.still {
		object-fit: cover;
		transition: opacity 0.8s ease;
	}

	.still.hidden {
		opacity: 0;
	}

	@media (prefers-reduced-motion: reduce) {
		.still {
			transition: none;
		}
	}

	.track {
		height: 500vh;
	}

	.track.still-only {
		height: 100vh;
	}

	.visually-hidden {
		position: absolute;
		width: 1px;
		height: 1px;
		margin: -1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}

	/* The camera is under water by now: the words float over it. */
	.below {
		padding: 12vh 1rem 20vh;
		color: #e3ecf0;
		font-family: 'Ubuntu Sans Mono Variable', monospace;
	}

	.copy {
		max-width: 38rem;
		margin: 0 auto;
		padding: clamp(1.5rem, 5vw, 3rem);
		border: 1px solid rgb(140 220 235 / 0.35);
		background: rgb(6 28 46 / 0.82);
		line-height: 1.7;
	}

	.copy h2 {
		margin: 0 0 1.5rem;
		color: #eeefb7;
		font-family: 'Cinzel Decorative', cursive;
		font-size: clamp(1.6rem, 5vw, 2.4rem);
		letter-spacing: 1px;
		line-height: 1.2;
	}

	.copy p {
		margin: 0 0 1.2rem;
		font-size: 1.05rem;
	}

	.cue {
		position: fixed;
		left: 50%;
		bottom: max(2vh, env(safe-area-inset-bottom));
		z-index: 1;
		display: grid;
		justify-items: center;
		gap: 0.6rem;
		padding: 1.1rem 3.5rem 0.75rem;
		border: 0;
		background: radial-gradient(
			closest-side,
			rgb(4 20 34 / 0.72),
			rgb(4 20 34 / 0.4) 55%,
			transparent
		);
		color: #fff6df;
		font-family: 'Cinzel Decorative', cursive;
		font-size: clamp(1.2rem, 2.8vw, 1.7rem);
		letter-spacing: 0.06em;
		text-shadow:
			0 0 0.3em rgb(4 20 34 / 0.9),
			0 0 1.4em rgb(4 20 34 / 0.75);
		white-space: nowrap;
		cursor: pointer;
		transform: translateX(-50%);
		transition:
			opacity 0.6s ease,
			visibility 0.6s;
	}

	.cue.gone {
		opacity: 0;
		visibility: hidden;
	}

	.cue svg {
		width: 1.1rem;
		height: 2.4rem;
		fill: none;
		stroke: #fff6df;
		stroke-width: 2.6;
		stroke-linecap: round;
		stroke-linejoin: round;
		filter: drop-shadow(0 0 3px rgb(4 20 34 / 0.8));
		animation: beckon 2.6s ease-in-out infinite;
	}

	@keyframes beckon {
		50% {
			transform: translateY(0.4rem);
		}
	}

	.cue:focus-visible {
		outline: 2px solid #fff;
		outline-offset: 2px;
	}

	@media (prefers-reduced-motion: reduce) {
		.cue {
			transition: none;
		}

		.cue svg {
			animation: none;
		}
	}
</style>
