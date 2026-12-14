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

with tempfile.TemporaryDirectory() as tmp:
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
