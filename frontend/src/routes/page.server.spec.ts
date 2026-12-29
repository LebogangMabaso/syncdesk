import { describe, expect, it, vi } from 'vitest';
import { load } from './+page.server';

const LIST = { counts: {}, events: [], total: 0, page: 1, pages: 1 };

const signedIn = () => ({ locals: { token: 'made-up' }, cookies: { delete: vi.fn() } });

function loadWith(search: string, fetch: unknown) {
	const url = new URL(`http://localhost/${search}`);
	return load({ ...signedIn(), fetch, url } as unknown as Parameters<typeof load>[0]);
}

describe('event list load', () => {
	it('passes the filters in the address on to the API', async () => {
		const fetch = vi.fn(() => Promise.resolve(Response.json(LIST)));
		const data = await loadWith('?status=retrying&q=%20login%20%26%20out&page=2', fetch);

		expect(fetch).toHaveBeenCalledWith(
			expect.stringMatching(/\/api\/events\?status=retrying&q=login\+%26\+out&page=2$/),
			expect.anything()
		);
		expect(data).toEqual({
			status: 'retrying',
			q: 'login & out',
			now: expect.stringMatching(/^\d{4}-\d\d-\d\dT[\d:.]+Z$/) as string,
			list: LIST
		});
	});

	it('ignores filters that make no sense', async () => {
		const fetch = vi.fn(() => Promise.resolve(Response.json(LIST)));
		await loadWith('?status=toString&page=-3', fetch);

		expect(fetch).toHaveBeenCalledWith(
			expect.stringMatching(/\/api\/events\?$/),
			expect.anything()
		);
	});

	it('sends the token, and goes to sign-in when the API refuses it', async () => {
		const fetch = vi.fn((_url: string, options: RequestInit) => {
			expect(new Headers(options.headers).get('Authorization')).toBe('Bearer made-up');
			return Promise.resolve(new Response('{}', { status: 401 }));
		});
		await expect(loadWith('', fetch)).rejects.toMatchObject({
			status: 303,
			location: '/login?ended=1'
		});
	});

	it.each([
		['cannot be reached', () => Promise.reject(new TypeError('fetch failed'))],
		['has a problem', () => Promise.resolve(new Response('oops', { status: 500 }))]
	])('shows the 503 page when the API %s', async (_, fetch) => {
		await expect(loadWith('', fetch)).rejects.toMatchObject({ status: 503 });
	});
});
