import { API_URL } from '$app/env/private';
import { error, redirect, type RequestEvent } from '@sveltejs/kit';

export const SESSION_COOKIE = 'syncdesk_session';

type ApiEvent = Pick<RequestEvent, 'fetch' | 'locals' | 'cookies'>;

/** Call FastAPI from the SvelteKit server. Throws the 503 page if it cannot be reached. */
export async function callApi(
	{ fetch, locals }: Pick<ApiEvent, 'fetch' | 'locals'>,
	path: string,
	options: { method?: string; json?: unknown } = {}
): Promise<Response> {
	const headers = new Headers();
	if (locals.token) headers.set('Authorization', `Bearer ${locals.token}`);
	if (options.json !== undefined) headers.set('Content-Type', 'application/json');

	let response: Response;
	try {
		response = await fetch(`${API_URL}${path}`, {
			method: options.method ?? 'GET',
			headers,
			body: options.json === undefined ? undefined : JSON.stringify(options.json),
			signal: AbortSignal.timeout(5000)
		});
	} catch {
		error(503, 'The SyncDesk API is not answering.');
	}
	// 503 is the API's own "not set up" answer, which the sign-in page explains.
	if (response.status >= 500 && response.status !== 503) {
		error(503, 'The SyncDesk API had a problem.');
	}
	return response;
}

/** The same, for pages that need a sign-in: an ended session goes to the sign-in page. */
export async function callApiSignedIn(
	event: ApiEvent,
	path: string,
	options: { method?: string; json?: unknown } = {}
): Promise<Response> {
	const response = await callApi(event, path, options);
	if (response.status === 401) {
		event.cookies.delete(SESSION_COOKIE);
		redirect(303, '/login?ended=1');
	}
	if (response.status >= 500) error(503, 'The SyncDesk API had a problem.');
	return response;
}
