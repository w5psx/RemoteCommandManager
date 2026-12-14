"""Codex release entry point. Sign a reviewed successful main build on the owner's PC."""
import json
import pathlib
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import simpledialog
import updater as u

gh = shutil.which('gh') or r'C:\Program Files\GitHub CLI\gh.exe'

def api(path):
    return json.loads(subprocess.check_output([gh,'api','repos/'+u.REPOSITORY+'/'+path]))

def publish():
    sha = api('commits/main')['sha']
    runs = api('actions/workflows/build.yml/runs?branch=main&event=push&head_sha='+sha)['workflow_runs']
    if not runs or runs[0]['conclusion']!='success' or runs[0]['head_sha']!=sha:
        raise RuntimeError('Current main must pass both builds before signing.')
    run = runs[0]
    tag = 'v'+u.VERSION
    trusted = u.ROOT/'dist'/u.TRUST_FILE
    _, fingerprint = u.public_key(trusted)
    private = pathlib.Path.home()/'.rcm-release-keys'/'rcm_release_signing'
    if u.public_key(private.with_suffix('.pub'))[1] != fingerprint:
        raise ValueError('Publisher mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp)
        packages = []
        for platform,suffixes in [('Windows',['-windows-x64.exe']),('Linux',['-linux-x64','.zip'])]:
            subprocess.run([gh,'run','download',str(run['id']),'--repo',u.REPOSITORY,
                            '--name','candidate-'+platform,'--dir',tmp],check=True)
            for suffix in suffixes:
                package = folder/('RemoteCommandManager-'+tag+suffix)
                if not package.is_file() or package.resolve()!=package:
                    raise ValueError(package.name)
                packages.append(package)
        window = tk.Tk()
        window.withdraw()
        password = simpledialog.askstring('Release approval',
            f'Sign and publish {tag} for Windows, Linux and source?\nReviewed commit {sha}\nPublisher {fingerprint}\nEnter local signing passphrase to approve.',show='*',parent=window)
        window.destroy()
        if not password:
            raise SystemExit('Cancelled')
        signatures = [u.sign_package(private,p,password,trusted) for p in packages]
        del password
        for p,s in zip(packages,signatures):
            digest = 'sha256:'+u.hashlib.sha256(p.read_bytes()).hexdigest()
            u.verify_signature(trusted.parent,u.signed_message(tag,p.name,p.stat().st_size,digest),s.read_bytes())
        if api('commits/main')['sha']!=sha:
            raise RuntimeError('Main changed during approval')
        subprocess.run([gh,'release','create',tag,'--repo',u.REPOSITORY,'--target',sha,
                        '--title','Remote Command Manager '+tag,'--generate-notes',
                        *packages,*signatures],check=True)

if __name__=='__main__':
    publish()
