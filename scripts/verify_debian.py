"""Exercise native Debian install/update/rollback in a disposable WSL test area.

Requires root and refuses to touch an existing application package. The desktop
application and update checks run as the selected unprivileged user. APT only
installs local files; no publisher repository is configured.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--old-release', type=Path, required=True)
parser.add_argument('--new-release', type=Path, required=True)
parser.add_argument('--user', required=True)
parser.add_argument('--https-fixture', type=Path, required=True,
                    help="Official CyInstaller tests/e2e_linux/github_fixture.py (isolated HTTPS transport)")
parser.add_argument('--evidence', type=Path, help="Optional persistent result JSON outside the private filesystem")
args = parser.parse_args()
assert os.geteuid() == 0, 'Run the Debian package fixture as root'
if args.https_fixture:
    parent = os.environ.get('COLABCONNECT_DEB_PARENT_MOUNT_NS')
    if not parent:
        environment = {**os.environ, 'COLABCONNECT_DEB_PARENT_MOUNT_NS': os.readlink('/proc/self/ns/mnt'),
                       'COLABCONNECT_DEB_PARENT_NET_NS': os.readlink('/proc/self/ns/net')}
        os.execvpe('/usr/bin/unshare', ['unshare', '--mount', '--net', '--pid', '--fork', '--mount-proc',
            '--propagation', 'private', sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], environment)
    assert parent != os.readlink('/proc/self/ns/mnt'), 'HTTPS fixtures require a private mount namespace'
    assert os.environ['COLABCONNECT_DEB_PARENT_NET_NS'] != os.readlink('/proc/self/ns/net')
    # APT and dpkg are real, but their database and package files use private
    # copy-on-write mounts. Concurrent host package operations remain untouched.
    cow = Path(tempfile.mkdtemp(prefix='cycolabconnect-deb-', dir='/dev/shm'))
    subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=6G,mode=0755,nosuid,nodev', 'tmpfs', str(cow)], check=True)
    for directory in ('/etc', '/opt', '/usr', '/var', '/home', '/root'):
        group = cow/directory.lstrip('/')
        for name in ('upper', 'work', 'merged'): (group/name).mkdir(parents=True)
        options = f'lowerdir={directory},upperdir={group}/upper,workdir={group}/work'
        subprocess.run(['mount', '-t', 'overlay', '-o', options, 'overlay', str(group/'merged')], check=True)
        subprocess.run(['mount', '--bind', str(group/'merged'), directory], check=True)
    subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=2G,mode=1777,nosuid,nodev', 'tmpfs', '/tmp'], check=True)
    assert subprocess.check_output(['findmnt', '-n', '-o', 'FSTYPE', '-T', '/var/lib/dpkg']).strip() == b'overlay'
    # Seed the private database with the host's fully installed dependencies.
    # Unfinished, unrelated host package transactions are outside this fixture.
    database = Path('/var/lib/dpkg')
    entries = (database/'status').read_text().split('\n\n')
    installed_entries = [entry for entry in entries if 'Status: install ok installed' in entry.splitlines()]
    (database/'status').write_text('\n\n'.join(installed_entries)+'\n\n')
    for journal in (database/'updates').iterdir():
        if journal.is_file(): journal.unlink()
    (database/'triggers/Unincorp').write_text('')
account = pwd.getpwnam(args.user)
assert account.pw_uid != 0
package = 'cycolabconnect'
installed = Path('/opt/mrmybal.cycolabconnect')
query = subprocess.run(['dpkg-query', '-W', '-f=${Status}', package], capture_output=True, text=True)
assert ' installed' not in query.stdout and not installed.exists(), 'An existing installation must be preserved'
root = Path(__file__).resolve().parents[1]/'build'/('debian-check-'+uuid.uuid4().hex[:8])
root.mkdir(parents=True)
os.chmod(root, 0o755)
old = json.loads((args.old_release/'update.json').read_text())
new = json.loads((args.new_release/'update.json').read_text())
repository = root/'releases/MrMybal/CyColabConnect'
for source, catalog in [(args.old_release, old), (args.new_release, new)]:
    shutil.copytree(source, repository/('v'+catalog['version']))
data = root/'home'
(data/'notebooks').mkdir(parents=True)
markers = {data/'settings.json': b'{"auto_stop_minutes":30}',
           data/'notebooks/kept.ipynb': b'{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}'}
for path, content in markers.items(): path.write_bytes(content)
for path in [data, *data.rglob('*')]: os.chown(path, account.pw_uid, account.pw_gid)
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
base_env = {**os.environ, 'DEBIAN_FRONTEND': 'noninteractive', 'CYI_RELEASES_DIR': str(root/'releases'),
            'COLABCONNECT_HOME': str(data), 'COLABCONNECT_PORT': str(port)}
base_env.pop('CYI_SANDBOX', None)
engine = installed/'_cyinstall/cyinstall'
report = {}
owned = False
fixture = None
if args.https_fixture:
    fixture_class = runpy.run_path(str(args.https_fixture.resolve()))['GitHubFixture']
    fixture = fixture_class(root, root/'releases', 'MrMybal/CyColabConnect')

def sources():
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in Path('/etc/apt').rglob('*') if path.is_file() and
            (path.suffix in ('.list', '.sources') or path.name == 'sources.list')}

before = sources()

def run(parts, *, user=False, allowed=(0,)):
    command = list(map(str, parts))
    if user:
        command = ['runuser', '-u', args.user, '--', 'env',
                   'HOME='+account.pw_dir, *[key+'='+base_env[key] for key in
                   ('CYI_RELEASES_DIR', 'COLABCONNECT_HOME', 'COLABCONNECT_PORT')], *command]
    # Never time out a normal APT transaction just because another local build
    # is saturating storage. Application exit has its separate short deadline.
    result = subprocess.run(command, env=base_env, capture_output=True, timeout=1800)
    if result.returncode not in allowed:
        raise AssertionError((command[:6], result.returncode, result.stdout.decode(errors='replace'), result.stderr.decode(errors='replace')))
    return result

def cli(*parts, user=False, allowed=(0,)):
    return run([engine, '--json', '--yes', *parts], user=user, allowed=allowed)

def version(expected):
    assert run(['dpkg-query', '-W', '-f=${Version}', package]).stdout.decode() == expected

def data_kept():
    for path, content in markers.items(): assert path.read_bytes() == content

def launch(expected):
    log = root/('launch-'+expected+'.log')
    with log.open('wb') as output:
        process = subprocess.Popen(['runuser', '-u', args.user, '--', 'env', 'HOME='+account.pw_dir,
            'COLABCONNECT_HOME='+str(data), 'COLABCONNECT_PORT='+str(port), str(installed/'CyColabConnect'), '--no-browser'],
            env=base_env, stdout=output, stderr=output)
        pid = None
        try:
            for _ in range(240):
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/info', timeout=1) as response: info=json.load(response)
                    break
                except OSError:
                    assert process.poll() is None, log.read_text(errors='replace')
                    time.sleep(.25)
            else: raise TimeoutError(log.read_text(errors='replace'))
            assert info['version'] == expected and info['install_mode'] == 'managed', info
            assert Path(info['notebooks_dir']) == data/'notebooks'
            pid = int(re.findall(r'Started server process \[(\d+)\]', log.read_text())[-1])
            assert Path('/proc/'+str(pid)).stat().st_uid == account.pw_uid
            cli('startup', user=True)
            cli('confirm', user=True)
            os.kill(pid, signal.SIGTERM)
            assert process.wait(25) == 0
        finally:
            if process.poll() is None:
                if pid:
                    try: os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError: pass
                process.terminate()
                process.wait(15)

try:
    asset = old['assets']['linux-x64']['deb']
    archive = (args.old_release/asset['file']).resolve()
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == asset['sha256']
    run(['apt-get', '-y', '-o', 'DPkg::Lock::Timeout=300', '--no-remove', 'install', archive])
    owned = True
    version(old['version'])
    launch(old['version'])
    report['native_apt_install_and_unprivileged_launch'] = True
    asset = new['assets']['linux-x64']['deb']
    altered = repository/('v'+new['version'])/asset['file']
    original = altered.read_bytes()
    altered.write_bytes(original+b'altered-debian-package')
    cli('update', '--download-only', user=True, allowed=tuple(i for i in range(1,128) if i not in (100,102)))
    altered.write_bytes(original)
    version(old['version'])
    report['altered_deb_refused'] = True
    cli('check', user=True, allowed=(100,102))
    cli('update', '--download-only', user=True, allowed=(102,))
    cli('update', '--apply')
    version(new['version'])
    launch(new['version'])
    data_kept()
    report['github_deb_update_via_apt'] = True
    cli('rollback')
    version(old['version'])
    launch(old['version'])
    data_kept()
    report['deb_rollback'] = True
    assert sources() == before
    report['no_publisher_apt_source_added'] = True
finally:
    try:
        if owned:
            run(['apt-get', '-y', '-o', 'DPkg::Lock::Timeout=300', 'remove', package])
            data_kept()
            assert not installed.exists()
            assert sources() == before
    finally:
        if fixture: fixture.close()
report['uninstall_preserved_user_data'] = True
(root/'result.json').write_text(json.dumps(report, indent=2))
if args.evidence:
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(report, indent=2))
print(json.dumps({**report, 'evidence': str(root/'result.json')}, indent=2))
