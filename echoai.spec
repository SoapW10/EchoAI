# echoai.spec  —  PyInstaller build spec for EchoAI Review Workstation
# Run with:  .venv\Scripts\pyinstaller echoai.spec

import sys
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# ---------------------------------------------------------------------------
# Collect data files for libraries that need them at runtime
# ---------------------------------------------------------------------------

# torchvision ships C-extension DLLs and some data files
torchvision_datas = collect_data_files('torchvision')

# reportlab ships font metrics and graphics data
reportlab_datas = collect_data_files('reportlab')

# pydicom ships data dictionaries (DICOM tags)
pydicom_datas = collect_data_files('pydicom')

# pyqtgraph ships UI definitions, icons, colour maps
pyqtgraph_datas = collect_data_files('pyqtgraph')

# ---------------------------------------------------------------------------
# Hidden imports — modules that PyInstaller's static analysis misses because
# they are imported dynamically (via importlib, __import__, or deferred imports)
# ---------------------------------------------------------------------------
hidden_imports = [
    # torchvision model internals loaded dynamically
    'torchvision.models.segmentation',
    'torchvision.models.video',
    'torchvision.models._utils',
    'torchvision.ops',
    # torch internals
    'torch.nn.modules.activation',
    'torch.nn.modules.batchnorm',
    'torch.nn.modules.conv',
    'torch.nn.modules.linear',
    'torch.nn.modules.pooling',
    'torch.nn.modules.container',
    'torch.nn.functional',
    'torch.jit',
    'torch.optim',
    'torch.utils',
    'torch.utils.data',
    # SQLAlchemy dialect for SQLite
    'sqlalchemy.dialects.sqlite',
    'sqlalchemy.pool',
    # scipy signal processing
    'scipy.signal',
    'scipy.special',
    # OpenCV (cv2) — imported by video_service
    'cv2',
    # Pillow image formats
    'PIL.Image',
    'PIL.PngImagePlugin',
    'PIL.JpegImagePlugin',
    # reportlab internals
    'reportlab.graphics',
    'reportlab.pdfbase.ttfonts',
    'reportlab.pdfbase.pdfmetrics',
    # PyQt6 plugins
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtMultimedia',
    'PyQt6.QtSvg',
    'PyQt6.QtSvgWidgets',
    'PyQt6.sip',
    # pydicom
    'pydicom.encoders',
    'pydicom.data',
    # pkg_resources — py2_warn was removed in modern setuptools, omit it
]

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
a = Analysis(
    ['main.py'],
    pathex=[r'C:\Users\zwang12\test\Echo\EchoAI'],
    binaries=[],
    datas=(
        torchvision_datas
        + reportlab_datas
        + pydicom_datas
        + pyqtgraph_datas
        + [('weights', 'weights')]   # bundle default model weights
    ),
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # NOTE: do NOT exclude torch.cuda — torch imports it internally at
        # startup even on CPU-only builds (is_available() just returns False).
        # Excluding it breaks the import chain inside the frozen exe.
        # Unused GUI frameworks only:
        'tkinter',
        'wx',
        'gi',
        'pytest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# ---------------------------------------------------------------------------
# PYZ archive
# ---------------------------------------------------------------------------
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# ---------------------------------------------------------------------------
# EXE
# ---------------------------------------------------------------------------
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,   # onedir mode: binaries go into the dist folder
    name='EchoAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,           # no console window for end users
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,               # set to an .ico path here if you have one
)

# ---------------------------------------------------------------------------
# COLLECT — assemble the distribution directory
# ---------------------------------------------------------------------------
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EchoAI',
)
