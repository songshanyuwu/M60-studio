# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['PySide6.QtMultimedia', 'PySide6.QtNetwork']
hiddenimports += collect_submodules('mido')
hiddenimports += collect_submodules('rtmidi')


a = Analysis(
    ['m60studio_launcher.py'],
    pathex=[],
    binaries=[],
    datas=[('m60studio/layers.json', 'm60studio')],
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
    [],
    exclude_binaries=True,
    name='M60 Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file='scripts/entitlements.plist',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='M60 Studio',
)
app = BUNDLE(
    coll,
    name='M60 Studio.app',
    icon=None,
    bundle_identifier='com.m60studio.app',
)
