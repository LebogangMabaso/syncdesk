<script lang="ts">
	import { page } from '$app/state';
	import ServiceStatus from '#lib/components/ServiceStatus.svelte';
</script>

<svelte:head>
	<title>Something went wrong | SyncDesk</title>
</svelte:head>

<div class="flex flex-col items-start gap-4">
	{#if page.status === 503}
		<h1 class="text-2xl font-bold">SyncDesk can't load this right now</h1>
		<ServiceStatus online={false} />
		<p>{page.error?.message} Saved events are safe. Check that the API is running.</p>
		<!-- A full page load, so this works even if the app itself is stuck. -->
		<a href={page.url.pathname + page.url.search} data-sveltekit-reload class="underline">
			Try again
		</a>
	{:else if page.status === 404}
		<h1 class="text-2xl font-bold">There is nothing here</h1>
		<p>The address may be wrong, or the event no longer exists.</p>
	{:else}
		<h1 class="text-2xl font-bold">Something went wrong</h1>
		<p>{page.error?.message}</p>
	{/if}
	<a href="/" class="underline">Go to all events</a>
</div>
