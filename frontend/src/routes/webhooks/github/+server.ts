import { API_URL } from '$app/env/private';
import type { RequestHandler } from './$types';

const PASSED_ON = ['content-type', 'x-hub-signature-256', 'x-github-event', 'x-github-delivery'];

/**
 * Pass a GitHub delivery on to FastAPI, which checks the signature.
 *
 * Only this server is reachable from outside when hosted. The body goes on as raw
 * bytes, because parsing and writing it again could change it and break the signature.
 */
export const POST: RequestHandler = async ({ request, fetch }) => {
	const headers = new Headers();
	for (const name of PASSED_ON) {
		const value = request.headers.get(name);
		if (value !== null) headers.set(name, value);
	}
	const body = await request.arrayBuffer();
	try {
		// GitHub waits 10 seconds, so give up a little earlier and say why.
		const signal = AbortSignal.timeout(8000);
		const answer = await fetch(`${API_URL}/webhooks/github`, {
			method: 'POST',
			headers,
			body,
			signal
		});
		return new Response(await answer.arrayBuffer(), {
			status: answer.status,
			headers: { 'Content-Type': 'application/json' }
		});
	} catch {
		return Response.json({ detail: 'The SyncDesk API is not answering' }, { status: 502 });
	}
};
