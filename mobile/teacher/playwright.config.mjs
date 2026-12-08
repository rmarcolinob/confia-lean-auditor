import {defineConfig} from '@playwright/test';
export default defineConfig({
  testDir: './tests', workers: 1, timeout: 45000,
  use: {baseURL: 'http://localhost:8891', browserName: 'chromium',
    launchOptions: {executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'},
    trace: 'off', screenshot: 'only-on-failure'},
  reporter: [['list'], ['json', {outputFile: `../../artifacts/mobile-teacher/${process.env.CONFIA_MOBILE_EVIDENCE || 'intervencao-02'}/browser-results.json`}]]
});
