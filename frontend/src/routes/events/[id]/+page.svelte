<script lang="ts">
	import { enhance } from '$app/forms';
	import { refreshAll } from '$app/navigation';
	import Attempts from '#lib/components/Attempts.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { formatTime } from '#lib/time.ts';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();

	let sending = $state(false);
	const event = $derived(data.event);
	const isWaiting = $derived(event.status === 'queued' || event.status === 'processing');

	// While the worker is busy with this event, check for the result every 2 seconds.
	$effect(() => {
		if (!isWaiting) return;
		const timer = setInterval(() => void refreshAll(), 2000);
		return () => clearInterval(timer);
	});

	function showSending() {
		sending = true;
		return async ({ update }: { update: () => Promise<void> }) => {
			await update();
			sending = false;
		};
	}
</script>

<svelte:head>
	<title>#{event.issue_number} {event.issue_title} | SyncDesk</title>
</svelte:head>

<a href="/" class="underline">All events</a>

<h1 class="mt-3 text-2xl font-bold wrap-anywhere">#{event.issue_number} {event.issue_title}</h1>
<p class="mt-1 wrap-anywhere text-slate-700">
	Issue {event.action} in {event.repository}, received
	<time datetime={event.received_at}>{formatTime(event.received_at)}</time>
</p>
<div class="mt-3 flex flex-wrap items-center gap-4">
	<!-- role="status": screen readers hear the new result when it changes. -->
	<div role="status"><StatusBadge status={event.status} /></div>
	<a href={event.issue_url} rel="external noreferrer" class="underline">Open the issue on GitHub</a>
</div>

{#if form?.message}
	<p role="alert" class="mt-4 rounded border border-slate-500 bg-white p-3">{form.message}</p>
{/if}

{#if event.problem}
	<section aria-labelledby="problem" class="mt-6 rounded-lg border-2 border-slate-900 bg-white p-4">
		<h2 id="problem" class="text-lg font-bold">{event.problem.what_happened}</h2>
		{#if event.status === 'retrying'}
			<p class="mt-1">
				You don't need to do anything yet.
				{#if event.next_attempt_at}
					SyncDesk will try again at
					<time datetime={event.next_attempt_at}>{formatTime(event.next_attempt_at)}</time>.
				{/if}
			</p>
		{:else}
			<p class="mt-1"><strong>What to do:</strong> {event.problem.what_to_do}</p>
		{/if}
	</section>
{/if}

{#if event.can_retry}
	<form method="POST" action="?/retry" {@attach enhance(showSending)} class="mt-4">
		<button
			disabled={sending}
			class="rounded bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-700 disabled:opacity-60"
		>
			{event.can_confirm_new_card ? 'Look for the card again' : 'Retry now'}
		</button>
	</form>
{/if}

{#if event.can_confirm_new_card}
	<form
		method="POST"
		action="?/retry"
		{@attach enhance(showSending)}
		class="mt-4 flex flex-col items-start gap-3 rounded-lg border border-slate-400 bg-white p-4"
	>
		<label class="flex items-start gap-2">
			<input type="checkbox" name="confirm_new_card" value="yes" required class="mt-1 size-4" />
			<span>I checked the Trello board, including archived cards, and this card is not there.</span>
		</label>
		<button
			disabled={sending}
			class="rounded border border-slate-900 px-4 py-2 font-medium hover:bg-slate-100 disabled:opacity-60"
		>
			Create a new card
		</button>
	</form>
{/if}

<h2 class="mt-8 mb-3 text-lg font-bold">What happened</h2>
<Attempts attempts={event.attempts} />
