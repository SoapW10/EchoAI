# test_echonet.spec — builds a console exe for EchoNet real-mode testing
# Run with: .venv\Scripts\pyinstaller test_echonet.spec --noconfirm

block_cipher = None

from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ['test_real_echonet.py'],
    pathex=[r'C:\Users\zwang12\test\Echo\EchoAI'],
    binaries=[],
    datas=(
        collect_data_files('torchvision')
        + collect_data_files('reportlab')
        + collect_data_files('pydicom')
    ),
    hiddenimports=[
        'torchvision.models.segmentation',
        'torchvision.models.video',
        'torchvision.models._utils',
        'torchvision.ops',
        'torch.nn.modules.activation',
        'torch.nn.modules.batchnorm',
        'torch.nn.modules.conv',
        'torch.nn.modules.linear',
        'torch.nn.modules.pooling',
        'torch.nn.modules.container',
        'torch.nn.functional',
        'scipy.signal',
        'scipy.special',
        'cv2',
        'PIL.Image',
        'PIL.PngImagePlugin',
        'PIL.JpegImagePlugin',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'wx', 'gi', 'pytest', 'PyQt6'],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    name='test_echonet',
    debug=False,
    strip=False,
    upx=True,
    console=True,   # console visible so we can read the output
    onefile=True,
)
