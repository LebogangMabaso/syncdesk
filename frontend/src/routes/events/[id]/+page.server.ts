import { callApiSignedIn } from '#lib/server/api.ts';
import type { EventDetail } from '#lib/types.ts';
import { error, fail } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';

// Only digits, so nothing typed in the address can reach a different API path.
function eventPath(id: string): string {
	if (!/^\d{1,9}$/.test(id)) error(404, 'Event not found');
	return `/api/events/${id}`;
}

export const load: PageServerLoad = async (event) => {
	const response = await callApiSignedIn(event, eventPath(event.params.id));
	if (response.status === 404) error(404, 'Event not found');
	return { event: (await response.json()) as EventDetail };
};

export const actions: Actions = {
	retry: async (event) => {
		const form = await event.request.formData();
		const response = await callApiSignedIn(event, `${eventPath(event.params.id)}/retry`, {
			method: 'POST',
			json: { confirm_new_card: form.get('confirm_new_card') === 'yes' }
		});
		if (response.status === 404) error(404, 'Event not found');
		if (!response.ok) {
			return fail(409, {
				message: 'This event has changed since the page loaded. Reload to see its latest status.'
			});
		}
		return { message: 'SyncDesk will try again now.' };
	}
};
