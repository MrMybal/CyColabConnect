import { readFile, writeFile, mkdir, copyFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { resolve, dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { readFrontmatter } from 'cydoc/compiler';

const workspace = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const root = resolve(workspace, '..');
const mode = process.argv[2] || 'build';
if (!['build', 'check'].includes(mode)) throw new Error('Use build or check');
const archive = await readFile(join(workspace, 'vendor/cydoc-0.2.0.tgz'));
const expected = '51ed2a5df1290a50ac8ec21db454637ebdea8c2225cb90376d19431580431628';
if (createHash('sha256').update(archive).digest('hex') !== expected) throw new Error('CyDoc archive checksum mismatch');
const config = JSON.parse(await readFile(join(workspace, 'cydoc.config.json'), 'utf8'));
const application = await readFile(join(root, 'backend/pyproject.toml'), 'utf8');
if (application.match(/^version = "([^"]+)"/m)?.[1] !== config.version) throw new Error('Update the manual application version');
const cli = spawnSync(process.execPath, [join(workspace, 'node_modules/cydoc/tools/cli.mjs'), mode, join(workspace, 'cydoc.config.json')], { cwd: workspace, stdio: 'inherit' });
if (cli.error) throw cli.error;
if (cli.status !== 0) process.exit(cli.status || 1);

const output = join(root, 'Documentation');
// Adapt only the upstream entry shell during generation; keep its classic
// scripts and the stock reader intact.
const entryPath = join(output, 'Documentation.html');
const shell = await readFile(entryPath, 'utf8');
await writeFile(entryPath, shell
  .replace('<html lang="fr">', '<html lang="en">')
  .replace('DocData/assets/favicon.svg', 'DocData/assets/colabconnect.svg')
  .replace('<title>CyDoc — Documentation</title>', '<title>CyColabConnect — Documentation</title>')
  .replace('CyDoc — votre documentation, partout. Lecteur local et multilingue pour vos applications.', 'CyColabConnect user manual — notebooks, runtimes, transfers and integrations.')
  .replace('Activez JavaScript pour utiliser le lecteur de documentation CyDoc.', 'Enable JavaScript to read this manual. Activez JavaScript pour lire ce manuel.'));
const sidecarPath = join(output, 'DocAI.md');
const generated = await readFile(sidecarPath, 'utf8');
await writeFile(sidecarPath, `${generated}\n${await readFile(join(workspace, 'DocAI.md'), 'utf8')}`);
const notices = join(output, 'DocData/notices');
await mkdir(notices, { recursive: true });
for (const [source, target] of [
  ['LICENSE', 'CyColabConnect-GPL-3.0.txt'],
  ['NOTICE', 'CyColabConnect-NOTICE.txt'],
  ['.CyDocBuild/node_modules/cydoc/LICENSE', 'CyDoc-MIT.txt'],
  ['.CyDocBuild/node_modules/marked/LICENSE.md', 'marked-MIT.txt'],
  ['.CyDocBuild/node_modules/prismjs/LICENSE', 'PrismJS-MIT.txt'],
  ['.CyDocBuild/node_modules/esbuild/LICENSE.md', 'esbuild-MIT.txt'],
]) await copyFile(join(root, source), join(notices, target));
await writeFile(join(output, 'DocData/cydoc-version.json'), JSON.stringify({ version: '0.2.0', repository: 'https://github.com/MrMybal/CyDoc', commit: '9837f815cdaa67e3206f68e15d04f4700f040dbf', archiveSha256: expected }, null, 2) + '\n');

// Existing Markdown addresses remain usable. Their content comes from the same
// authored pages as the reader; render explicit anchors as GitHub-compatible HTML.
for (const locale of ['en', 'fr']) {
  for (const [id, filename] of [['cyeip', 'CYEIP'], ['cyinstaller', 'CYINSTALLER']]) {
    const { metadata, body } = readFrontmatter(await readFile(join(workspace, 'manual', locale, `${id}.md`), 'utf8'));
    const link = `../Documentation/Documentation.html#/${locale}/${id}`;
    const reader = locale === 'fr' ? `Lire dans le [manuel interactif](${link}).` : `Read in the [interactive manual](${link}).`;
    const markdown = body.trim().replace(/^(#{1,6} .+?) \{#([^}]+)\}$/gm, '<a id="$2"></a>\n\n$1');
    await writeFile(join(root, 'docs', `${filename}.${locale}.md`), `# ${metadata.title}\n\n${reader}\n\n${markdown}\n`);
  }
}
console.log('Sidecar, notices, pinned CyDoc provenance and legacy Markdown guides exported.');
