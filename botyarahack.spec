# PyInstaller one-file build. Source assets are copied beside the frozen
# Python modules inside the executable's extraction directory.
from pathlib import Path

ROOT = Path(SPECPATH).resolve()

analysis = Analysis(
    [str(ROOT / 'run.py')],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / 'assets' / 'fonts'), 'assets/fonts'),
        (str(ROOT / 'assets' / 'icons'), 'assets/icons'),
        (str(ROOT / 'legacy' / 'hacker-app.py'), 'legacy'),
    ],
    hiddenimports=[
        'pygame',
        'tkinter',
        'tkinter.ttk',
        'tkinter.scrolledtext',
        'tkinter.messagebox',
        'tkinter.filedialog',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name='botyarahack',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
