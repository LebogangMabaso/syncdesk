// A fixed time zone, so the server and the browser always write the same text.
const format = new Intl.DateTimeFormat('en-GB', {
	dateStyle: 'medium',
	timeStyle: 'short',
	timeZone: 'UTC'
});

export function formatTime(iso: string): string {
	return `${format.format(new Date(iso))} UTC`;
}
