"""Use synthetic GitHub responses and a disposable publisher. Launch a real updated GUI."""
import io
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from test_update import fixture, TAG, u

def check_device_fields():
    import remote_manager as manager
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    try:
        with patch.object(manager,'CONFIG',Path(tmp)/'empty.json'):
            app = manager.App(root)
            for dark in (True,False):
                app.set_theme(dark)
                app.edit()
                root.update_idletasks()
                dialog = root.grab_current()
                fields = [w for w in dialog.winfo_children() if isinstance(w,ttk.Entry)]
                assert len(fields)==7 and fields[4].get()=='22'
                for entry in fields:
                    entry.insert('end','sample')
                    entry.selection_range(0,'end')
                    assert entry.get().endswith('sample')
                    for state in ((),('focus',)):
                        def color(option):
                            return root.winfo_rgb(ttk.Style(root).lookup('TEntry',option,state))
                        assert color('foreground') != color('fieldbackground')
                        assert color('insertcolor') == color('foreground')
                        assert color('selectforeground') != color('selectbackground')
                        assert color('fieldbackground') == root.winfo_rgb(app.colors[0])
                dialog.destroy()
    finally:
        root.destroy()

with tempfile.TemporaryDirectory() as tmp:
    check_device_fields()
    import sys
    config = Path(tmp)/'profiles.json'
    config.write_text('{}')
    for expected,choice in [('Light','Dark'),('Dark','Light'),('Light','Dark')]:
        subprocess.run([sys.executable,'-c','''
import tkinter as tk, remote_manager as m, sys
m.CONFIG = m.pathlib.Path(sys.argv[1])
root = tk.Tk()
app = m.App(root)
assert app.theme.get() == sys.argv[2]
assert app.cmd.cget('background') == ('#16202a' if sys.argv[2]=='Dark' else '#ffffff')
app.choose_theme(sys.argv[3]=='Dark')
root.destroy()
''',str(config),expected,choice],env=dict(os.environ,RCM_SMOKE_TEST='1'),check=True,timeout=30)
    assert config.read_text()=='{}'
    root = Path(tmp)
    name = 'RemoteCommandManager-'+TAG+u.BINARY_SUFFIX
    candidate = root/name
    shutil.copy2(Path('output')/name,candidate)
    responses = fixture(root,candidate)
    client = 'test-client'+('.exe' if os.name=='nt' else '')
    runner = root/client
    shutil.copy2(Path('output')/client,runner)
    installed = root/('Manager'+runner.suffix)
    shutil.copy2(runner,installed)
    for file in ['devices.json','update-settings.json','dummy-ssh-key']:
        (root/file).write_text('{}')
    assert (root/'rcm-theme.txt').read_text()=='Dark'
    saved = {f:f.read_bytes() for f in root.iterdir() if f not in (candidate,runner,installed)}
    with patch.object(u,'FROZEN',True), patch.object(u,'VERSION','0.0.1'), patch.object(u,'ROOT',root), patch.object(u,'request',lambda url:io.BytesIO(responses[url])):
        temp,bundle = u.prepare(*u.latest(u.REPOSITORY))
    try:
        subprocess.run([runner,'--apply-update',root,bundle,TAG,installed.name],
                       env=dict(os.environ,RCM_SMOKE_TEST='1'),check=True,timeout=90)
        for _ in range(300):
            if (root/'smoke-ready').exists():
                break
            time.sleep(.1)
        assert (root/'smoke-ready').read_text()==TAG[1:]
        assert installed.read_bytes()==candidate.read_bytes()
        assert all(f.read_bytes()==data for f,data in saved.items())
        time.sleep(2)
        print('Verified install, preservation, and GUI restart',TAG)
    finally:
        shutil.rmtree(temp)
