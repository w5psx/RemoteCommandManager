"""Wrap the verified Linux release in a native Debian desktop package."""
import subprocess
import tempfile
from pathlib import Path

import updater
from setup_app import PUBLIC

VERSION = '1.2.10'
LAUNCH = """#!/bin/sh
set -eu
umask 077
if [ "$(id -u)" -eq 0 ]; then
    echo "Run as your normal desktop user." >&2
    exit 1
fi
src=/usr/lib/remote-command-manager
dest="$HOME/.local/opt/RemoteCommandManager"
mkdir -p "$dest"
for file in publisher.pub RemoteCommandManager; do
    if [ ! -e "$dest/$file" ] && [ ! -L "$dest/$file" ]; then
        tmp=$(mktemp "$dest/.new.XXXXXXXX")
        trap 'rm -f "$tmp"' EXIT
        cp "$src/$file" "$tmp"
        if [ "$file" = RemoteCommandManager ]; then chmod 700 "$tmp"; fi
        ln -T "$tmp" "$dest/$file" || test -f "$dest/$file"
        rm -f "$tmp"
        trap - EXIT
    fi
done
exec "$dest/RemoteCommandManager" "$@"
"""
DESKTOP = """[Desktop Entry]
Type=Application
Name=Remote Command Manager
Comment=Manage your SSH devices and interactive terminals
Exec=/usr/bin/remote-command-manager
Icon=utilities-terminal
Terminal=false
Categories=Network;Utility;
"""
CONTROL = f"""Package: remote-command-manager
Version: {VERSION}-1
Section: net
Priority: optional
Architecture: amd64
Maintainer: w5psx <134976694+w5psx@users.noreply.github.com>
Homepage: https://w5psx.github.io/RemoteCommandManager/
Depends: libc6 (>= 2.35), libx11-6, libxext6, libxft2, libxrender1, libxss1, libfontconfig1, libglib2.0-0, libstdc++6, openssh-client, python3, xdg-utils
Description: Remote Command Manager for SSH desktops
 Manage devices, run commands and open interactive SSH terminals.
 The first launch creates a private copy for signed per-user updates.
"""

def build():
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        root = stage/'package'
        def put(name, text, mode=0o644):
            dest = root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(text,encoding='utf8')
            dest.chmod(mode)
        put('DEBIAN/control', CONTROL)
        put('usr/bin/remote-command-manager', LAUNCH, 0o755)
        put('usr/share/applications/RemoteCommandManager.desktop',DESKTOP)
        lib = 'usr/lib/remote-command-manager/'
        put(lib+'publisher.pub', PUBLIC+'\n')
        tag = 'v'+VERSION
        updater.FROZEN = True
        updater.VERSION = '1.2.9'
        updater.BINARY_SUFFIX = '-linux-x64'
        name = updater.asset_name(tag)
        import json
        with updater.request('https://api.github.com/repos/'+updater.REPOSITORY+'/releases/tags/'+tag) as response:
            assets = {asset['name']:asset for asset in json.load(response)['assets']}
        for filename in (name,name+'.sig'):
            asset = assets[filename]
            if asset['browser_download_url'] != 'https://github.com/'+updater.REPOSITORY+'/releases/download/'+tag+'/'+filename:
                raise ValueError('Unexpected asset URL')
            updater.download(asset,stage/filename)
        updater.verify_bundle(root/lib,stage/name,tag,name,(stage/(name+'.sig')).read_bytes())
        binary = (stage/name).rename(root/lib/'RemoteCommandManager')
        binary.chmod(0o755)
        subprocess.run(['dpkg-deb','--root-owner-group','-Zxz','--build',str(root),
                        'remote-command-manager_'+VERSION+'-1_amd64.deb'],check=True)

if __name__=='__main__':
    build()
