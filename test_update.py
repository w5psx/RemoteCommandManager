import hashlib
import io
import json
import secrets
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import updater as u

TAG = 'v'+u.VERSION

def fixture(root, package):
    password = secrets.token_urlsafe(32)
    private = root/'temporary'
    u.generate_signing_key(private, password).rename(root/u.TRUST_FILE)
    signature = u.sign_package(private, package, password, root/u.TRUST_FILE)
    responses = {}
    assets = []
    base = 'https://github.com/'+u.REPOSITORY+'/releases/download/'+TAG+'/'
    for file in (package, signature):
        data = file.read_bytes()
        url = base+file.name
        responses[url] = data
        assets.append(dict(name=file.name, size=len(data), browser_download_url=url,
                           digest='sha256:'+hashlib.sha256(data).hexdigest()))
    responses['https://api.github.com/repos/'+u.REPOSITORY+'/releases/latest'] = json.dumps(
        dict(tag_name=TAG, assets=assets)).encode()
    return responses

class Update(unittest.TestCase):
    def test_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root/u.asset_name(TAG)
            with zipfile.ZipFile(package,'w') as z:
                for name in u.FILES:
                    z.write(name,'RemoteCommandManager/'+name)
                z.writestr('RemoteCommandManager/devices.json','bad')
            responses = fixture(root, package)
            (root/'devices.json').write_text('keep')
            with patch.object(u,'ROOT',root), patch.object(u,'request',lambda url:io.BytesIO(responses[url])):
                self.assertIsNone(u.latest(u.REPOSITORY))
                with patch.object(u,'VERSION','0.0.1'):
                    release = u.latest(u.REPOSITORY)
                    temp,bundle = u.prepare(*release)
                    self.addCleanup(u.shutil.rmtree,temp)
                    with patch.object(u.subprocess,'Popen') as restart:
                        u.helper([root,bundle,TAG,'remote_manager.py'])
                        restart.assert_called_once()
                    self.assertEqual((root/'devices.json').read_text(),'keep')
                    url = release[1]['browser_download_url']
                    responses[url] = bytes(len(responses[url]))
                    with self.assertRaisesRegex(ValueError,'SHA-256'):
                        u.prepare(*release)
                    responses[url] = package.read_bytes()
                    responses[url+'.sig'] = bytes(64)
                    with self.assertRaisesRegex(ValueError,'signature'):
                        u.prepare(*release)

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage = root/'stage'
            stage.mkdir()
            (root/'a').write_text('old')
            (stage/'a').write_text('new')
            with self.assertRaises(FileNotFoundError):
                u.install_files(root, stage, ['a','b'])
            self.assertEqual((root/'a').read_text(),'old')
