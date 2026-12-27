<script lang="ts">
	interface Props {
		label: string;
		count: number;
		href: string;
		selected: boolean;
	}

	let { label, count, href, selected }: Props = $props();
</script>

<a
	{href}
	aria-current={selected ? 'true' : undefined}
	class={[
		'flex flex-col rounded-lg border bg-white p-3 hover:border-slate-900 sm:p-4',
		selected ? 'border-slate-900 ring-2 ring-slate-900' : 'border-slate-300'
	]}
>
	<span class="text-3xl font-bold">{count}</span>
	<span class="text-slate-700">{label}</span>
	{#if selected}<span class="text-sm font-medium">Showing these</span>{/if}
</a>
