import { callApiSignedIn } from '#lib/server/api.ts';
import { isFilter } from '#lib/status.ts';
import type { EventPage } from '#lib/types.ts';
import type { PageServerLoad } from './$types';

// The filters live in the URL, so a filtered list can be bookmarked and Back works.
export const load: PageServerLoad = async (event) => {
	const { url } = event;
	const requested = url.searchParams.get('status');
	const status = isFilter(requested) ? requested : null;
	const q = (url.searchParams.get('q') ?? '').trim().slice(0, 200);
	const page = Number(url.searchParams.get('page'));

	const query = new URLSearchParams();
	if (status) query.set('status', status);
	if (q) query.set('q', q);
	if (Number.isInteger(page) && page > 1 && page <= 100_000) query.set('page', String(page));

	const response = await callApiSignedIn(event, `/api/events?${query}`);
	// Sent with the page, so the server and the browser work out the same "5 minutes ago".
	const now = new Date().toISOString();
	return { status, q, now, list: (await response.json()) as EventPage };
};
