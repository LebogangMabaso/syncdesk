import { describe, expect, it } from 'vitest';
import { safeNext } from './next';

const HERE = 'https://syncdesk.example';

describe('safeNext', () => {
	it('returns to the page someone wanted', () => {
		expect(safeNext('/events/7?a=b', HERE)).toBe('/events/7?a=b');
	});

	it.each([
		null,
		'//evil.example',
		'https://evil.example/x',
		'/\\evil.example',
		'javascript:x',
		'//'
	])('does not leave this site for %s', (next) => {
		expect(safeNext(next, HERE)).toBe('/');
	});
});
