/** Only ever an address on this site, so a link cannot send people somewhere else. */
export function safeNext(next: string | null, origin: string): string {
	try {
		const url = new URL(next ?? '/', origin);
		if (url.origin === origin) return url.pathname + url.search;
	} catch {
		// Not an address at all.
	}
	return '/';
}
