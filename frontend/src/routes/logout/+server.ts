import { callApi, SESSION_COOKIE } from '#lib/server/api.ts';
import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

// POST only. If a link could sign people out, any page could do it to them.
export const POST: RequestHandler = async ({ fetch, locals, cookies }) => {
	try {
		await callApi({ fetch, locals }, '/api/session', { method: 'DELETE' });
	} catch {
		// Still forget the cookie here. The session itself ends within 12 hours.
	}
	cookies.delete(SESSION_COOKIE);
	redirect(303, '/login');
};
