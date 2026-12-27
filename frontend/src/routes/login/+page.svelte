<script lang="ts">
	import { enhance } from '$app/forms';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();

	// Kept in the address, so a wrong password does not lose the page someone wanted.
	const next = $derived(`&next=${encodeURIComponent(data.next)}`);
</script>

<svelte:head>
	<title>Sign in | SyncDesk</title>
</svelte:head>

<div class="mx-auto flex max-w-sm flex-col gap-4 py-8">
	<h1 class="text-2xl font-bold">{data.demo ? 'Try the SyncDesk demo' : 'Sign in'}</h1>

	{#if form?.message}
		<p id="problem" role="alert" class="rounded border-2 border-slate-900 bg-white p-3">
			{form.message}
		</p>
	{:else if data.ended}
		<p role="status">You were signed out because your session ended.</p>
	{/if}

	{#if data.demo}
		<p>
			SyncDesk turns GitHub issues into Trello cards and shows what needs attention. Everything in
			this demo is made up, so press anything you like.
		</p>
		<form method="POST" action="?/demo{next}" {@attach enhance()}>
			<button class="h-11 rounded bg-slate-900 px-4 font-medium text-white hover:bg-slate-700">
				Open the demo
			</button>
		</form>
	{:else}
		<form method="POST" action="?/password{next}" {@attach enhance()} class="flex flex-col gap-3">
			<label class="flex flex-col gap-1">
				<span class="font-medium">Password</span>
				<input
					type="password"
					name="password"
					autocomplete="current-password"
					required
					aria-invalid={form?.message ? 'true' : undefined}
					aria-describedby={form?.message ? 'problem' : undefined}
					class="h-11 rounded border border-slate-500 bg-white px-3"
				/>
			</label>
			<button class="h-11 rounded bg-slate-900 px-4 font-medium text-white hover:bg-slate-700">
				Sign in
			</button>
		</form>
	{/if}
</div>
