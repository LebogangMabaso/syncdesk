import { API_URL } from '$app/env/private';
import type { PageServerLoad } from './$types';

// Runs on the SvelteKit server before the page renders, never in the browser.
export const load: PageServerLoad = async ({ fetch }) => {
	try {
		const response = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(3000) });
		return { apiOnline: response.ok };
	} catch {
		// The backend is down or too slow. The page still renders and says so.
		return { apiOnline: false };
	}
};
