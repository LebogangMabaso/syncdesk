import { API_URL } from '$app/env/private';
import { error } from '@sveltejs/kit';

/** Call FastAPI from the SvelteKit server. Throws the 503 page if it cannot be reached. */
export async function callApi(
	fetch: typeof globalThis.fetch,
	path: string,
	options: RequestInit = {}
): Promise<Response> {
	let response: Response;
	try {
		response = await fetch(`${API_URL}${path}`, {
			signal: AbortSignal.timeout(5000),
			...options
		});
	} catch {
		error(503, 'The SyncDesk API is not answering.');
	}
	if (response.status >= 500) {
		error(503, 'The SyncDesk API had a problem.');
	}
	return response;
}
