"""Check signed-preview refusal and explicit reinstall without changing user data."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid
import zipfile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--legacy-release',type=Path,required=True)
parser.add_argument('--new-release',type=Path,required=True)
args=parser.parse_args()
default_root = Path(tempfile.gettempdir()) / 'CyColabConnect-release-checks' if os.name == 'nt' else Path(__file__).resolve().parents[1] / 'build'
root=Path(os.environ.get('COLABCONNECT_TEST_ROOT', default_root))/('trust-migration-'+uuid.uuid4().hex[:8])
root.mkdir(parents=True)
platform='win-x64' if os.name=='nt' else 'linux-x64'
suffix='.exe' if os.name=='nt' else ''
old=json.loads((args.legacy_release/'update.json').read_text(encoding='utf-8'))
new=json.loads((args.new_release/'update.json').read_text(encoding='utf-8'))
assert new['signing']=={'mode':'github'}
assert old.get('signing',{}).get('mode','ed25519') in ('ed25519','root')
env={**os.environ,'CYI_SANDBOX':str(root/'sandbox'),'CYI_RELEASES_DIR':str(root/'releases')}
shutil.copytree(args.new_release,root/'releases/MrMybal/CyColabConnect'/('v'+new['version']))
data=root/'sandbox/home/.colabconnect'
data.mkdir(parents=True)
(data/'notebooks').mkdir()
markers={data/'settings.json':b'{"auto_stop_minutes":30}',data/'notebooks/preserved.ipynb':b'{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}'}
for path,contents in markers.items():path.write_bytes(contents)

def run(executable,*parts,accepted=True,require_diagnostic=True):
    result=subprocess.run([str(executable),*map(str,parts)],env=env,capture_output=True,timeout=600)
    output=result.stdout.decode('utf-8',errors='replace')+result.stderr.decode('utf-8',errors='replace')
    if accepted:
        assert result.returncode==0,(result.returncode,output)
    else:
        assert result.returncode not in (0,100,102),(result.returncode,output)
        if require_diagnostic:
            assert any(word in output.lower() for word in ['sig','trust','mode','vérification','verification','key','clé']),output
    return output

def receipt(folder):return json.loads((folder/'_cyinstall/app-install.json').read_text(encoding='utf-8'))
def policy(folder):return json.loads((folder/'_cyinstall/cyinstaller.json').read_text(encoding='utf-8')).get('signing',{})
def check_data():
    for path,contents in markers.items():assert path.read_bytes()==contents
def setup_path(folder,catalog):
    path=folder/catalog['assets'][platform]['setup']['file']
    if os.name!='nt':path.chmod(0o755)
    return path
def extract(archive,target):
    with zipfile.ZipFile(archive) as content:
        for item in content.infolist():
            destination=(target/item.filename).resolve();assert destination.is_relative_to(target.resolve())
            content.extract(item,target)
            if os.name!='nt' and not item.is_dir():destination.chmod((item.external_attr>>16)&0o777 or 0o644)

installed=root/'installed'
run(setup_path(args.legacy_release,old),'--silent','--dir',installed)
legacy_engine=installed/'_cyinstall'/('cyinstall'+suffix)
run(legacy_engine,'--json','check',accepted=False)
assert receipt(installed)['version']==old['version']
check_data()
trusted_manifest=(installed/'_cyinstall/cyinstaller.json').read_bytes()
# A silent Windows GUI setup has no console stream; verify its refusal and
# unchanged trusted manifest instead of requiring text that it cannot emit.
run(setup_path(args.new_release,new),'--silent','--dir',installed,accepted=False,require_diagnostic=os.name!='nt')
assert receipt(installed)['version']==old['version']
assert (installed/'_cyinstall/cyinstaller.json').read_bytes()==trusted_manifest
check_data()
run(legacy_engine,'--yes','uninstall','--clean','--keep','config,data')
check_data()
# Windows removes its running uninstaller asynchronously. A distinct empty
# program folder avoids racing that cleanup; application data keeps its path.
installed=root/'fresh-installed'
run(setup_path(args.new_release,new),'--silent','--dir',installed)
assert receipt(installed)['version']==new['version']
assert policy(installed)=={'mode':'github'}
check_data()

old_copy,new_copy=root/'old-portable',root/'new-portable'
extract(args.legacy_release/old['assets'][platform]['portable']['file'],old_copy)
(old_copy/'UserData/config').mkdir(parents=True,exist_ok=True)
(old_copy/'UserData/config/keep.txt').write_bytes(b'portable-user-data')
run(old_copy/'_cyinstall'/('cyinstall'+suffix),'--json','check',accepted=False)
extract(args.new_release/new['assets'][platform]['portable']['file'],new_copy)
shutil.copytree(old_copy/'UserData',new_copy/'UserData',dirs_exist_ok=True)
assert (new_copy/'UserData/config/keep.txt').read_bytes()==b'portable-user-data'
assert policy(new_copy)=={'mode':'github'}
assert policy(old_copy).get('mode','ed25519') in ('ed25519','root')
run(new_copy/'_cyinstall'/('cyinstall'+suffix),'--json','startup')
run(new_copy/'_cyinstall'/('cyinstall'+suffix),'--json','confirm')
run(installed/'_cyinstall'/('cyinstall'+suffix),'--yes','uninstall','--clean','--keep','config,data')
check_data()
report={'platform':platform,'legacy_version':old['version'],'new_version':new['version'],
        'signed_update_downgrade_refused':True,'setup_did_not_overwrite_signed_policy':True,
        'explicit_reinstall_preserved_data':True,'fresh_portable_migration_preserved_userdata':True,
        'old_portable_policy_unchanged':True}
(root/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({**report,'evidence':str(root/'result.json')},indent=2))
