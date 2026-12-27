import { page } from 'vitest/browser';
import { describe, expect, it } from 'vitest';
import { render } from 'vitest-browser-svelte';
import StatusBadge from './StatusBadge.svelte';

describe('StatusBadge', () => {
	it.each([
		['synced', '✓', 'Synced'],
		['retrying', '↻', 'Retrying'],
		['needs_attention', '!', 'Needs attention']
	] as const)('shows %s as an icon and words', async (status, icon, words) => {
		await render(StatusBadge, { status });

		await expect.element(page.getByText(words)).toBeVisible();
		// The icon is only decoration, so screen readers skip it and read the words.
		await expect.element(page.getByText(icon)).toHaveAttribute('aria-hidden', 'true');
	});
});
