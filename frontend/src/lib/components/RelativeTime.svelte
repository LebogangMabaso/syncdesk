<script lang="ts">
	import { formatTime, relativeTime } from '#lib/time.ts';

	interface Props {
		iso: string;
		now: string;
	}

	let { iso, now }: Props = $props();

	// $derived works this out again whenever iso or now changes.
	const words = $derived(relativeTime(iso, now));
</script>

<time datetime={iso} title={formatTime(iso)}>{words}</time>
