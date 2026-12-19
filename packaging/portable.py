"""Archive a clean Windows build and write checksums for both packages."""
import hashlib
import sys
import zipfile
from pathlib import Path

work = Path(sys.argv[1]).resolve()
source = work / 'payload'
portable = work / 'Mingle-Portable-x64.zip'
installer = work / 'Mingle-Setup-x64.exe'
if not installer.is_file() or not (source / 'Mingle.exe').is_file():
    raise SystemExit('Build the payload and installer first.')
files = [path for path in source.rglob('*') if path.is_file()]
for path in files:
    rel = path.relative_to(source)
    if (rel.parts[0] in {'logs', 'media', 'output'} or
            any(x in rel.parts for x in ('.local', '__pycache__', 'cookies.txt', '.git', '.env')) or
            rel.suffix in {'.dpapi', '.pyc', '.sqlite3', '.log'}):
        raise SystemExit('Unexpected file in the payload. Start from an empty directory.')
with zipfile.ZipFile(portable, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
    for path in files:
        method = zipfile.ZIP_STORED if path.name == 'model.bin' else zipfile.ZIP_DEFLATED
        archive.write(path, 'Mingle/' + path.relative_to(source).as_posix(), compress_type=method)
with zipfile.ZipFile(portable) as archive:
    if archive.testzip() is not None:
        raise SystemExit('Corrupt ZIP')
with (work / 'SHA256SUMS.txt').open('x', encoding='ascii', newline='\n') as checksums:
    for path in [installer, portable]:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        checksums.write(f'{digest}  {path.name}\n')
