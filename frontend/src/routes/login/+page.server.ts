import { callApi, SESSION_COOKIE } from '#lib/server/api.ts';
import { safeNext } from '#lib/server/next.ts';
import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = ({ locals, url }) => {
	if (locals.token) redirect(303, '/');
	return {
		ended: url.searchParams.has('ended'),
		next: safeNext(url.searchParams.get('next'), url.origin)
	};
};

async function keepSession(event: RequestEvent, response: Response): Promise<never> {
	const session = (await response.json()) as { token: string; max_age_seconds: number };
	event.cookies.set(SESSION_COOKIE, session.token, {
		// httpOnly and secure are SvelteKit's defaults: page scripts cannot read it.
		sameSite: 'lax',
		maxAge: session.max_age_seconds
	});
	redirect(303, safeNext(event.url.searchParams.get('next'), event.url.origin));
}

const PROBLEMS: Record<number, string> = {
	401: 'That password is not right. Try again.',
	422: 'That password is not right. Try again.',
	429: 'Too many wrong passwords. Wait a minute, then try again.',
	503: 'Sign-in is not set up yet. Run syncdesk.set_password in the backend folder, then restart the API.'
};

export const actions: Actions = {
	password: async (event) => {
		const password = (await event.request.formData()).get('password');
		if (typeof password !== 'string' || !password) {
			return fail(400, { message: 'Enter the password.' });
		}
		const response = await callApi(event, '/api/session', { method: 'POST', json: { password } });
		if (!response.ok) {
			return fail(response.status, {
				message: PROBLEMS[response.status] ?? 'Sign-in did not work. Try again.'
			});
		}
		return keepSession(event, response);
	},
	demo: async (event) => {
		const response = await callApi(event, '/api/demo-session', { method: 'POST' });
		if (!response.ok) return fail(response.status, { message: 'The demo is not available.' });
		return keepSession(event, response);
	}
};
