import { callApi } from '#lib/server/api.ts';
import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async ({ fetch, locals }) => {
	let demo = false;
	try {
		const response = await callApi({ fetch, locals }, '/api/options');
		if (response.ok) demo = ((await response.json()) as { demo: boolean }).demo;
	} catch {
		// The page itself reports that the API is down. The banner is not worth failing for.
	}
	return { demo, signedIn: locals.token !== null };
};
