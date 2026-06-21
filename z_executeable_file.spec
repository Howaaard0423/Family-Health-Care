# -*- mode: python ; coding: utf-8 -*-

# 家庭病历档案 PyInstaller spec 文件

a = Analysis(
    ['main.py',
     'archive_manager.py',
     'backup_manager.py',
     'batch_import_dialog.py',
     'blood_pressure_widget.py',
     'blood_glucose_widget.py',
     'config.py',
     'dicom_handler.py',
     'file_detail_widget.py',
     'file_info_utils.py',
     'file_type_classifier.py',
     'fullscreen_preview.py',
     'hotkey_dialog.py',
     'hotkey_manager.py',
     'ocr_processor.py',
     'password_dialog.py',
     'series_preview_widget.py',
     'statistics_dialog.py',
     'theme_manager.py',
     'timeline_widget.py',
     'visit_detail_widget.py'
    ],
    pathex=[],
    binaries=[],
    datas=[
        ('Artboard 21.ico', '.'),
        ('loading.gif', '.'),
        ('AlibabaHealthFont2.0CN-85B.ttf', '.')
    ],
    hiddenimports=[
        'pytesseract',
        'pydicom',
        'PIL',
        'pyzipper',
        'numpy'
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'xmlrpc'
    ],
    noarchive=False,
    optimize=2
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Family_Health_Care_v1.0',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='FHC_1.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None
)