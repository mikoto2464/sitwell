# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the SitWell desktop app.  All paths are resolved relative
# to this file (apps/desktop/packaging), so it can be run from any directory:
#   uv run --extra build pyinstaller apps/desktop/packaging/SitWell.spec -- [--standalone-name N] [--notices DIR] [--include-qwen]
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
from pathlib import Path
import _ssl
import argparse

parser = argparse.ArgumentParser()
parser.add_argument('--standalone-name')
parser.add_argument('--notices')
parser.add_argument('--include-qwen', action='store_true')
options = parser.parse_args()

packaging_root = Path(SPECPATH).resolve()          # apps/desktop/packaging
desktop_root = packaging_root.parent               # apps/desktop
repo_root = desktop_root.parent.parent             # repository root
models = desktop_root / 'assets' / 'models'
review_model = desktop_root / 'assets' / 'review-model'
help_file = packaging_root / '先看这里.txt'

required_models = ('pose_landmarker_lite.task', 'face_landmarker.task')
missing = [name for name in required_models if not (models / name).is_file()]
if missing:
    raise SystemExit('Missing models in %s: %s. Run apps/desktop/scripts/download_model.py first.'
                     % (models, ', '.join(missing)))
if not help_file.is_file():
    raise SystemExit('Missing help file: %s' % help_file)

mp_data = collect_data_files('mediapipe')
mp_binaries = collect_dynamic_libs('mediapipe')
# Package the OpenSSL DLLs belonging to this Python build (httpx/ssl). DLLs from
# tools such as Poppler may use the same names but are unsuitable for _ssl.
# (_ssl is a built-in module on some non-Windows Pythons and has no __file__.)
ssl_file = getattr(_ssl, '__file__', None)
ssl_binaries = [(str(path), '.') for pattern in ('libssl-*.dll', 'libcrypto-*.dll')
                for path in Path(ssl_file).parent.glob(pattern)] if ssl_file else []

# paths.model_path()/face_model_path() -> <_MEIPASS>/assets/models/*.task
app_data = [(str(item), 'assets/models') for item in sorted(models.iterdir())
            if item.is_file() and item.suffix in ('.task', '.json')]
# paths.help_file() -> <_MEIPASS>/先看这里.txt when frozen
app_data.append((str(help_file), '.'))

if options.include_qwen:
    # paths.review_model_root() -> <_MEIPASS>/assets/review-model
    has_model = any((review_model / name).is_file() for name in ('qwen3-0.6b-q4.gguf', 'Qwen3-0.6B-Q8_0.gguf'))
    if not has_model or not (review_model / 'llama-completion.exe').is_file():
        raise SystemExit('--include-qwen requires %s with a Qwen3 GGUF and llama-completion.exe '
                         '(run scripts/download_review_model.py first).' % review_model)
    app_data += [(str(item), 'assets/review-model') for item in sorted(review_model.iterdir())
                 if item.is_file() and item.name != 'llama.exe' and not item.name.endswith('.part')]

if options.standalone_name:
    notices = repo_root / 'THIRD_PARTY_NOTICES.md'
    if notices.is_file():
        app_data.append((str(notices), '.'))
    if options.notices:
        app_data.append((options.notices, 'THIRD_PARTY_LICENSES'))

a = Analysis(
    [str(packaging_root / 'entry.py')], pathex=[str(desktop_root / 'src')],
    binaries=mp_binaries + ssl_binaries,
    datas=mp_data + app_data,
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
