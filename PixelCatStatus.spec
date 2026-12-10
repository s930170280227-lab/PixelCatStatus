# -*- mode: python ; coding: utf-8 -*-
import os
import sys
import shutil
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

_conda_lib_bin = Path(sys.prefix) / 'Library' / 'bin'
if _conda_lib_bin.is_dir():
    os.environ['PATH'] = str(_conda_lib_bin) + os.pathsep + os.environ.get('PATH', '')

project_dir = Path(SPECPATH)
if not (project_dir / 'library').is_dir():
    raise RuntimeError('Missing library/ USB driver folder.')
if not (project_dir / 'status_images').is_dir():
    raise RuntimeError('Missing status_images/ folder.')

hiddenimports = ['PIL._tkinter_finder']
hiddenimports += collect_submodules('library')
hiddenimports += collect_submodules('serial')
hiddenimports += collect_submodules('pystray')


a = Analysis(
    ['app.py'],
    pathex=[str(_conda_lib_bin)] if _conda_lib_bin.is_dir() else [],
    binaries=[],
    datas=[('PixelCatStatus.ico', '.')],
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
    name='PixelCatStatus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['PixelCatStatus.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='PixelCatStatus',
)

# Keep images editable beside the executable, with no duplicate bundled copy.
external_images = Path(DISTPATH) / 'PixelCatStatus' / 'status_images'
external_images.mkdir(parents=True, exist_ok=True)
for source in (project_dir / 'status_images').iterdir():
    if source.is_file() and source.suffix.lower() in ('.png', '.jpg', '.jpeg', '.gif'):
        shutil.copy2(source, external_images / source.name)
