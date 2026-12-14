"""Windows dependency installation with GUI progress and scoped UAC elevation."""
import os, sys, shutil, subprocess, threading, queue, pathlib, importlib
import tkinter as tk
from tkinter import ttk, messagebox

def refresh_path():
    if os.name != 'nt': return
    path = str(pathlib.Path(os.environ.get('SystemRoot', r'C:\Windows')) / ('Sysnative' if pathlib.Path(os.environ.get('SystemRoot', r'C:\Windows'), 'Sysnative').exists() else 'System32') / 'OpenSSH')
    if path not in os.environ.get('PATH','').split(os.pathsep): os.environ['PATH'] = path + os.pathsep + os.environ.get('PATH','')

crypto_error = ''
_loaded = []

def load_runtime():
    """Resolve the stable ABI forwarder from the one-file extraction directory."""
    if os.name != 'nt' or not getattr(sys,'frozen',False):
        return
    import ctypes
    root = pathlib.Path(sys._MEIPASS)
    _loaded.append(os.add_dll_directory(str(root)))
    for name in ('vcruntime140.dll','vcruntime140_1.dll','python3.dll'):
        try:
            _loaded.append(ctypes.WinDLL(str(root/name)))
        except OSError:
            # Keep Tools available if a dependency cannot load.
            pass

def test_crypto():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    import updater
    private = Ed25519PrivateKey.generate()
    key = private.public_key().public_bytes(Encoding.OpenSSH,PublicFormat.OpenSSH).decode('ascii')
    message = b'RCM signature self-test'
    signature = private.sign(message)
    updater.verify_ed25519(key,message,signature)
    try:
        updater.verify_ed25519(key,message+b'!',signature)
    except ValueError:
        return
    raise RuntimeError('Modified message accepted')

def crypto_ready():
    global crypto_error
    try:
        test_crypto()
        crypto_error = ''
        return True
    except Exception as e:
        crypto_error = str(e)
        return False

def install_runtime(log):
    import tempfile
    import urllib.request
    ps = pathlib.Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    with tempfile.TemporaryDirectory() as tmp:
        installer = pathlib.Path(tmp)/'vc_redist.x64.exe'
        log('Downloading Microsoft Visual C++ x64 runtime...')
        with urllib.request.urlopen('https://aka.ms/vs/17/release/vc_redist.x64.exe',timeout=60) as response:
            with installer.open('xb') as out:
                shutil.copyfileobj(response,out)
        script = """
        $ErrorActionPreference='Stop'
        $sig=Get-AuthenticodeSignature -LiteralPath $env:RCM_INSTALLER
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'Microsoft Corporation') { exit 1 }
        exit 0
        """
        subprocess.run([str(ps),'-NoProfile','-NonInteractive','-Command',script],
                       env=dict(os.environ,RCM_INSTALLER=str(installer)),
                       creationflags=subprocess.CREATE_NO_WINDOW,check=True,timeout=90)
        log('Verified Microsoft signature. Approve Windows installation if prompted.')
        result = subprocess.run([str(installer),'/install','/passive','/norestart'])
        if result.returncode not in (0,1638,3010):
            raise RuntimeError(f'Runtime installer returned {result.returncode}')
        if result.returncode == 3010:
            log('Windows requires a restart.')
        env = dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1')
        if subprocess.run([sys.executable,'--verify-crypto'],env=env,timeout=90).returncode:
            log('Verification still fails. Replace the EXE with a verified build. Keep publisher.pub and devices.json.')
        else:
            log('Fresh EXE signature test passed. Reopen the application.')

def checks():
    refresh_path()
    try:
        importlib.invalidate_caches()
        import winpty
        from winpty import PtyProcess
        pty = True
    except Exception: pty = False
    return {'OpenSSH Client (ssh and ssh-keygen)': bool(shutil.which('ssh') and shutil.which('ssh-keygen')), 'Interactive terminal (pywinpty)': pty, 'Signed updates (cryptography)': crypto_ready()}

def elevated_ssh():
    import ctypes
    from ctypes import wintypes as w
    class Info(ctypes.Structure):
        _fields_=[('cbSize',w.DWORD),('fMask',w.ULONG),('hwnd',w.HWND),('lpVerb',w.LPCWSTR),('lpFile',w.LPCWSTR),('lpParameters',w.LPCWSTR),('lpDirectory',w.LPCWSTR),('nShow',ctypes.c_int),('hInstApp',w.HINSTANCE),('lpIDList',ctypes.c_void_p),('lpClass',w.LPCWSTR),('hkeyClass',w.HKEY),('dwHotKey',w.DWORD),('hIcon',w.HANDLE),('hProcess',w.HANDLE)]
    shell=ctypes.WinDLL('shell32',use_last_error=True); kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    shell.ShellExecuteExW.argtypes=[ctypes.POINTER(Info)]; shell.ShellExecuteExW.restype=w.BOOL
    kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]; kernel.WaitForSingleObject.restype=w.DWORD
    kernel.GetExitCodeProcess.argtypes=[w.HANDLE,ctypes.POINTER(w.DWORD)]; kernel.GetExitCodeProcess.restype=w.BOOL
    kernel.CloseHandle.argtypes=[w.HANDLE]
    root=pathlib.Path(os.environ.get('SystemRoot',r'C:\Windows'))
    exe=root/('Sysnative' if (root/'Sysnative').exists() else 'System32')/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    script="$ErrorActionPreference='Stop'; try { Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0 | Out-Null; exit 0 } catch { exit 1 }"
    i=Info(); i.cbSize=ctypes.sizeof(i); i.fMask=0x40; i.lpVerb='runas'; i.lpFile=str(exe); i.lpParameters=subprocess.list2cmdline(['-NoProfile','-NonInteractive','-WindowStyle','Hidden','-Command',script]); i.nShow=0
    if not shell.ShellExecuteExW(ctypes.byref(i)): raise OSError(ctypes.get_last_error(),'OpenSSH installation could not start (UAC may have been cancelled).')
    try:
        if kernel.WaitForSingleObject(i.hProcess,0xffffffff)!=0: raise RuntimeError('Could not wait for installer.')
        code=w.DWORD();
        if not kernel.GetExitCodeProcess(i.hProcess,ctypes.byref(code)): raise RuntimeError('Could not read installer status.')
        return code.value
    finally: kernel.CloseHandle(i.hProcess)

def install(parent):
    if not messagebox.askyesno('Install requirements','Install missing Windows requirements? Internet access may be needed. OpenSSH or the Microsoft Visual C++ x64 runtime may request administrator approval. Tailscale is optional and will not be installed.',parent=parent): return
    win=tk.Toplevel(parent); win.title('Install Windows requirements'); win.geometry('670x420'); win.transient(parent); win.grab_set(); win.protocol('WM_DELETE_WINDOW',lambda:None)
    ttk.Label(win,text='Windows requirements',font=('TkDefaultFont',15,'bold')).pack(pady=10)
    out=tk.Text(win,wrap='word',height=15); out.pack(fill='both',expand=True,padx=12); out.configure(state='disabled')
    bar=ttk.Progressbar(win,mode='indeterminate'); bar.pack(fill='x',padx=12,pady=8); bar.start(12)
    close=ttk.Button(win,text='Close',state='disabled',command=win.destroy); close.pack(pady=8)
    q=queue.Queue()
    def log(s): q.put(str(s))
    def work():
        try:
            status=checks()
            if not all(list(status.values())[1:]):
                if getattr(sys,'frozen',False):
                    log('Checking bundled dependencies...')
                    if crypto_error:
                        log(crypto_error)
                    try:
                        install_runtime(log)
                    except Exception as e:
                        log(f'Runtime installation failed: {e}')
                else:
                    log('Installing missing Python dependencies…')
                    exe=pathlib.Path(sys.executable); console=exe.with_name('python.exe') if exe.name.lower()=='pythonw.exe' else exe
                    if not console.exists(): console=exe
                    args=[str(console),'-m','pip','install','--disable-pip-version-check',*([ 'pywinpty'] if not list(status.values())[1] else []),*(['cryptography'] if not crypto_ready() else [])]
                    def run(args):
                        with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
                            for line in p.stdout: log(line.rstrip())
                            return p.wait()
                    if subprocess.run([str(console),'-m','pip','--version'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).returncode:
                        log('Installing pip first…'); run([str(console),'-m','ensurepip','--upgrade'])
                    rc=run(args)
                    if rc: log(f'Python dependency installer failed (exit {rc}). Check the output above.')
            if not list(status.values())[0]:
                log('Installing Windows OpenSSH Client. Approve the Windows UAC prompt if shown…')
                try: log(f'OpenSSH installer exit code: {elevated_ssh()}')
                except Exception as e: log(e)
            log('\nFinal requirements check:')
            for name,ok in checks().items(): log(f'{name}: '+('Ready' if ok else 'Missing or not usable'))
            log('If a dependency remains missing, review the messages above. Restart the application if Windows requests a restart.')
        except Exception as e: log(f'Installation error: {e}')
        finally: q.put(None)
    def poll():
        while True:
            try: s=q.get_nowait()
            except queue.Empty: break
            if s is None:
                bar.stop(); close.configure(state='normal'); win.protocol('WM_DELETE_WINDOW',win.destroy); return
            out.configure(state='normal'); out.insert('end',s+'\n'); out.see('end'); out.configure(state='disabled')
        win.after(100,poll)
    threading.Thread(target=work,daemon=True).start(); poll()
