<script lang="ts">
	import { formatTime } from '#lib/time.ts';
	import type { Attempt } from '#lib/types.ts';

	interface Props {
		attempts: Attempt[];
	}

	let { attempts }: Props = $props();

	const RESULTS = {
		synced: 'Worked',
		skipped: 'Skipped: the card already shows a newer version',
		failed: 'Failed',
		interrupted: 'Interrupted'
	};
</script>

{#if attempts.length === 0}
	<p class="text-slate-700">SyncDesk has not tried this event yet.</p>
{:else}
	<ol class="flex flex-col gap-3 border-l-2 border-slate-300 pl-4">
		{#each attempts as attempt, index (attempt.started_at + index)}
			<li>
				{#if attempt.after_manual_retry}
					<p class="mb-1 text-sm font-medium text-slate-700">Someone pressed Retry</p>
				{/if}
				<p class="font-medium">
					Attempt {index + 1}: {attempt.outcome ? RESULTS[attempt.outcome] : 'In progress'}
				</p>
				{#if attempt.what_happened}
					<p>
						{attempt.what_happened}
						{#if attempt.http_status}
							<span class="text-slate-600">(Trello answered {attempt.http_status})</span>
						{/if}
					</p>
				{/if}
				<time datetime={attempt.started_at} class="text-sm text-slate-600">
					{formatTime(attempt.started_at)}
				</time>
			</li>
		{/each}
	</ol>
{/if}
