import { defineConfig } from '@playwright/test';

export default defineConfig({
	webServer: {
		command: 'npm run build && npm run preview',
		port: 4173,
		env: { API_URL: 'http://127.0.0.1:9' }
	},
	testMatch: '**/*.e2e.{ts,js}'
});
