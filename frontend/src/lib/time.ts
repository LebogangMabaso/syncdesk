// A fixed time zone, so the server and the browser always write the same text.
const format = new Intl.DateTimeFormat('en-GB', {
	dateStyle: 'medium',
	timeStyle: 'short',
	timeZone: 'UTC'
});

export function formatTime(iso: string): string {
	return `${format.format(new Date(iso))} UTC`;
}

const relative = new Intl.RelativeTimeFormat('en-GB');

// `now` is passed in, so the server and the browser agree and tests can choose the time.
export function relativeTime(iso: string, now: string): string {
	const seconds = Math.max(0, (Date.parse(now) - Date.parse(iso)) / 1000);
	if (seconds < 60) return 'just now';
	if (seconds < 3600) return relative.format(-Math.floor(seconds / 60), 'minute');
	if (seconds < 86400) return relative.format(-Math.floor(seconds / 3600), 'hour');
	return relative.format(-Math.floor(seconds / 86400), 'day');
}
