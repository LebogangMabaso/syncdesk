import { defineConfig, devices } from '@playwright/test';

const DEMO_API = 'http://127.0.0.1:8799';

// Made from the made-up password in e2e/password.e2e.ts. It protects nothing.
const TEST_PASSWORD_HASH =
	'scrypt:POpSvvGGKYlJy5x6Ey_PKQ==:q0Ci2aCv4Xpz57wZkwu9kw7sZesSxuumHQyoWH-WaaLhiJR6Z-tOOfwhEAHP7ZDjNHDYivFfl7jsLRHIoCm4Yg==';

/** The real API with its own temporary database, and never a real Trello. */
function api(port: number, env: Record<string, string>) {
	const database = `e2e-${port}.db`;
	return {
		command: `rm -f ${database} && uv run --no-dev alembic upgrade head && uv run --no-dev uvicorn syncdesk.main:app --port ${port}`,
		cwd: '../backend',
		url: `http://127.0.0.1:${port}/health`,
		env: { DATABASE_URL: `sqlite:///./${database}`, TRELLO_API_KEY: '', TRELLO_TOKEN: '', ...env }
	};
}

/** The production build, as it runs when hosted. */
function webApp(port: number, apiUrl: string) {
	const origin = `http://127.0.0.1:${port}`;
	return {
		command: 'node build',
		url: `${origin}/login`,
		env: { HOST: '127.0.0.1', PORT: String(port), ORIGIN: origin, API_URL: apiUrl }
	};
}

// Run `npm run build` first (npm run test:e2e does).
export default defineConfig({
	testDir: 'e2e',
	testMatch: '**/*.e2e.ts',
	fullyParallel: true,
	forbidOnly: !!process.env.CI,
	reporter: 'list',
	use: { baseURL: 'http://127.0.0.1:4173', trace: 'retain-on-failure' },
	projects: [
		{ name: 'desktop', use: { ...devices['Desktop Chrome'] } },
		{ name: 'phone', use: { ...devices['Pixel 7'] } }
	],
	webServer: [
		api(8799, { DEMO_MODE: 'true' }),
		api(8800, { DEMO_MODE: 'false', DASHBOARD_PASSWORD_HASH: TEST_PASSWORD_HASH }),
		webApp(4173, DEMO_API),
		// A copy whose API is always down, and one that asks for a password.
		webApp(4174, 'http://127.0.0.1:9'),
		webApp(4175, 'http://127.0.0.1:8800')
	]
});
