import { expect, test } from '@playwright/test';

// playwright.config.ts points API_URL at a closed port, so the API is always down here.
test('explains what is wrong and offers a way forward when the API is down', async ({ page }) => {
	await page.goto('/?status=retrying');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(
		"SyncDesk can't load this right now"
	);
	await expect(page.getByText('API unavailable')).toBeVisible();
	await expect(page.getByRole('link', { name: 'Try again' })).toHaveAttribute(
		'href',
		'/?status=retrying'
	);
});
