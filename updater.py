"""GitHub public release updater. No GitHub credentials are used."""
import hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
VERSION = '1.2.10'
REPOSITORY = 'w5psx/RemoteCommandManager'
NAMESPACE = 'remote-command-manager-release-v1'
TRUST_FILE = 'publisher.pub'
ROOT = pathlib.Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
FROZEN = getattr(sys, 'frozen', False)
SETTINGS = ROOT / 'update-settings.json'
FILES = {'remote_manager.py','updater.py','interactive.py','requirements_gui.py','README.txt','Launch-Linux.sh','Launch-Windows.cmd','Build-Windows-EXE.cmd','Install-Windows-Requirements.cmd','terminal_assets/LICENSE-xterm.txt','terminal_assets/xterm.css','terminal_assets/fit.js','terminal_assets/console.html','terminal_assets/xterm.js','sign-release.py'}

BINARY_SUFFIX = '-windows-x64.exe' if os.name == 'nt' else '-linux-x64'

def asset_name(tag):
    version(tag)
    return 'RemoteCommandManager-v'+tag.lstrip('v')+(BINARY_SUFFIX if FROZEN else '.zip')

def version(s):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', s)
    if not m: raise ValueError('Release tag must be vMAJOR.MINOR.PATCH')
    return tuple(map(int, m.groups()))

def repo_valid(s):
    return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', s)) and s.split('/')[1] not in ('.','..')

def repository():
    return REPOSITORY

def public_key(path):
    import base64, struct
    parts=path.read_text(encoding='ascii').strip().split()
    if len(parts)<2 or parts[0]!='ssh-ed25519': raise ValueError('Select a dedicated Ed25519 PUBLIC signing key.')
    raw=base64.b64decode(parts[1],validate=True)
    if len(raw)!=51 or raw[:15]!=b'\x00\x00\x00\x0bssh-ed25519' or raw[15:19]!=b'\x00\x00\x00\x20': raise ValueError('Invalid Ed25519 public key.')
    return ' '.join(parts[:2]), 'SHA256:'+base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')

def configure(parent):
    from tkinter import filedialog
    dest=ROOT/TRUST_FILE
    if dest.exists():
        try: _,fp=public_key(dest); messagebox.showinfo('Trusted publisher',REPOSITORY+'\n'+fp+'\nTrust key is locked. Key rotation requires a verified manual installation.',parent=parent)
        except Exception as e: messagebox.showerror('Trusted publisher',str(e),parent=parent)
        return
    f=filedialog.askopenfilename(title='Select your independently verified RELEASE signing public key',filetypes=[('Public key','*.pub')],parent=parent)
    if not f:return
    try:
        key,fp=public_key(pathlib.Path(f))
        if not messagebox.askyesno('Establish publisher trust',REPOSITORY+'\n'+fp+'\nCompare this fingerprint with your locally generated RELEASE signing key before accepting. Never use a key obtained from an unverified release. Trust this key?',parent=parent):return
        with dest.open('x',encoding='ascii') as out:out.write(key+'\n')
    except Exception as e:messagebox.showerror('Trusted publisher',str(e),parent=parent)

def generate_signing_key(private, password):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as s
    if len(password)<12: raise ValueError('Use a passphrase of at least 12 characters.')
    private=pathlib.Path(private); public=private.with_name(private.name+'.pub')
    if private.exists() or public.exists(): raise FileExistsError('Signing key already exists. Import its public key instead; do not overwrite it.')
    key=Ed25519PrivateKey.generate()
    raw=key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.BestAvailableEncryption(password.encode('utf-8')))
    pub=key.public_key().public_bytes(s.Encoding.OpenSSH,s.PublicFormat.OpenSSH)+b'\n'
    fd=os.open(private,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f: f.write(raw)
    with public.open('xb') as f: f.write(pub)
    return public

def enroll_public(path):
    key,fp=public_key(path)
    with (ROOT/TRUST_FILE).open('x',encoding='ascii') as f: f.write(key+'\n')
    return fp

def setup_publisher(parent):
    from tkinter import filedialog
    if (ROOT/TRUST_FILE).exists(): return configure(parent)
    if not messagebox.askyesno('Create release signing key','Create your own dedicated release signing key on this computer?\n\nDo this only on your release-owner computer, not every computer receiving updates. The private key stays local and is encrypted with your passphrase. Other computers must import the same public key.',parent=parent):return
    directory=pathlib.Path.home()/'.rcm-release-keys'
    try:
        directory.mkdir(mode=0o700,exist_ok=True)
        private=directory/'rcm_release_signing'
        if private.exists() or private.with_name(private.name+'.pub').exists():
            messagebox.showinfo('Existing key','A signing key already exists at '+str(private)+'. Use Import public signing key to enroll its .pub file.',parent=parent);return
        password=simpledialog.askstring('Protect signing key','Choose a strong passphrase (at least 12 characters):',show='*',parent=parent)
        if password is None:return
        if len(password)<12:raise ValueError('Use a passphrase of at least 12 characters.')
        again=simpledialog.askstring('Confirm passphrase','Enter the passphrase again:',show='*',parent=parent)
        if again is None:return
        if password!=again:raise ValueError('Passphrases do not match. No key was created.')
        pub=generate_signing_key(private,password)
        _,fp=public_key(pub)
        enroll_public(pub)
        messagebox.showinfo('Publisher enrolled','Signing key created and trusted on this computer.\n\nPublic key: '+str(pub)+'\nFingerprint: '+fp+'\n\nBack up the encrypted private key securely and remember its passphrase. Export only the public key to other computers. Never upload the private key. Updates require a published signed release.',parent=parent)
    except Exception as e:messagebox.showerror('Signing key setup',str(e),parent=parent)

def export_public(parent):
    from tkinter import filedialog
    try:
        key,fp=public_key(ROOT/TRUST_FILE)
        filename=filedialog.asksaveasfilename(parent=parent,title='Export trusted PUBLIC key',initialfile='rcm_release_signing.pub',defaultextension='.pub',filetypes=[('Public key','*.pub')])
        if not filename:return
        with pathlib.Path(filename).open('x',encoding='ascii') as f:f.write(key+'\n')
        messagebox.showinfo('Public key exported','Compare this fingerprint on the receiving computer:\n'+fp,parent=parent)
    except Exception as e:messagebox.showerror('Export public key',str(e),parent=parent)

def sign_package(private, package, password, trusted):
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private=pathlib.Path(private); package=pathlib.Path(package)
    m=re.fullmatch(r'RemoteCommandManager-(v\d+\.\d+\.\d+)(?:\.zip|-windows-x64\.exe|-linux-x64)',package.name)
    if not m or not 0<package.stat().st_size<=300*1024*1024:raise ValueError('Select a valid release ZIP or x64 executable (maximum 300 MB).')
    raw=private.read_bytes()
    loader=s.load_ssh_private_key if raw.startswith(b'-----BEGIN OPENSSH PRIVATE KEY-----') else s.load_pem_private_key
    key=loader(raw,password=password.encode('utf-8'))
    if not isinstance(key,Ed25519PrivateKey):raise ValueError('Ed25519 signing key required.')
    expected,_=public_key(pathlib.Path(trusted))
    if key.public_key().public_bytes(s.Encoding.OpenSSH,s.PublicFormat.OpenSSH).decode('ascii')!=expected:raise ValueError('Private signing key does not match the enrolled publisher.')
    h=hashlib.sha256(); size=0
    with package.open('rb') as f:
        for chunk in iter(lambda:f.read(131072),b''):h.update(chunk);size+=len(chunk)
    sig=key.sign(signed_message(m.group(1),package.name,size,'sha256:'+h.hexdigest()))
    dest=package.with_name(package.name+'.sig')
    with dest.open('xb') as f:f.write(sig)
    return dest

def sign_gui(parent):
    from tkinter import filedialog
    if not (ROOT/TRUST_FILE).exists():return messagebox.showerror('Sign release','Enroll your release publisher first.',parent=parent)
    package=filedialog.askopenfilename(parent=parent,title='Select a release package you have built and reviewed',filetypes=[('Release packages','*')])
    if not package:return
    if not messagebox.askyesno('Sign release','Sign this exact package as trusted software for ALL your computers? Only sign packages you built or independently reviewed.\n\n'+package,parent=parent):return
    private=filedialog.askopenfilename(parent=parent,title='Select encrypted PRIVATE release signing key (never upload)',initialdir=str(pathlib.Path.home()/'.rcm-release-keys'),initialfile='rcm_release_signing')
    if not private:return
    password=simpledialog.askstring('Release signing','Signing key passphrase:',show='*',parent=parent)
    if password is None:return
    try:
        dest=sign_package(private,package,password,ROOT/TRUST_FILE)
        messagebox.showinfo('Signed release','Signature created: '+str(dest)+'\nPublish the package and its .sig file together on GitHub. Do not publish the private key.',parent=parent)
    except Exception as e:messagebox.showerror('Sign release',str(e),parent=parent)

def publisher_menu(parent):
    w=tk.Toplevel(parent); w.title('Trusted publisher'); w.transient(parent); w.grab_set()
    ttk.Label(w,text='Release signing and publisher trust',font=('TkDefaultFont',14,'bold')).pack(padx=20,pady=12)
    ttk.Label(w,text='Create a signing key ONCE on your release-owner computer.\nOther computers import the same public key.\nPrivate keys must never be uploaded.',justify='left').pack(padx=20,pady=8)
    def action(fn):
        w.destroy();fn(parent)
    for label,fn in [('Create and enroll signing key',setup_publisher),('Import public signing key / View fingerprint',configure),('Export trusted public key',export_public),('Sign release package',sign_gui)]:
        ttk.Button(w,text=label,command=lambda fn=fn:action(fn)).pack(fill='x',padx=20,pady=4)
    ttk.Button(w,text='Close',command=w.destroy).pack(pady=12)

def signed_message(tag, filename, size, digest):
    return ('RCM-RELEASE-V1\n'+REPOSITORY+'\n'+tag+'\n'+filename+'\n'+str(size)+'\n'+digest.lower()+'\n').encode('ascii')

def verify_signature(root, message, signature):
    key,_=public_key(root/TRUST_FILE)
    verify_ed25519(key,message,signature)

def verify_ed25519(key,message,signature):
    try:
        from cryptography.hazmat.primitives.serialization import load_ssh_public_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
    except ImportError as e:raise ValueError('Install the cryptography dependency using Tools > Install requirements.') from e
    publisher=load_ssh_public_key(key.encode('ascii'))
    if not isinstance(publisher,Ed25519PublicKey) or len(signature)!=64:raise ValueError('Invalid publisher signature.')
    try:publisher.verify(signature,message)
    except InvalidSignature as e:raise ValueError('Publisher signature verification failed. Update refused.') from e

def verify_bundle(root, package, tag, filename, signature):
    if version(tag)<=version(VERSION):raise ValueError('Downgrade or same-version update refused.')
    expected=asset_name(tag)
    if filename!=expected or package.name!=filename:raise ValueError('Unexpected package name.')
    if package.stat().st_size>300*1024*1024:raise ValueError('Package too large.')
    with package.open('rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(131072),b''):h.update(chunk)
    verify_signature(root,signed_message(tag,filename,package.stat().st_size,'sha256:'+h.hexdigest()),signature)

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RemoteCommandManager/'+VERSION,'Accept':'application/vnd.github+json' if 'api.github.com' in url else '*/*'}),timeout=30)

def latest(repo):
    if repo != REPOSITORY: raise ValueError('Untrusted repository.')
    with request('https://api.github.com/repos/'+repo+'/releases/latest') as r:
        release=json.loads(r.read(4*1024*1024))
    tag=release['tag_name']; v=version(tag)
    if v<=version(VERSION): return None
    if release.get('draft') or release.get('prerelease'): raise ValueError('Not a stable public release.')
    filename=asset_name(tag)
    asset=next((a for a in release['assets'] if a['name']==filename),None)
    if not asset: raise ValueError('Release lacks the required asset: '+filename)
    digest=asset.get('digest') or ''
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}',digest): raise ValueError('Release asset lacks a GitHub SHA-256 digest. Installation refused.')
    url=asset['browser_download_url']
    expected='https://github.com/'+repo+'/releases/download/'+tag+'/'+filename
    if url.lower()!=expected.lower(): raise ValueError('Unexpected release download URL.')
    if not 0 < asset['size'] <= 300*1024*1024: raise ValueError('Invalid asset size.')
    sig=next((a for a in release['assets'] if a['name']==filename+'.sig'),None)
    if not sig or sig['size']!=64:raise ValueError('Release signature missing or invalid.')
    if sig['browser_download_url']!=expected+'.sig':raise ValueError('Unexpected signature URL.')
    return tag, asset, sig

def download(asset, path, progress=lambda n,total:None):
    h=hashlib.sha256(); n=0; total=asset['size']
    with request(asset['browser_download_url']) as r, open(path,'wb') as f:
        while True:
            b=r.read(128*1024)
            if not b: break
            n+=len(b)
            if n>total: raise ValueError('Download exceeded declared size.')
            h.update(b); f.write(b); progress(n,total)
    if n!=total or 'sha256:'+h.hexdigest()!=asset['digest'].lower(): raise ValueError('Download size or SHA-256 verification failed.')

def extract(path, stage):
    with zipfile.ZipFile(path) as z:
        seen=set(); total=0
        for info in z.infolist():
            if info.is_dir(): continue
            name=info.filename
            if not name.startswith('RemoteCommandManager/'): continue
            rel=name[len('RemoteCommandManager/'):]
            if rel not in FILES: continue
            if rel in seen: raise ValueError('Duplicate application file.')
            seen.add(rel); total+=info.file_size
            if total>50*1024*1024: raise ValueError('Source package too large.')
            target=stage/rel; target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src, target.open('wb') as dst: shutil.copyfileobj(src,dst)
        if seen!=FILES: raise ValueError('Incomplete application package: '+', '.join(sorted(FILES-seen)))

def install_files(root, stage, names):
    backup=pathlib.Path(tempfile.mkdtemp(prefix='.rcm-backup-',dir=root)); changed=[]
    try:
        for name in sorted(names):
            target=root/name; source=stage/name; old=backup/name
            target.parent.mkdir(parents=True,exist_ok=True); old.parent.mkdir(parents=True,exist_ok=True)
            existed=target.exists()
            if existed: shutil.copy2(target,old)
            fd, tmpname = tempfile.mkstemp(dir=target.parent)
            os.close(fd)
            temp=pathlib.Path(tmpname)
            shutil.copy2(source,temp)
            if existed: shutil.copymode(target,temp)
            elif name.endswith('.sh'): temp.chmod(0o755)
            # Windows executable may still be closing; retry sharing violations.
            for attempt in range(60):
                try: os.replace(temp,target); break
                except PermissionError:
                    if attempt==59: raise
                    time.sleep(0.5)
            changed.append((name,existed))
    except Exception:
        for name,existed in reversed(changed):
            target=root/name
            if existed: os.replace(backup/name,target)
            else: target.unlink(missing_ok=True)
        raise
    return backup

def helper(args):
    root, bundle, tag, exe = args
    root=pathlib.Path(root); bundle=pathlib.Path(bundle)
    try:
        time.sleep(2)
        kind='exe' if FROZEN else 'source'
        if pathlib.Path(exe).name!=exe or (kind=='source' and exe!='remote_manager.py') or exe in ('', '.', '..', TRUST_FILE, 'devices.json', 'update-settings.json') or (kind=='exe' and os.name=='nt' and not exe.lower().endswith('.exe')):raise ValueError('Invalid executable name.')
        filename=asset_name(tag)
        package=bundle/filename
        signature=(bundle/(filename+'.sig')).read_bytes()
        with tempfile.TemporaryDirectory(prefix='rcm-stage-') as staging:
            stage=pathlib.Path(staging)
            snapshot=stage/filename
            shutil.copyfile(package,snapshot)
            verify_bundle(root,snapshot,tag,filename,signature)
            if FROZEN:
                snapshot.rename(stage/exe)
                (stage/exe).chmod(0o755)
            else:extract(snapshot,stage)
            names={exe} if FROZEN else FILES
            backup=install_files(root,stage,names)

        env=os.environ.copy(); env['PYINSTALLER_RESET_ENVIRONMENT']='1'
        cmd=[str(root/exe)] if kind=='exe' else [sys.executable,str(root/'remote_manager.py')]
        subprocess.Popen(cmd,cwd=root,env=env)
        (root/'update-result.txt').write_text('Update installed. Previous files: '+str(backup))
    except Exception as e:
        try: (root/'update-result.txt').write_text('Update failed: '+str(e))
        except OSError: pass
        try:
            r=tk.Tk(); r.withdraw(); messagebox.showerror('Update failed',str(e)); r.destroy()
        except Exception: pass

def prepare(tag,asset,sig,progress=lambda n,t:None):
    temp=None
    try:
        temp=pathlib.Path(tempfile.mkdtemp(prefix='rcm-update-')); bundle=temp/'bundle'; bundle.mkdir(); path=bundle/asset['name']; download(asset,path,progress)
        with request(sig['browser_download_url']) as r: signature=r.read(65)
        if len(signature)!=sig['size']:raise ValueError('Signature size mismatch.')
        verify_bundle(ROOT,path,tag,asset['name'],signature)
        (bundle/(asset['name']+'.sig')).write_bytes(signature)
        return temp,bundle
    except Exception:
        if temp: shutil.rmtree(temp,ignore_errors=True)
        raise

def startup(app,retry=False):
    if app.update_checked and not retry:return
    app.update_checked=False
    app.update_status('checking')
    def work():
        try:
            release=latest(repository())
        except Exception:
            app.events.put(('update',None,'failed'))
            return
        app.events.put(('update',release,'available' if release else 'current'))
    threading.Thread(target=work,daemon=True).start()

def offer(app,release):
    if app.update_checked:return
    app.update_status('available',release[0])
    if app.busy or app.r.grab_current():
        app.r.after(1500,lambda:offer(app,release))
        return
    if not (ROOT/TRUST_FILE).exists():
        app.update_checked=True
        messagebox.showinfo('Update available',release[0]+' is available. Import your verified publisher public key under Tools > Trusted publisher before updating.',parent=app.r)
        return
    check(app,release)

def check(app,release=None):
    parent=app.r
    try: repo=repository()
    except Exception as e: return messagebox.showerror('Updates',str(e),parent=parent)
    if not (ROOT/TRUST_FILE).exists():
        publisher_menu(parent); return
    if not repo:
        messagebox.showinfo('Updates','No GitHub release repository has been configured. A public release publisher must exist before automatic updates can work. Use Tools > GitHub update source when a trusted repository is available.',parent=parent); return
    if not repo_valid(repo): return messagebox.showerror('Updates','Invalid repository.',parent=parent)
    app.update_checked=True
    if release is None:app.update_status('checking')
    w=tk.Toplevel(parent); w.title('Remote Command Manager updates'); w.transient(parent); w.geometry('500x190'); w.grab_set(); w.protocol('WM_DELETE_WINDOW',lambda:None)
    status=tk.StringVar(value='Checking '+repo+'…'); ttk.Label(w,textvariable=status,wraplength=460).pack(padx=16,pady=18); bar=ttk.Progressbar(w,maximum=100); bar.pack(fill='x',padx=16,pady=8)
    import queue
    events=queue.Queue()
    def work():
        try: events.put(('latest',latest(repo)))
        except Exception as e: events.put(('error',str(e)))
    def fetch(tag,asset,sig):
        temp=None
        try:
            temp,bundle=prepare(tag,asset,sig,lambda n,t:events.put(('progress',100*n/t)))
            events.put(('ready',(temp,bundle,tag)))
        except Exception as e:
            if temp: shutil.rmtree(temp,ignore_errors=True)
            events.put(('blocked',str(e)))
    def poll():
        try:
            while True:
                action,value=events.get_nowait()
                if action in ('error','blocked'):
                    app.update_status('blocked' if action=='blocked' else 'failed')
                    w.destroy(); messagebox.showerror('Updates',value,parent=parent); return
                if action=='latest':
                    app.update_status('available',value[0]) if value else app.update_status('current')
                    if value is None: w.destroy(); messagebox.showinfo('Updates','You have the latest stable version ('+VERSION+').',parent=parent); return
                    tag,asset,sig=value
                    if not messagebox.askyesno('Update available',f'{tag} is available from {repo}.\nDownload and install this release?\nOnly continue if you trust this publisher.',parent=w): w.destroy(); return
                    status.set('Downloading '+tag+'…'); threading.Thread(target=fetch,args=(tag,asset,sig),daemon=True).start()
                if action=='progress': bar['value']=value
                if action=='ready':
                    temp,bundle,tag=value
                    if not messagebox.askyesno('Verified update','Publisher signature verified. Install now and close SSH sessions? Remote jobs may continue.',parent=w): shutil.rmtree(temp,ignore_errors=True); w.destroy(); return
                    try:
                        if FROZEN:
                            runner=temp/'update-helper.exe'; shutil.copy2(sys.executable,runner); cmd=[str(runner),'--apply-update',str(ROOT),str(bundle),tag,pathlib.Path(sys.executable).name]
                        else:
                            runner=temp/'updater.py'; shutil.copy2(__file__,runner); cmd=[sys.executable,str(runner),'--apply-update',str(ROOT),str(bundle),tag,'remote_manager.py']
                        env=os.environ.copy(); env['PYINSTALLER_RESET_ENVIRONMENT']='1'; subprocess.Popen(cmd,cwd=temp,env=env)
                    except Exception as e: w.destroy(); messagebox.showerror('Updates',str(e),parent=parent); return
                    app.cancel()
                    app.close_consoles()
                    w.destroy(); parent.destroy(); return
        except queue.Empty: pass
        w.after(100,poll)
    if release is None:threading.Thread(target=work,daemon=True).start()
    else:events.put(('latest',release))
    poll()

if __name__=='__main__' and len(sys.argv)==6 and sys.argv[1]=='--apply-update': helper(sys.argv[2:])
