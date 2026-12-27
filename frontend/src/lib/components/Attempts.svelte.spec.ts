import { page } from 'vitest/browser';
import { describe, expect, it } from 'vitest';
import { render } from 'vitest-browser-svelte';
import type { Attempt } from '#lib/types.ts';
import Attempts from './Attempts.svelte';

const attempt = (changes: Partial<Attempt> = {}): Attempt => ({
	started_at: '2026-01-01T10:00:00Z',
	finished_at: '2026-01-01T10:00:01Z',
	outcome: 'synced',
	http_status: null,
	what_happened: null,
	after_manual_retry: false,
	...changes
});

describe('Attempts', () => {
	it('tells the story in order, including a manual retry', async () => {
		await render(Attempts, {
			attempts: [
				attempt({ outcome: 'failed', http_status: 503, what_happened: 'Trello had a problem.' }),
				attempt({ after_manual_retry: true })
			]
		});

		const items = page.getByRole('listitem');
		await expect
			.element(items.nth(0))
			.toHaveTextContent(
				'Attempt 1: Failed Trello had a problem. (Trello answered 503) 1 Jan 2026, 10:00 UTC'
			);
		await expect
			.element(items.nth(1))
			.toHaveTextContent('Someone pressed Retry Attempt 2: Worked 1 Jan 2026, 10:00 UTC');
	});

	it('says so when nothing has been tried', async () => {
		await render(Attempts, { attempts: [] });

		await expect.element(page.getByText('SyncDesk has not tried this event yet.')).toBeVisible();
	});
});
