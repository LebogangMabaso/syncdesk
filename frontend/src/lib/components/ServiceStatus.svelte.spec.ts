import { page } from 'vitest/browser';
import { describe, expect, it } from 'vitest';
import { render } from 'vitest-browser-svelte';
import ServiceStatus from './ServiceStatus.svelte';

describe('ServiceStatus', () => {
	it('says the API is connected when online', async () => {
		await render(ServiceStatus, { online: true });

		await expect.element(page.getByText('API connected')).toBeVisible();
	});
	it('says the API is unavailable when offline', async () => {
		await render(ServiceStatus, { online: false });

		await expect.element(page.getByText('API unavailable')).toBeVisible();
	});
});
