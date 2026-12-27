import { expect, test } from '@playwright/test';

const SITE = 'http://127.0.0.1:4175';
const PASSWORD = 'made-up password for tests';

test('a wrong password is explained, and the right one opens the page wanted', async ({
	page,
	context
}) => {
	await page.goto(`${SITE}/?status=retrying`);
	await page.getByLabel('Password').fill('wrong');
	await page.keyboard.press('Enter');
	await expect(page.getByRole('alert')).toHaveText('That password is not right. Try again.');
	expect(await context.cookies()).toEqual([]);

	await page.getByLabel('Password').fill(PASSWORD);
	await page.keyboard.press('Enter');
	await expect(page).toHaveURL(`${SITE}/?status=retrying`);
	await expect(page.getByText('Demo.')).toBeHidden();

	const [cookie] = await context.cookies();
	expect(await page.evaluate(() => document.cookie), 'scripts cannot read the cookie').toBe('');
	expect(await (await page.request.get(SITE)).text()).not.toContain(cookie.value);
});

test('another website cannot sign someone out', async ({ playwright }) => {
	const request = await playwright.request.newContext();
	const response = await request.post(`${SITE}/logout`, {
		headers: { Origin: 'https://evil.example' },
		form: { a: '1' },
		maxRedirects: 0
	});
	expect(response.status()).toBe(403);
});

test('the pages refuse to be framed or stored', async ({ playwright }) => {
	const request = await playwright.request.newContext();
	const headers = (await request.get(`${SITE}/login`)).headers();
	expect(headers['x-frame-options']).toBe('DENY');
	expect(headers['cache-control']).toContain('no-store');
});
