import type { EventFilter } from './types';

interface ListOptions {
	status?: EventFilter | null;
	q?: string;
	page?: number;
}

/** The address of the event list with these filters. */
export function listLink({ status, q, page }: ListOptions): string {
	const query = new URLSearchParams();
	if (status) query.set('status', status);
	if (q) query.set('q', q);
	if (page && page > 1) query.set('page', String(page));
	return query.size > 0 ? `/?${query}` : '/';
}
