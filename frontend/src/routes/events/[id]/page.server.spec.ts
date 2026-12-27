import { describe, expect, it, vi } from 'vitest';
import { actions, load } from './+page.server';

const answer = (status: number) => vi.fn(() => Promise.resolve(new Response('{}', { status })));

const signedIn = () => ({ locals: { token: 'made-up' }, cookies: { delete: vi.fn() } });

function loadWith(id: string, fetch: () => Promise<Response>) {
	return load({ ...signedIn(), fetch, params: { id } } as unknown as Parameters<typeof load>[0]);
}

function retryWith(fields: Record<string, string>, fetch: () => Promise<Response>) {
	const request = new Request('http://localhost/', {
		method: 'POST',
		body: new URLSearchParams(fields)
	});
	return actions.retry({
		...signedIn(),
		fetch,
		request,
		params: { id: '7' }
	} as unknown as Parameters<typeof actions.retry>[0]);
}

describe('event page', () => {
	it.each(['abc', '../events', '7/retry', '-1'])('answers 404 for the id %s', async (id) => {
		const fetch = answer(200);
		await expect(loadWith(id, fetch)).rejects.toMatchObject({ status: 404 });
		expect(fetch).not.toHaveBeenCalled();
	});

	it('answers 404 when the API does not know the event', async () => {
		await expect(loadWith('7', answer(404))).rejects.toMatchObject({ status: 404 });
	});

	it.each([
		[{}, false],
		[{ confirm_new_card: 'yes' }, true]
	])('retries, and only confirms a new card when ticked: %o', async (fields, confirmed) => {
		const fetch = answer(202);
		const result = await retryWith(fields, fetch);

		expect(fetch).toHaveBeenCalledWith(
			expect.stringMatching(/\/api\/events\/7\/retry$/),
			expect.objectContaining({
				method: 'POST',
				body: JSON.stringify({ confirm_new_card: confirmed })
			})
		);
		expect(result).toEqual({ message: 'SyncDesk will try again now.' });
	});

	it('explains when the event can no longer be retried', async () => {
		expect(await retryWith({}, answer(409))).toMatchObject({ status: 409 });
	});
});
