"""Build from a fresh directory containing pinned SDK archives and wheel installs.
See packaging/README.md. No data from the developer's application is copied.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[1]).resolve()
OUT = WORK / 'payload'
CSC = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
MODEL = Path(sys.argv[2]).resolve()


def verify(path, expected):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise ValueError(f'Unexpected SHA-256: {path.name}')


def extract(z, source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with z.open(source) as src, dest.open('xb') as target:
        shutil.copyfileobj(src, target)


verify(WORK/'cpy.zip', '9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67')
verify(WORK/'wv.zip', '1b0146d842344b8462520fb38ad8eff46e52031c19b955376c227bec619faefd')
verify(WORK/'whisper.LICENSE', 'b5d65a59060e68c4ff940e1eddFA6F94b2d68fdf58ed7f4dd57721c997e35e9d'.lower())
OUT.mkdir(exist_ok=False)
for name in ['api.py','config.py','desktop.py','LICENSE','SECURITY.md','packaging/Start.txt']:
    shutil.copyfile(REPO/name, OUT/Path(name).name)
for directory in ['core', 'rebuild']:
    (OUT/directory).mkdir()
    files = subprocess.check_output(['git','ls-files',directory],cwd=REPO,text=True).splitlines()
    for name in files:
        if Path(name).suffix not in {'.py','.css','.js','.html'}:
            raise ValueError(name)
        shutil.copyfile(REPO/name, OUT/name)

runtime = OUT/'runtime'
with zipfile.ZipFile(WORK/'cpy.zip') as z:
    for item in z.namelist():
        if not item.startswith('tools/') or item.endswith('/'):
            continue
        relative = item[6:]
        if relative.startswith(('Lib/site-packages/', 'Scripts/', 'Lib/ensurepip/', 'include/', 'libs/')):
            continue
        if relative.startswith(('Lib/', 'DLLs/')) or '/' not in relative:
            extract(z,item,runtime/relative)
(runtime/'python311._pth').write_text('.\nDLLs\nLib\nLib/site-packages\n..\n',encoding='ascii')
shutil.copytree(WORK/'packages',runtime/'Lib/site-packages',ignore=shutil.ignore_patterns(
    '__pycache__','*.pyc','direct_url.json','*.pth','bin','Scripts','share'))
with zipfile.ZipFile(WORK/'wv.zip') as z:
    for dll in ['Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll']:
        extract(z,'lib/net45/'+dll,OUT/dll)
    extract(z,'runtimes/win-x64/native/WebView2Loader.dll',OUT/'WebView2Loader.dll')
    extract(z,'LICENSE.txt',OUT/'WebView2-LICENSE.txt')
weights = OUT/'models/small'
weights.mkdir(parents=True)
for name,digest in {
    'model.bin':'3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671',
    'config.json':'b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828',
    'tokenizer.json':'fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab',
    'vocabulary.txt':'34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913',
}.items():
    verify(MODEL/name,digest)
    shutil.copyfile(MODEL/name,weights/name)
shutil.copyfile(WORK/'whisper.LICENSE',weights/'LICENSE')
shutil.copyfile(REPO/'packaging/windows.txt',OUT/'dependencies.txt')
subprocess.run([CSC,'/nologo','/out:'+str(WORK/'WaveIcon.exe'),REPO/'packaging/WaveIcon.cs'],check=True)
subprocess.run([WORK/'WaveIcon.exe',WORK/'wave.ico'],check=True)
subprocess.run([CSC,'/nologo','/platform:x64','/target:winexe','/codepage:65001','/win32manifest:'+str(REPO/'Mingle.manifest'),
    '/out:Mingle.exe','/win32icon:'+str(WORK/'wave.ico'),'/reference:Microsoft.Web.WebView2.Core.dll',
    '/reference:Microsoft.Web.WebView2.WinForms.dll',REPO/'MingleWindow.cs'],cwd=OUT,check=True)
for path in OUT.rglob('*'):
    if path.name.lower() in {'.local','.env','cookies.txt','.git','__pycache__','app.log'} or path.suffix in {'.dpapi','.sqlite3','.pyc'}:
        raise ValueError(path.name)
print('Payload ready. Run smoke tests on an independent copy.')
