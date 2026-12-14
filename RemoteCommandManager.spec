# -*- mode: python ; coding: utf-8 -*-
import sys, pathlib
from PyInstaller.utils.hooks import collect_all

datas = [('terminal_assets', 'terminal_assets')]
binaries = [(str(pathlib.Path(sys.base_prefix)/dll), '.') for dll in ('python3.dll','vcruntime140.dll','vcruntime140_1.dll')]
hiddenimports = ['cryptography.hazmat.bindings._rust']
cd, cb, ch = collect_all('cryptography')
datas += cd; binaries += cb; hiddenimports += ch
tmp_ret = collect_all('winpty')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['remote_manager.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='RemoteCommandManager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
