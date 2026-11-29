import assert from 'node:assert/strict';
import { readFile, writeFile, mkdir, cp, access } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, resolve, join } from 'node:path';
import { chromium, expect } from '@playwright/test';
import { createDocumentation, hasAnchor } from 'cydoc';
import { Marked } from 'marked';

const workspace = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const root = resolve(workspace, '..');
const output = join(root, 'Documentation');
const artifacts = join(workspace, 'artifacts');
const data = JSON.parse(await readFile(join(output, 'DocData/manifest.json'), 'utf8'));
const docs = createDocumentation(data);
assert.deepEqual(docs.availableLocales().map(item => item.code), ['en', 'fr']);
const originals = data.pages.filter(page => page.locale === 'en');
for (const original of originals) {
  const french = data.pages.find(page => page.id === original.id && page.locale === 'fr');
  assert(french, `Missing French page: ${original.id}`);
  assert.deepEqual(french.headings.map(item => item.id), original.headings.map(item => item.id));
  for (const key of ['parent', 'previous', 'next']) assert.equal(french[key], original[key]);
  assert.notEqual(french.text, original.text, `Untranslated page: ${original.id}`);
  assert(!/DocAI|translation-report|audit results/.test(original.text));
}
assert.equal(data.pages.length, originals.length * 2);

// Check local README/legacy-guide links, including routed CyDoc destinations.
const marked = new Marked();
for (const name of ['README.md', 'README.fr.md', 'backend/README.md', 'docs/CYEIP.en.md', 'docs/CYEIP.fr.md', 'docs/CYINSTALLER.en.md', 'docs/CYINSTALLER.fr.md']) {
  const source = await readFile(join(root, name), 'utf8');
  const html = marked.parse(source);
  for (const match of html.matchAll(/(?:href|src)="([^"<>]+)"/g)) {
    const href = match[1];
    if (/^[a-z]+:|^#|^\/\//i.test(href)) continue;
    const url = new URL(href, pathToFileURL(join(root, name)));
    await access(fileURLToPath(url));
    if (url.hash.startsWith('#/')) {
      const [, locale, id, anchor] = url.hash.split('/').map(decodeURIComponent);
      const target = docs.resolve(id, locale);
      assert(target, `Broken route in ${name}: ${href}`);
      if (anchor) assert(hasAnchor(target.page, anchor), `Broken anchor in ${name}: ${href}`);
    }
  }
}
const oldReadmeAnchors = ['cycolabconnect', 'démarrage', 'fonctionnalités', 'envoyer-des-fichiers-à-colab', 'connecter-un-agent-mcp', 'mises-à-jour', 'publier-une-version', 'connecter-vos-applications-via-cyeip', 'configuration', 'développement', 'limites', 'licence'];
const readme = await readFile(join(root, 'README.md'), 'utf8');
for (const id of oldReadmeAnchors) assert(readme.includes(`id="${id}"`) || ['configuration', 'cycolabconnect'].includes(id));

await mkdir(artifacts, { recursive: true });
// An encoded path containing spaces and accents also exercises relocatability.
const copy = join(artifacts, 'Offline vérification', 'Documentation');
await cp(output, copy, { recursive: true });
const base = pathToFileURL(join(copy, 'Documentation.html')).href;
let executablePath;
for (const candidate of [process.env.CYDOC_TEST_BROWSER, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Google/Chrome/Application/chrome.exe']) {
  if (candidate && await access(candidate).then(() => true, () => false)) { executablePath = candidate; break; }
}
const browser = await chromium.launch({ headless: true, executablePath });
const errors = [], failures = [], network = [];
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await context.setOffline(true);
  context.on('request', request => { if (/^https?:/.test(request.url())) network.push(request.url()); });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  page.on('requestfailed', request => failures.push(`${request.url()}: ${request.failure()?.errorText}`));
  const visit = async (locale, id, anchor = '') => {
    await page.goto(`${base}#/${locale}/${id}${anchor ? `/${encodeURIComponent(anchor)}` : ''}`);
    const target = data.pages.find(item => item.id === id && item.locale === locale);
    await expect(page.locator('main h1')).toHaveText(target.title);
    if (anchor) await expect(page.locator(`main [id="${anchor}"]`)).toBeVisible();
    await expect(page.locator('.side-nav a[aria-current="page"]')).toHaveAttribute('data-page', id);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, `Horizontal overflow: ${locale}/${id}`);
  };

  for (const locale of ['en', 'fr']) {
    for (const original of originals) await visit(locale, original.id);
    await visit(locale, 'overview');
    await page.screenshot({ path: join(artifacts, `overview-${locale}.png`), fullPage: true });
    const diagram = page.locator('.diagram-expand');
    await diagram.click();
    await expect(page.locator('.diagram-dialog[open] svg')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.locator('.diagram-dialog[open]')).toHaveCount(0);
    await expect(diagram).toBeFocused();
    await page.locator('.pagination-next').click();
    await expect(page.locator('main h1')).toHaveText(data.pages.find(p => p.id === 'quickstart' && p.locale === locale).title);
    await expect(page.locator('main').getByText(locale === 'en' ? 'Expected result' : 'Résultat attendu', { exact: true })).toHaveCount(4);
    await page.screenshot({ path: join(artifacts, `quickstart-${locale}.png`), fullPage: true });

    await visit(locale, 'runtimes', 'lifecycle');
    const graph = page.locator('[data-cydoc-id="runtime-flow"]');
    await expect(graph.locator('.graph-node')).toHaveCount(4);
    const explore = graph.locator('[data-graph="explore"]');
    await explore.click();
    await expect(explore).toHaveAttribute('aria-pressed', 'true');
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Escape');
    await expect(explore).toHaveAttribute('aria-pressed', 'false');
    await graph.locator('.graph-text-view summary').click();
    await expect(graph.locator('.graph-node-list > li')).toHaveCount(4);
    await graph.locator('[data-graph-search]').fill(locale === 'en' ? 'computer' : 'ordinateur');
    await expect(graph.locator('.graph-node-list > li')).toHaveCount(1);
    await graph.locator('[data-locate-node="save"]').click();
    await expect(graph.locator('[data-node="save"]')).toHaveAttribute('aria-pressed', 'true');
    await graph.locator('.graph-node-list a').click();
    await expect(page).toHaveURL(/#\/(en|fr)\/files\/tutorial/);

    await visit(locale, 'troubleshooting', 'transfers');
    await page.locator('.locale-control select').selectOption(locale === 'en' ? 'fr' : 'en');
    await expect(page).toHaveURL(new RegExp(`#/${locale === 'en' ? 'fr' : 'en'}/troubleshooting/transfers`));
  }

  await visit('en', 'overview');
  await page.keyboard.press('Control+k');
  await page.locator('#documentation-search input[type="search"]').fill('confirmed bytes');
  await expect(page.locator('#search-results a').first()).toBeVisible();
  assert.match(await page.locator('#search-results').innerText(), /[Tt]ransfer|[Pp]ath/);
  await page.locator('#search-results a').first().click();
  await expect(page).toHaveURL(/#\/en\/(files|troubleshooting)/);
  await page.locator('[data-header-search]').fill('');

  await page.setViewportSize({ width: 390, height: 844 });
  for (const locale of ['en', 'fr']) {
    for (const original of originals) await visit(locale, original.id);
    await visit(locale, 'overview');
    await page.locator('[data-menu]').click();
    await expect(page.locator('.side-nav')).toBeVisible();
    await page.locator('.side-nav a[data-page="notebooks"]').click();
    await expect(page.locator('main h1')).toHaveText(data.pages.find(p => p.id === 'notebooks' && p.locale === locale).title);
    await page.screenshot({ path: join(artifacts, `mobile-${locale}.png`), fullPage: true });
  }

  // Local README rendering uses the real native table and local resources.
  // This verifies a local preview, not GitHub's rendering service.
  for (const locale of ['en', 'fr']) {
    const filename = locale === 'en' ? 'README.md' : 'README.fr.md';
    const source = await readFile(join(root, filename), 'utf8');
    const preview = join(artifacts, `readme-${locale}.html`);
    await writeFile(preview, `<!doctype html><html lang="${locale}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><base href="${pathToFileURL(root + '/').href}"><title>README preview</title><style>body{font:16px/1.6 system-ui,sans-serif;max-width:1000px;margin:32px auto;padding:0 20px;color:#24292f;background:#fff}table{border-collapse:collapse;display:block;overflow:auto;max-width:100%}td,th{border:1px solid #d0d7de;padding:12px}table:first-of-type{display:table;width:100%}pre{overflow:auto;background:#f6f8fa;padding:16px}img{max-width:100%;height:auto}a{color:#0969da}code{overflow-wrap:anywhere}@media(prefers-color-scheme:dark){body{color:#e6edf3;background:#0d1117}pre{background:#161b22}a{color:#58a6ff}}</style>${marked.parse(source)}</html>`);
    await page.setViewportSize({ width: 1200, height: 900 });
    await page.goto(pathToFileURL(preview).href);
    await expect(page.locator('table').first().locator('td')).toHaveCount(3);
    assert(await page.locator('img').evaluateAll(images => images.every(image => image.complete && image.naturalWidth > 0)));
    await page.screenshot({ path: join(artifacts, `readme-${locale}.png`), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, `README mobile overflow: ${locale}`);
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.screenshot({ path: join(artifacts, `readme-mobile-${locale}.png`), fullPage: true });
    await page.emulateMedia({ colorScheme: 'light' });
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(failures, []);
  assert.deepEqual(network, []);
  console.log(`Verified ${data.pages.length} localized pages offline through file://, encoded paths, desktop/mobile, search, anchors, learning paths, diagrams and graph controls. No network requests or browser errors.`);
} finally {
  await browser.close();
}
