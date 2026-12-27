<script lang="ts">
	import './layout.css';
	import { navigating } from '$app/state';
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';

	let { children, data }: LayoutProps = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

<a
	href="#main"
	class="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-white focus:px-4 focus:py-2"
>
	Skip to content
</a>

<header class="border-b border-slate-300 bg-white">
	<div class="mx-auto flex max-w-4xl items-center justify-between px-4 py-3">
		<a href="/" class="text-xl font-bold">SyncDesk</a>
		<!-- Always present, so screen readers notice when the text changes. -->
		<p role="status" class="ml-auto px-4 text-sm text-slate-700">
			{navigating.to ? 'Loading…' : ''}
		</p>
		{#if data.signedIn}
			<form method="POST" action="/logout"><button class="underline">Sign out</button></form>
		{/if}
	</div>
	{#if data.demo && data.signedIn}
		<p class="border-t border-slate-300 bg-amber-100 px-4 py-2 text-center text-sm">
			<strong>Demo.</strong> Everything here is made up, and nothing is sent to GitHub or Trello.
		</p>
	{/if}
</header>

<main
	id="main"
	tabindex="-1"
	aria-busy={navigating.to !== null}
	class={['mx-auto max-w-4xl px-4 py-6', navigating.to && 'opacity-60']}
>
	{@render children()}
</main>
