// Test the built application's help affordances with fake account/runtime data.
// This isolated HTTP fixture is for the web app; offline-reader tests use file://.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile, access } from 'node:fs/promises';
import { resolve, dirname, extname, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium, expect } from '@playwright/test';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const frontend = resolve(root, 'frontend/dist');
const server = createServer(async (request, response) => {
  try {
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    const path = pathname.startsWith('/Documentation/') ? resolve(root, '.' + pathname) : resolve(frontend, '.' + (pathname === '/' ? '/index.html' : pathname));
    if (!path.startsWith(root + sep)) throw new Error('Invalid fixture path');
    const contents = await readFile(path);
    const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml' };
    response.writeHead(200, { 'Content-Type': types[extname(path)] || 'application/octet-stream' });
    response.end(contents);
  } catch { response.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
let executablePath;
for (const candidate of [process.env.CYDOC_TEST_BROWSER, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Google/Chrome/Application/chrome.exe']) {
  if (candidate && await access(candidate).then(() => true, () => false)) { executablePath = candidate; break; }
}
let browser;
try {
  browser = await chromium.launch({ headless: true, executablePath });
  const context = await browser.newContext();
  context.setDefaultTimeout(5000);
  let authenticated = false;
  let eventSocket;
  const driveActions = [];
  const drivePrompt = id => ({ type: 'drive_auth_required', id, notebook_id: 'Drive test', status: 'waiting', url: origin + '/drive-test-consent' });
  await context.route(origin + '/drive-test-consent', route => route.fulfill({ contentType: 'text/html', body: '<p>Consent test complete. Close this window.</p>' }));
  await context.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    const driveAction = path.match(/^\/api\/drive\/(auto|manual|cancel)\/(retry|cancel)$/);
    if (driveAction) {
      const [, id, action] = driveAction;
      driveActions.push({ id, action });
      await route.fulfill({ json: { ok: true } });
      eventSocket.send(JSON.stringify({ ...drivePrompt(id), type: action === 'cancel' ? 'drive_auth_failed' : id === 'manual' ? 'drive_auth_failed' : 'drive_auth_done', status: action === 'cancel' ? 'cancelled' : id === 'manual' ? 'error' : 'done', error: id === 'manual' ? 'Autorisation Drive non transmise (HTTP 403).' : null }));
      return;
    }
    const responses = {
      '/api/auth/status': { authenticated, method: 'oauth', email: null, login_pending: false, adc_command: 'gcloud auth application-default login', token_storage: 'test' },
      '/api/info': { version: '0.3.0', mcp_url: origin + '/mcp', notebooks_dir: 'test', backend_dir: 'test', mcp_stdio: { command: 'uv', args: [] }, accelerators: ['NONE'] },
      '/api/update': { current: '0.3.0', repo: '', install_mode: 'git', installing: false },
      '/api/activity': [], '/api/notebooks': [], '/api/runtimes': [], '/api/drive': [],
      '/api/uploads': { transfers: [], requests: [] },
      '/api/usage': { balance: null, rate_per_hour: null, assignments: null },
      '/api/settings': { auto_stop_minutes: 60 },
      '/api/cyeip': { url: 'ws://127.0.0.1/cyeip', app_id: 'mrmybal.cycolabconnect', token_file: 'test', capabilities: [] },
      '/api/logs': { entries: [] }, '/api/mcp/connections': [],
    };
    await route.fulfill({ json: responses[path] ?? {} });
  });
  await context.routeWebSocket('**/api/events', socket => { eventSocket = socket; socket.onMessage(() => {}); });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin, { waitUntil: 'domcontentloaded', timeout: 15000 });
  await expect(page.getByRole('link', { name: 'Aide · Premiers pas (F1)' })).toHaveAttribute('href', `${origin}/Documentation/Documentation.html#/fr/quickstart/first-run`);
  const assertF1 = async suffix => {
    const popupPromise = context.waitForEvent('page');
    await page.keyboard.press('F1');
    const popup = await popupPromise;
    await expect(popup).toHaveURL(origin + '/Documentation/Documentation.html' + suffix);
    await expect(popup.locator('main h1')).toBeVisible();
    await popup.close();
  };
  await assertF1('#/fr/quickstart/first-run');
  authenticated = true;
  await page.reload({ waitUntil: 'domcontentloaded', timeout: 15000 });
  const help = page.getByRole('link', { name: 'Aide', exact: true });
  await expect(help).toHaveAttribute('href', origin + '/Documentation/Documentation.html#/fr/mcp');
  await page.getByRole('button', { name: 'Ressources', exact: true }).click();
  await expect(help).toHaveAttribute('href', origin + '/Documentation/Documentation.html#/fr/runtimes/resources');
  await assertF1('#/fr/runtimes/resources');
  await page.getByRole('button', { name: 'Fichiers', exact: true }).click();
  await expect(help).toHaveAttribute('href', origin + '/Documentation/Documentation.html#/fr/files/paths');
  await page.getByRole('button', { name: 'Paramètres', exact: true }).click();
  await assertF1('#/fr/configuration/settings');
  await page.locator('.modal').getByRole('button', { name: 'Annuler', exact: true }).click();
  eventSocket.send(JSON.stringify(drivePrompt('auto')));
  const openGoogle = page.getByRole('button', { name: 'Ouvrir la fenêtre Google' });
  await expect(openGoogle).toBeVisible();
  const consentPromise = context.waitForEvent('page');
  await openGoogle.click();
  const consent = await consentPromise;
  await expect(consent).toHaveURL(origin + '/drive-test-consent');
  await consent.close();
  await expect(page.locator('.drive-consent')).toHaveCount(0);
  assert.deepEqual(driveActions, [{ id: 'auto', action: 'retry' }]);
  eventSocket.send(JSON.stringify(drivePrompt('manual')));
  await page.getByRole('button', { name: 'J’ai autorisé · Vérifier' }).click();
  await expect(page.locator('.drive-consent')).toContainText('HTTP 403');
  await page.locator('.drive-consent').getByRole('button', { name: 'Fermer', exact: true }).click();
  eventSocket.send(JSON.stringify(drivePrompt('cancel')));
  await page.locator('.drive-consent').getByRole('button', { name: 'Annuler', exact: true }).click();
  await expect(page.locator('.drive-consent')).toHaveCount(0);
  assert.deepEqual(driveActions, [{ id: 'auto', action: 'retry' }, { id: 'manual', action: 'retry' }, { id: 'cancel', action: 'cancel' }]);
  assert.deepEqual(errors, []);
  console.log('Verified Help/F1 and built-app Drive consent: popup-close confirmation, manual confirmation, propagation error and cancellation with isolated fixture data.');
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
