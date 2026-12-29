<script lang="ts">
	import CountCard from '#lib/components/CountCard.svelte';
	import RelativeTime from '#lib/components/RelativeTime.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { listLink } from '#lib/links.ts';
	import { FILTER_LABELS } from '#lib/status.ts';
	import type { EventFilter } from '#lib/types.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const CARDS: EventFilter[] = ['needs_attention', 'retrying', 'synced'];
	const isFiltered = $derived(data.status !== null || data.q !== '');
</script>

<svelte:head>
	<title>Events | SyncDesk</title>
</svelte:head>

<h1 class="text-2xl font-bold">GitHub to Trello</h1>

<nav aria-label="Filter by result" class="mt-4 grid grid-cols-3 gap-2 sm:gap-3">
	{#each CARDS as filter (filter)}
		<CountCard
			label={FILTER_LABELS[filter]}
			count={data.list.counts[filter]}
			href={listLink({ status: filter })}
			selected={data.status === filter}
		/>
	{/each}
</nav>

<!-- An ordinary GET form: it puts the filters in the URL and works without JavaScript. -->
<form method="GET" action="/" role="search" class="mt-6 flex flex-wrap items-end gap-3">
	<label class="flex min-w-48 grow flex-col gap-1">
		<span class="text-sm font-medium">Search</span>
		<input
			type="search"
			name="q"
			value={data.q}
			maxlength="200"
			placeholder="Title, repository or #number"
			class="h-11 rounded border border-slate-500 bg-white px-3"
		/>
	</label>
	<label class="flex flex-col gap-1">
		<span class="text-sm font-medium">Status</span>
		<select
			name="status"
			value={data.status ?? ''}
			class="h-11 rounded border border-slate-500 bg-white px-3"
		>
			<option value="">All</option>
			{#each Object.entries(FILTER_LABELS) as [value, label] (value)}
				<option {value}>{label}</option>
			{/each}
		</select>
	</label>
	<button class="h-11 rounded bg-slate-900 px-4 font-medium text-white hover:bg-slate-700">
		Apply
	</button>
	{#if isFiltered}<a href="/" class="py-2 underline">Clear filters</a>{/if}
</form>

<h2 class="mt-6 text-lg font-bold">
	{data.list.total}
	{data.list.total === 1 ? 'event' : 'events'}
</h2>

{#if data.list.events.length > 0}
	<ul class="mt-2 divide-y divide-slate-300 rounded-lg border border-slate-300 bg-white">
		{#each data.list.events as event (event.id)}
			<li
				class="flex flex-col items-start gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
			>
				<div class="min-w-0">
					<a href="/events/{event.id}" class="font-medium wrap-anywhere underline">
						#{event.issue_number}
						{event.issue_title}
					</a>
					<p class="text-sm wrap-anywhere text-slate-700">
						Issue {event.action} in {event.repository},
						<RelativeTime iso={event.received_at} now={data.now} />
					</p>
				</div>
				<StatusBadge status={event.status} />
			</li>
		{/each}
	</ul>
{:else if isFiltered}
	<p class="mt-2">
		No events match. Try other words, or <a href="/" class="underline">see all events</a>.
	</p>
{:else}
	<p class="mt-2">
		Nothing has arrived yet. Events appear here when an issue is opened, edited or closed in the
		GitHub repository connected to SyncDesk.
	</p>
{/if}

{#if data.list.pages > 1}
	<nav aria-label="Pages" class="mt-4 flex items-center gap-4">
		{#if data.list.page > 1}<a
				href={listLink({ ...data, page: data.list.page - 1 })}
				class="underline"
			>
				Newer
			</a>{/if}
		<span>Page {data.list.page} of {data.list.pages}</span>
		{#if data.list.page < data.list.pages}
			<a href={listLink({ ...data, page: data.list.page + 1 })} class="underline">Older</a>
		{/if}
	</nav>
{/if}
