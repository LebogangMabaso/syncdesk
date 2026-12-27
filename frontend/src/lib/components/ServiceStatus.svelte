<script lang="ts">
	interface Props {
		online: boolean;
	}

	let { online }: Props = $props();
</script>

<p
	class={[
		'inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm font-medium',
		online ? 'border-green-700 bg-green-50 text-green-900' : 'border-red-700 bg-red-50 text-red-900'
	]}
>
	<!-- The words carry the meaning. The icon and colour only support them. -->
	<span aria-hidden="true">{online ? '✓' : '!'}</span>
	<span>{online ? 'API connected' : 'API unavailable'}</span>
</p>
