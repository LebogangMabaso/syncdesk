<script lang="ts">
	import { STATUS_LABELS } from '#lib/status.ts';
	import type { EventStatus } from '#lib/types.ts';

	interface Props {
		status: EventStatus;
	}

	let { status }: Props = $props();

	const ICONS: Record<EventStatus, string> = {
		queued: '…',
		processing: '…',
		synced: '✓',
		skipped: '–',
		retrying: '↻',
		needs_attention: '!'
	};
</script>

<span
	class="inline-flex items-center gap-1.5 rounded-full border border-slate-400 px-2.5 py-0.5 text-sm font-medium whitespace-nowrap"
>
	<span aria-hidden="true">{ICONS[status]}</span>
	<span>{STATUS_LABELS[status]}</span>
</span>
