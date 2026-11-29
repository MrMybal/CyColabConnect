"""Verify portable update/rollback isolation using two real GitHub-mode releases."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
import uuid
import zipfile

from verify_standalone import close_process

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--old-release', type=Path, required=True)
parser.add_argument('--new-release', type=Path, required=True)
args = parser.parse_args()
default_root = Path(tempfile.gettempdir()) / 'CyColabConnect-release-checks' if os.name == 'nt' else Path(__file__).resolve().parents[1] / 'build'
root = Path(os.environ.get('COLABCONNECT_TEST_ROOT', default_root)) / ('portable-update-' + uuid.uuid4().hex[:8])
root.mkdir(parents=True)
platform = 'win-x64' if os.name == 'nt' else 'linux-x64'
suffix = '.exe' if os.name == 'nt' else ''
old = json.loads((args.old_release/'update.json').read_text(encoding='utf-8'))
new = json.loads((args.new_release/'update.json').read_text(encoding='utf-8'))
assert old['signing'] == new['signing'] == {'mode': 'github'}
env = {**os.environ, 'CYI_SANDBOX': str(root/'sandbox'), 'CYI_RELEASES_DIR': str(root/'releases')}
env.pop('COLABCONNECT_HOME', None)
env.pop('COLABCONNECT_NOTEBOOKS', None)
repository = root/'releases/MrMybal/CyColabConnect'
for source, catalog in [(args.old_release, old), (args.new_release, new)]:
    shutil.copytree(source, repository/('v'+catalog['version']))

def run(executable, *parts, allowed=(0,)):
    result = subprocess.run([str(executable), *map(str,parts)], env=env, capture_output=True, timeout=600)
    if result.returncode not in allowed:
        raise AssertionError((result.returncode, result.stdout.decode(errors='replace'), result.stderr.decode(errors='replace')))
    return result.returncode

def extract(archive, target):
    with zipfile.ZipFile(archive) as content:
        for item in content.infolist():
            destination=(target/item.filename).resolve()
            assert destination.is_relative_to(target.resolve())
            content.extract(item,target)
            if os.name!='nt' and not item.is_dir():destination.chmod((item.external_attr>>16)&0o777 or 0o644)

def receipt(folder):
    return json.loads((folder/'_cyinstall/app-install.json').read_text(encoding='utf-8'))

def check_app(folder, version, marker):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    with (root/'launch.log').open('ab') as log:
        process=subprocess.Popen([str(folder/('CyColabConnect'+suffix)),'--no-browser','--port',str(port)],env=env,stdout=log,stderr=log)
        try:
            for _ in range(200):
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/info',timeout=1) as response:info=json.load(response)
                    break
                except OSError:
                    assert process.poll() is None
                    time.sleep(.2)
            else:raise TimeoutError('Portable did not start')
            assert info['version']==version and info['install_mode']=='managed'
            assert Path(info['notebooks_dir']).resolve()==(folder/'UserData/config/notebooks').resolve(),info
            assert (folder/'UserData/projects/keep.txt').read_bytes()==marker
            close_process(process.pid, tray_menu=os.name=='nt')
            assert process.wait(20)==0
        finally:
            if process.poll() is None:process.terminate();process.wait(10)

first,second=root/'first',root/'second'
archive=args.old_release/old['assets'][platform]['portable']['file']
assert hashlib.sha256(archive.read_bytes()).hexdigest()==old['assets'][platform]['portable']['sha256']
for folder,marker in [(first,b'first-copy'),(second,b'second-copy')]:
    extract(archive,folder)
    (folder/'UserData/config/notebooks').mkdir(parents=True,exist_ok=True)
    (folder/'UserData/config/settings.json').write_text('{"auto_stop_minutes":30}',encoding='utf-8')
    (folder/'UserData/config/notebooks/kept.ipynb').write_text('{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}',encoding='utf-8')
    (folder/'UserData/projects').mkdir(parents=True)
    (folder/'UserData/projects/keep.txt').write_bytes(marker)

installed=root/'installed'
setup=args.new_release/new['assets'][platform]['setup']['file']
if os.name!='nt':setup.chmod(0o755)
run(setup,'--silent','--dir',installed)
installed_before=(installed/'_cyinstall/app-install.json').read_bytes()
second_before=(second/'_cyinstall/app-install.json').read_bytes()
moved=root/'Portable déplacé épreuve'
first.rename(moved)
engine=moved/'_cyinstall'/('cyinstall'+suffix)
altered=repository/('v'+new['version'])/new['assets'][platform]['portable_payload']['file']
original=altered.read_bytes()
altered.write_bytes(original+b'tampered-portable')
run(engine,'--json','update','--download-only',allowed=tuple(code for code in range(1,128) if code not in (100,102)))
assert receipt(moved)['version']==old['version']
altered.write_bytes(original)
run(engine,'--json','check',allowed=(100,102))
run(engine,'--json','update','--download-only',allowed=(102,))
run(engine,'--json','--yes','update','--apply')
assert receipt(moved)['version']==new['version']
check_app(moved,new['version'],b'first-copy')
assert (moved/'UserData/config/settings.json').read_text(encoding='utf-8')=='{"auto_stop_minutes":30}'
assert (moved/'UserData/config/notebooks/kept.ipynb').exists()
moved_again=root/'Portable après second déplacement'
moved.rename(moved_again)
run(moved_again/'_cyinstall'/('cyinstall'+suffix),'--json','--yes','rollback')
assert receipt(moved_again)['version']==old['version']
check_app(moved_again,old['version'],b'first-copy')
assert (second/'_cyinstall/app-install.json').read_bytes()==second_before
check_app(second,old['version'],b'second-copy')
assert (installed/'_cyinstall/app-install.json').read_bytes()==installed_before
run(installed/'_cyinstall'/('cyinstall'+suffix),'--yes','uninstall','--clean','--keep','config,data')
report={'platform':platform,'versions':[old['version'],new['version']], 'altered_portable_payload_rejected':True,
        'moved_portable_updated':True,'userdata_and_notebooks_preserved':True,'rollback_after_second_move':True,
        'independent_second_copy':True,'installed_copy_unchanged':True}
(root/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({**report,'evidence':str(root/'result.json')},indent=2))
