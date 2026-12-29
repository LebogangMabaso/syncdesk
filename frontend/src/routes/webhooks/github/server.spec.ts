import { expect, test, vi } from 'vitest';
import { POST } from './+server';

function deliver(body: BodyInit, fetch: unknown) {
	const request = new Request('http://localhost/webhooks/github', {
		method: 'POST',
		headers: { 'X-Hub-Signature-256': 'sha256=made-up', Cookie: 'secret=1' },
		body
	});
	return POST({ request, fetch } as unknown as Parameters<typeof POST>[0]);
}

test('passes on the exact bytes and the signature, but not other headers', async () => {
	const body = new TextEncoder().encode('{ "title":  "caf\\u00e9 é" }\n');
	const fetch = vi.fn((_url: string, options: RequestInit) => {
		const headers = new Headers(options.headers);
		expect(new Uint8Array(options.body as ArrayBuffer)).toEqual(body);
		expect(headers.get('x-hub-signature-256')).toBe('sha256=made-up');
		expect(headers.has('cookie')).toBe(false);
		return Promise.resolve(Response.json({ result: 'queued' }, { status: 202 }));
	});
	const answer = await deliver(body, fetch);
	expect(answer.status).toBe(202);
	expect(await answer.json()).toEqual({ result: 'queued' });
});

test('passes on a refusal, so GitHub shows the delivery as failed', async () => {
	const answer = await deliver('{}', () => Promise.resolve(new Response('{}', { status: 401 })));
	expect(answer.status).toBe(401);
});

test('answers 502 when the API is down', async () => {
	const answer = await deliver('{}', () => Promise.reject(new TypeError('fetch failed')));
	expect(answer.status).toBe(502);
});
