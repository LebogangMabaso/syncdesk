import { expect, test } from '@playwright/test';

// playwright.config.ts points API_URL at a closed port, so the API is always down here.
test('the home page still loads and says so when the API is down', async ({ page }) => {
	await page.goto('/');
	await expect(page.getByRole('heading', { name: 'SyncDesk' })).toBeVisible();
	await expect(page.getByText('API unavailable')).toBeVisible();
});
