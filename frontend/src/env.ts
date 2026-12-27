import { defineEnvVars } from '@sveltejs/kit/env';

export const variables = defineEnvVars({
	API_URL: {
		description: 'Address of the FastAPI backend. Server-only: the browser never sees it.',
		schema: (value) => value || 'http://127.0.0.1:8000'
	}
});
