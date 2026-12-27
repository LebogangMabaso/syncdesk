// See https://svelte.dev/docs/kit/types#app.d.ts
// for information about these interfaces
declare global {
	namespace App {
		interface Locals {
			/** Proof of sign-in, sent to the API. Null when signed out. Never sent to page code. */
			token: string | null;
		}
	}
}

export {};
