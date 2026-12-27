import { describe, expect, it } from 'vitest';
import { load } from './+page.server';

function loadWith(fetch: () => Promise<Response>) {
	return load({ fetch } as unknown as Parameters<typeof load>[0]);
}

describe('home page load', () => {
	it('reports online when the health check succeeds', async () => {
		const data = await loadWith(() => Promise.resolve(new Response('{}', { status: 200 })));
		expect(data).toEqual({ apiOnline: true });
	});

	it('reports offline when the API answers with an error', async () => {
		const data = await loadWith(() => Promise.resolve(new Response('{}', { status: 503 })));
		expect(data).toEqual({ apiOnline: false });
	});

	it('reports offline when the API cannot be reached', async () => {
		const data = await loadWith(() => Promise.reject(new TypeError('fetch failed')));
		expect(data).toEqual({ apiOnline: false });
	});
});
