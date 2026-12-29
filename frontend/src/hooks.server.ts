import { SESSION_COOKIE } from '#lib/server/api.ts';
import { redirect } from '@sveltejs/kit';
import type { Handle } from '@sveltejs/kit/hooks';

// The webhook has no sign-in: the API checks GitHub's signature instead.
const PUBLIC_ROUTES = ['/login', '/logout', '/webhooks/github'];

/** Runs before every page and form action. */
export const handle: Handle = async ({ event, resolve }) => {
	event.locals.token = event.cookies.get(SESSION_COOKIE) ?? null;

	// This only sends people to the right page. The API checks the token on every call.
	const isPublic = event.route.id !== null && PUBLIC_ROUTES.includes(event.route.id);
	if (!event.locals.token && !isPublic) {
		const next = event.url.pathname + event.url.search;
		redirect(303, next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`);
	}

	const response = await resolve(event);
	response.headers.set('X-Frame-Options', 'DENY');
	response.headers.set('X-Content-Type-Options', 'nosniff');
	response.headers.set('Referrer-Policy', 'same-origin');
	// So Back does not show the dashboard again after signing out on a shared computer.
	response.headers.set('Cache-Control', 'private, no-store');
	return response;
};
