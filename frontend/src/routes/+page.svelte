<script lang="ts">
	import ServiceStatus from '#lib/components/ServiceStatus.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
</script>

<svelte:head>
	<title>SyncDesk</title>
</svelte:head>

<main class="mx-auto flex max-w-3xl flex-col items-start gap-4 px-4 py-10">
	<h1 class="text-3xl font-bold">SyncDesk</h1>
	<p class="text-slate-700">
		Turns GitHub issues into Trello cards and shows what needs attention.
	</p>
	<ServiceStatus online={data.apiOnline} />
</main>
