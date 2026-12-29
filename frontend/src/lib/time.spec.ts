import { expect, test } from 'vitest';
import { relativeTime } from './time.ts';

const NOW = '2026-01-10T12:00:00Z';

test.each([
	['2026-01-10T11:59:01Z', 'just now'],
	['2026-01-10T12:00:05Z', 'just now'], // the two clocks can differ slightly
	['2026-01-10T11:59:00Z', '1 minute ago'],
	['2026-01-10T11:00:01Z', '59 minutes ago'],
	['2026-01-10T11:00:00Z', '1 hour ago'],
	['2026-01-09T12:00:01Z', '23 hours ago'],
	['2026-01-09T12:00:00Z', '1 day ago'],
	['2026-01-03T12:00:00Z', '7 days ago']
])('%s is shown as "%s"', (iso, words) => {
	expect(relativeTime(iso, NOW)).toBe(words);
});
