# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
from pathlib import Path
import _ssl
import argparse

parser = argparse.ArgumentParser()
parser.add_argument('--standalone-name')
parser.add_argument('--notices')
parser.add_argument('--include-qwen', action='store_true')
options = parser.parse_args()

mp_data = collect_data_files('mediapipe')
mp_binaries = collect_dynamic_libs('mediapipe')
# Package the OpenSSL DLLs belonging to this Python build. DLLs from tools
# such as Poppler may use the same names but are unsuitable for Python's _ssl.
ssl_dir = Path(_ssl.__file__).parent
ssl_binaries = [(str(path), '.') for pattern in ('libssl-*.dll', 'libcrypto-*.dll')
                for path in ssl_dir.glob(pattern)]
standalone_data = []
if options.standalone_name:
    standalone_data = [('先看这里.txt', '.'), ('THIRD_PARTY_NOTICES.md', '.'),
                       (options.notices, 'THIRD_PARTY_LICENSES')]
if options.include_qwen:
    assets = Path('review-model')
    if not (assets / 'qwen3-0.6b-q4.gguf').is_file() or not (assets / 'llama-completion.exe').is_file():
        raise SystemExit('The standalone build requires the local review model and CPU runner.')
    standalone_data += [(str(item), 'review-model') for item in assets.iterdir()
                       if item.is_file() and item.name != 'llama.exe']
a = Analysis(
    ['app.py'], pathex=[], binaries=mp_binaries + ssl_binaries,
    datas=mp_data + [('models/pose_landmarker_lite.task', 'models'), ('models/pose_landmarker_lite.json', 'models'),
                     ('models/face_landmarker.task', 'models'), ('models/face_landmarker.json', 'models')] + standalone_data,
    hiddenimports=['mediapipe.tasks.python.vision.pose_landmarker', 'mediapipe.tasks.python.vision.face_landmarker'],
    hookspath=[], hooksconfig={'matplotlib': {'backends': ['Agg']}}, runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtPdf', 'IPython', 'pytest'],
    noarchive=False,
)
# Qt uses the Windows ICU API. The host's Poppler directory can put a different
# ICU build on PATH; never bundle that unrelated, ABI-incompatible same-name DLL.
a.binaries = [entry for entry in a.binaries
              if not ('native' in entry[1].lower() and 'poppler' in entry[1].lower())]
pyz = PYZ(a.pure)
if options.standalone_name:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=options.standalone_name,
              debug=False, bootloader_ignore_signals=False, strip=False, upx=False, console=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='SitWell', debug=False,
              bootloader_ignore_signals=False, strip=False, upx=False, console=False)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='SitWell')
