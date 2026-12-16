"""Native per-user installer for Remote Command Manager, built with PyInstaller."""
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import requirements_gui as requirements
import updater

PUBLIC = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAID8Au1uXQE+SgXr3S22hAnhEQqJlPcQ97bK8XwAVIUuN"
WINDOWS = os.name == 'nt'
APP = 'RemoteCommandManager' + ('.exe' if WINDOWS else '')
TITLE = 'Remote Command Manager'
HOME = Path.home()
BASE = Path(os.environ['LOCALAPPDATA'])/'Programs' if WINDOWS else HOME/'.local/opt'
DEST = BASE/'RemoteCommandManager'
# A fresh install may download v1.2.10 or later.
updater.VERSION = '1.2.9'
updater.FROZEN = True

def clean_env():
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    if not WINDOWS:
        env.pop('LD_LIBRARY_PATH',None)
        if 'LD_LIBRARY_PATH_ORIG' in env:
            env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
    return env

def prerequisites(log):
    requirements.refresh_path()
    def ssh_ok():
        return all(shutil.which(x) for x in ('ssh','ssh-keygen'))
    if WINDOWS:
        if not ssh_ok():
            log('Approve Windows installation of OpenSSH Client.')
            if requirements.elevated_ssh() or not ssh_ok():
                raise RuntimeError('OpenSSH Client installation failed. Restart Windows if requested and try again.')
        return
    missing = []
    if not ssh_ok(): missing.append('openssh-client')
    if not Path('/usr/bin/python3').exists(): missing.append('python3')
    if not shutil.which('xdg-open'): missing.append('xdg-utils')
    if not missing: return
    if not shutil.which('pkexec'):
        raise RuntimeError('Install the following packages using your system software manager, then retry: '+', '.join(missing))
    if Path('/usr/bin/apt-get').exists():
        cmd = ['/usr/bin/apt-get','install','-y']
    elif Path('/usr/bin/dnf').exists():
        cmd = ['/usr/bin/dnf','install','-y']
        missing = ['openssh-clients' if x=='openssh-client' else x for x in missing]
    else:
        raise RuntimeError('Missing system packages: '+', '.join(missing))
    log('Approve installation of '+', '.join(missing))
    subprocess.run(['/usr/bin/pkexec',*cmd,*missing],env=clean_env(),check=True)
    if not ssh_ok() or not Path('/usr/bin/python3').exists() or not shutil.which('xdg-open'):
        raise RuntimeError('Required packages are still unavailable.')

def shortcut(exe, folder):
    folder.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        ps = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        script = """$ErrorActionPreference='Stop'
        $shell=New-Object -ComObject WScript.Shell
        $link=$shell.CreateShortcut($env:RCM_LINK)
        $link.TargetPath=$env:RCM_APP
        $link.WorkingDirectory=Split-Path -LiteralPath $env:RCM_APP
        $link.Save()"""
        link = folder/(TITLE+'.lnk')
        subprocess.run([str(ps),'-NoProfile','-NonInteractive','-Command',script],
                       env=dict(clean_env(),RCM_APP=str(exe),RCM_LINK=str(link)),
                       creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    else:
        link = folder/'RemoteCommandManager.desktop'
        escaped = str(exe).replace('%','%%')
        for char in ('\\','"','$','\x60'):
            escaped = escaped.replace(char,'\\'+char)
        escaped = escaped.replace('\\','\\\\')
        link.write_text('[Desktop Entry]\nType=Application\nName='+TITLE+
                        '\nExec="'+escaped+'"\nTerminal=false\nCategories=Network;Utility;\n',encoding='utf8')
    if not link.is_file():raise RuntimeError('Could not create application shortcut.')

def install(dest, links, log, testing=False):
    if platform.machine().lower() not in ('x86_64','amd64'):
        raise RuntimeError('This build requires an x64 desktop.')
    exe = dest/APP
    trust = dest/updater.TRUST_FILE
    if dest.is_symlink() or exe.is_symlink() or trust.is_symlink():
        raise RuntimeError('Choose an installation without symbolic links.')
    if trust.exists() and updater.public_key(trust)[0]!=PUBLIC:
        raise RuntimeError('A different publisher is enrolled. Existing trust has been preserved.')
    if exe.exists():
        raise RuntimeError('Already installed. Open Remote Command Manager and choose Tools > Check for Updates.')
    log('Looking up the latest signed release...')
    release = updater.latest(updater.REPOSITORY)
    if not release:raise RuntimeError('No compatible release available.')
    tag,asset,sig = release
    log('Downloading '+tag+' and verifying the publisher...')
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        (stage/updater.TRUST_FILE).write_text(PUBLIC+'\n',encoding='ascii')
        package = stage/asset['name']
        updater.download(asset,package)
        signature = stage/sig['name']
        updater.download(sig,signature)
        updater.verify_bundle(stage,package,tag,package.name,signature.read_bytes())
        if not testing:prerequisites(log)
        dest.mkdir(mode=0o700,parents=True,exist_ok=True)
        log('Checking the application and creating your shortcut...')
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            candidate = Path(tmp)/APP
            shutil.copyfile(package,candidate)
            candidate.chmod(0o755)
            subprocess.run([str(candidate),'--verify-crypto'],cwd=tmp,env=clean_env(),check=True,timeout=90)
            if not trust.exists():
                with trust.open('x',encoding='ascii') as out:out.write(PUBLIC+'\n')
            if updater.public_key(trust)[0]!=PUBLIC:raise RuntimeError('Publisher changed during installation.')
            if exe.exists():raise RuntimeError('Installation already exists.')
            os.replace(candidate,exe)
        shortcut(exe,links)
    return exe

def test():
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)/'Test App'
        dest.mkdir()
        links = Path(tmp)/'Test links'
        config = dest/'devices.json'
        config.write_text('{}')
        exe = main((dest,links))
        assert exe.exists() and config.read_text()=='{}'
        assert updater.public_key(dest/updater.TRUST_FILE)[0]==PUBLIC
        assert any(links.iterdir())
        try:install(dest,links,lambda s:None,True)
        except RuntimeError as e:assert 'Already installed' in str(e)
        else:raise AssertionError('Reinstall must not overwrite the existing app')

def main(test_paths=None):
    outcome = []
    root = tk.Tk()
    root.title(TITLE+' Setup')
    root.resizable(False,False)
    panel = ttk.Frame(root,padding=24)
    panel.pack()
    ttk.Label(panel,text=TITLE,font=('TkDefaultFont',16,'bold')).pack(anchor='w')
    ttk.Label(panel,text='Installing the latest signed release for your account.\n'+str(DEST),
              wraplength=470,justify='left').pack(anchor='w',pady=12)
    status = tk.StringVar(value='Requires internet. You may be asked to approve missing system packages such as OpenSSH. A fresh installation trusts the w5psx release publisher.')
    ttk.Label(panel,textvariable=status,wraplength=460,justify='left').pack(anchor='w')
    bar = ttk.Progressbar(panel,mode='indeterminate',length=460)
    bar.pack(pady=16)
    events = queue.Queue()
    def work():
        try:
            if test_paths:
                events.put(install(*test_paths,events.put,testing=True))
                return
            if not WINDOWS and os.geteuid()==0:raise RuntimeError('Run setup as your normal desktop user.')
            links = Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs' if WINDOWS else HOME/'.local/share/applications'
            events.put(install(DEST,links,events.put))
        except Exception as exc:events.put(exc)
    def poll():
        while not events.empty():
            value = events.get()
            if isinstance(value,str):
                status.set(value)
                continue
            bar.stop()
            if test_paths:
                outcome.append(value)
                root.destroy()
                return
            root.protocol('WM_DELETE_WINDOW',root.destroy)
            if isinstance(value,Exception):
                status.set('Setup stopped. '+str(value))
                button.configure(text='Close',command=root.destroy,state='normal')
            else:
                status.set('Installed. You can also open it from your applications menu.')
                def launch():
                    subprocess.Popen([str(value)],cwd=DEST,env=clean_env())
                    root.destroy()
                button.configure(text='Open application',command=launch,state='normal')
            return
        root.after(100,poll)
    def start():
        root.protocol('WM_DELETE_WINDOW',lambda:None)
        button.configure(state='disabled')
        bar.start()
        threading.Thread(target=work,daemon=True).start()
        poll()
    button=ttk.Button(panel,text='Installing...',state='disabled')
    button.pack(anchor='e')
    root.after_idle(start)
    root.mainloop()
    if test_paths:
        if not outcome:raise RuntimeError('Setup did not start')
        if isinstance(outcome[0],Exception):raise outcome[0]
        return outcome[0]

if __name__=='__main__':
    requirements.load_runtime()
    if sys.argv[1:]==['--test-install']: test()
    else:main()
