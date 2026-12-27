import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

async function openDemo(page: Page, path = '/') {
	await page.goto(path);
	await page.getByRole('button', { name: 'Open the demo' }).click();
	await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible();
}

async function expectAccessible(page: Page) {
	const { violations } = await new AxeBuilder({ page }).analyze();
	expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(' ')}`)).toEqual([]);
	const fits = await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
	expect(fits, 'the page must not scroll sideways').toBe(true);
}

test('signed-out visitors are sent to sign in, then to the page they wanted', async ({ page }) => {
	await page.goto('/?status=skipped');
	await expect(page).toHaveURL('/login?next=%2F%3Fstatus%3Dskipped');
	await page.getByRole('button', { name: 'Open the demo' }).click();
	await expect(page).toHaveURL('/?status=skipped');
	await expect(page.getByRole('heading', { name: '1 event' })).toBeVisible();
});

test('signing out closes the dashboard, even with the Back button', async ({ page, context }) => {
	await openDemo(page);
	const [cookie] = await context.cookies();
	expect(cookie).toMatchObject({ httpOnly: true, secure: true, sameSite: 'Lax' });

	await page.getByRole('button', { name: 'Sign out' }).click();
	await expect(page).toHaveURL('/login');
	await page.goBack();
	await expect(page).toHaveURL(/\/login/);

	// The old cookie must be useless too, not just forgotten by this browser.
	await context.addCookies([cookie]);
	await page.goto('/');
	await expect(page).toHaveURL('/login?ended=1');
});

test('a count filters the list, and search narrows it', async ({ page }) => {
	await openDemo(page);
	await page.getByRole('link', { name: /Synced/ }).click();
	await expect(page).toHaveURL('/?status=synced');
	await page.getByLabel('Search').fill('pickup');
	await page.getByRole('button', { name: 'Apply' }).click();
	await expect(page.getByRole('listitem')).toHaveCount(1);
	await expect(page.getByRole('listitem')).toContainText('Let customers choose a pickup time');

	await page.getByLabel('Search').fill('no such thing');
	await page.getByRole('button', { name: 'Apply' }).click();
	await expect(page.getByText('No events match.')).toBeVisible();
});

test('the pages pass automatic accessibility checks', async ({ page }) => {
	await page.goto('/login');
	await expectAccessible(page);
	await openDemo(page);
	await expectAccessible(page);
	for (const title of ['Checkout button', 'Add a gluten-free filter', 'Email receipts']) {
		await page.goto('/');
		await page.getByRole('link', { name: title }).click();
		await expect(page.getByRole('heading', { name: 'What happened' })).toBeVisible();
		await expectAccessible(page);
	}
	await page.goto('/events/999');
	await expect(page.getByRole('heading', { name: 'There is nothing here' })).toBeVisible();
	await expectAccessible(page);
});

test('explains what is wrong when the API is down', async ({ page, context }) => {
	const down = 'http://127.0.0.1:4174';
	await context.addCookies([{ name: 'syncdesk_session', value: 'made-up', url: down }]);
	await page.goto(`${down}/?status=retrying`);
	await expect(page.getByText('API unavailable')).toBeVisible();
	await expect(page.getByRole('link', { name: 'Try again' })).toHaveAttribute(
		'href',
		'/?status=retrying'
	);
	await expectAccessible(page);
});

// This changes the shared demo data, so it runs once and uses an event no other test needs.
test('retry fixes an event and the page updates by itself', async ({ page }, info) => {
	test.skip(info.project.name !== 'desktop', 'changes shared data, so it runs once');
	await openDemo(page);
	await page.getByRole('link', { name: 'Cake photos load slowly on phones' }).click();
	await expect(page.getByText('Trello did not accept the API key or token.').first()).toBeVisible();
	await page.getByRole('button', { name: 'Retry now' }).click();
	await expect(page.getByText('Someone pressed Retry')).toBeVisible();
	await expect(page.getByRole('main').getByRole('status')).toHaveText('✓ Synced');
	await expect(page.getByRole('button', { name: 'Retry now' })).toBeHidden();
});
