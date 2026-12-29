import { expect, test } from 'vitest';
import { render } from 'vitest-browser-svelte';
import RelativeTime from './RelativeTime.svelte';

const iso = '2026-01-10T11:55:00Z';
const now = '2026-01-10T12:00:00Z';

test('shows how long ago it was', async () => {
	const screen = await render(RelativeTime, { iso, now });
	await expect.element(screen.getByText('5 minutes ago')).toBeInTheDocument();
});

test('updates when the time moves on', async () => {
	const screen = await render(RelativeTime, { iso, now });
	await screen.rerender({ iso, now: '2026-01-10T12:01:00Z' });
	await expect.element(screen.getByText('6 minutes ago')).toBeInTheDocument();
});

test('keeps the exact time', async () => {
	const screen = await render(RelativeTime, { iso, now });
	const time = screen.container.querySelector('time');
	expect(time?.getAttribute('datetime')).toBe(iso);
	expect(time?.getAttribute('title')).toBe('10 Jan 2026, 11:55 UTC');
});
