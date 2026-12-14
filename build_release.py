"""Build only explicitly listed application files in an isolated directory."""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
import updater

def build():
    out = Path('output').resolve()
    out.mkdir(exist_ok=True)
    stem = 'RemoteCommandManager-v' + updater.VERSION
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name in sorted(updater.FILES):
            source = Path(name)
            if source.resolve() != Path.cwd()/name:
                raise ValueError(name)
            (work/name).parent.mkdir(exist_ok=True)
            shutil.copy2(source, work/name)
        if os.name != 'nt':
            with zipfile.ZipFile(out/(stem+'.zip'), 'w', zipfile.ZIP_DEFLATED) as archive:
                for name in sorted(updater.FILES):
                    archive.write(work/name, 'RemoteCommandManager/'+name)
        args = [sys.executable, '-m', 'PyInstaller', '--onefile', '--windowed',
                '--add-data', 'terminal_assets:terminal_assets']
        if os.name == 'nt':
            args.extend(['--collect-all', 'winpty', '--collect-all', 'cryptography',
                         '--hidden-import', 'cryptography.hazmat.bindings._rust', '--noupx'])
            for dll in ('python3.dll','vcruntime140.dll','vcruntime140_1.dll'):
                path = Path(sys.base_prefix)/dll
                if not path.is_file():
                    raise FileNotFoundError(path)
                args.extend(['--add-binary', str(path)+':.'])
        for previous in (False, True):
            if previous:
                src = work/'updater.py'
                src.write_text(src.read_text(encoding='utf8').replace(
                    "VERSION = '"+updater.VERSION+"'", "VERSION = '0.0.1'"), encoding='utf8')
            name = 'test-client' if previous else stem+('-windows-x64' if os.name=='nt' else '-linux-x64')
            subprocess.run(args+['--name',name,'--distpath',str(out),'remote_manager.py'],cwd=work,check=True)

            if os.name == 'nt':
                exe = out/(name+'.exe')
                from PyInstaller.archive.readers import CArchiveReader
                entries = {Path(n).name.lower() for n in CArchiveReader(str(exe)).toc}
                missing = {'python3.dll','vcruntime140.dll','vcruntime140_1.dll','_rust.pyd'} - entries
                if missing:
                    raise RuntimeError(f'Incomplete executable: {missing}')
                subprocess.run([exe,'--verify-crypto'], check=True, timeout=90)

if __name__ == '__main__':
    build()
