// These mirror the response models in backend/syncdesk/dashboard.py.

export type EventStatus =
	'queued' | 'processing' | 'synced' | 'skipped' | 'retrying' | 'needs_attention';

export type EventFilter = 'waiting' | 'synced' | 'retrying' | 'needs_attention' | 'skipped';

export interface EventSummary {
	id: number;
	status: EventStatus;
	action: string;
	repository: string;
	issue_number: number;
	issue_title: string;
	received_at: string;
	next_attempt_at: string | null;
}

export interface EventPage {
	counts: Record<EventFilter, number>;
	events: EventSummary[];
	total: number;
	page: number;
	pages: number;
}

export interface Attempt {
	started_at: string;
	finished_at: string | null;
	outcome: 'synced' | 'skipped' | 'failed' | 'interrupted' | null;
	http_status: number | null;
	what_happened: string | null;
	after_manual_retry: boolean;
}

export interface EventDetail extends EventSummary {
	issue_url: string;
	problem: { code: string; what_happened: string; what_to_do: string } | null;
	can_retry: boolean;
	can_confirm_new_card: boolean;
	attempts: Attempt[];
}
