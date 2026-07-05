# -*- mode: python ; coding: utf-8 -*-

import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

rapidocr_datas = collect_data_files('rapidocr')
onnxruntime_datas = collect_data_files('onnxruntime')
resource_datas = [
    (name, '.')
    for name in ('app_icon.ico', 'translate_icon.svg')
    if os.path.exists(name)
]
icon_file = ['app_icon.ico'] if os.path.exists('app_icon.ico') else None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=collect_dynamic_libs('onnxruntime'),
    datas=resource_datas + rapidocr_datas + onnxruntime_datas,
    hiddenimports=[
        'mss',
        'numpy',
        'PIL.Image',
        'PIL.ImageTk',
        'rapidocr',
        'onnxruntime',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'ttkthemes',
        'tensorflow',
        'tensorflow-plugins',
        'keras',
        'torch',
        'torchvision',
        'torchaudio',
        'transformers',
        'paddle',
        'paddleocr',
        'openvino',
        'tensorrt',
        'cuda',
        'onnx',
        'IPython',
        'jedi',
        'notebook',
        'matplotlib',
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='main',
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
    icon=icon_file,
)