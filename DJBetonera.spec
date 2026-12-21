# -*- mode: python ; coding: utf-8 -*-
# Compilación: pyinstaller DJBetonera.spec  (ver .github/workflows/compilar-windows.yml)
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for paquete in ("audio_separator", "yt_dlp_ejs", "librosa", "onnxruntime", "diffq", "julius", "resampy",
                "torchvision", "onnx2torch", "pedalboard", "sounddevice"):
    d, b, h = collect_all(paquete)
    datas += d; binaries += b; hiddenimports += h
hiddenimports += collect_submodules("yt_dlp")
hiddenimports += ["djbetonera.separador", "djbetonera.diagnostico", "djbetonera.mezclador",
                  "djbetonera.analisis", "djbetonera.tareas", "djbetonera.editor.motor",
                  "djbetonera.editor.servidor", "djbetonera.editor.trabajos", "djbetonera.editor.preparacion",
                  "djbetonera.listas",
                  "PySide6.QtMultimedia", "_sounddevice_data"]

# Binarios y modelos incluidos (los descarga el flujo de compilación)
datas += [("bin", "bin"), ("modelos", "modelos"), ("recursos", "recursos"), ("efectos", "efectos")]

a = Analysis(
    ["scripts/DJBetonera.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "matplotlib", "tkinter", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="DJBetonera",
    icon="recursos/icono.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="DJBetonera")
