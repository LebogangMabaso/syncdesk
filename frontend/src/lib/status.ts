import type { EventFilter, EventStatus } from './types';

export const STATUS_LABELS: Record<EventStatus, string> = {
	queued: 'Waiting',
	processing: 'Syncing now',
	synced: 'Synced',
	skipped: 'Skipped',
	retrying: 'Retrying',
	needs_attention: 'Needs attention'
};

export const FILTER_LABELS: Record<EventFilter, string> = {
	needs_attention: 'Needs attention',
	retrying: 'Retrying',
	waiting: 'Waiting',
	synced: 'Synced',
	skipped: 'Skipped'
};

export function isFilter(value: string | null): value is EventFilter {
	return value !== null && Object.hasOwn(FILTER_LABELS, value);
}
