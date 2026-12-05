from pathlib import Path
import os
import ctypes
import tomllib
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
version = tomllib.loads((root / "backend/pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def windows_version(filename):
    if os.name != "nt":
        return None
    from PyInstaller.utils.win32.versioninfo import VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct
    numbers = tuple(int(part) for part in version.split("-", 1)[0].split(".")) + (0,)
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3F, flags=0,
                          OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
        kids=[StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "CyberAlien"), StringStruct("FileDescription", "CyColabConnect"),
            StringStruct("FileVersion", version), StringStruct("ProductName", "CyColabConnect"),
            StringStruct("ProductVersion", version), StringStruct("OriginalFilename", filename),
        ])]), VarFileInfo([VarStruct("Translation", [0x0409, 1200])])],
    )
datas = [(str(root / "frontend/dist"), "frontend/dist")]
datas += [(str(root / "backend/src/colabconnect/assets/app.ico"), "colabconnect/assets")]
datas += collect_data_files("rfc3987_syntax")
binaries = []
native = Path(os.environ.get("COLABCONNECT_CYMCP_BUNDLE", root / "build/native-install")).resolve(strict=True)
if native:
    filename = "colabconnect_mcp.dll" if os.name == "nt" else "libcolabconnect_mcp.so"
    if not (native / filename).is_file():
        raise RuntimeError("COLABCONNECT_CYMCP_BUNDLE must contain the installed application library")
    library = ctypes.CDLL(str(native / filename))
    library.cc_features.restype = ctypes.c_uint
    if not library.cc_features() & 1:
        raise RuntimeError("Release packaging requires embedded Code Mode")
    for pattern in ("*.dll", "*.so", "*.so.*", "*.dylib"):
        binaries += [(str(path), "native") for path in native.glob(pattern)]
    for path in native.rglob("*.txt"):
        datas.append((str(path), "native/licenses"))
    for path in native.rglob("*NOTICES.md"):
        datas.append((str(path), "native/licenses"))
hiddenimports = collect_submodules("keyring.backends")
for package in ("fastmcp", "mcp", "uvicorn", "colabconnect"):
    data, binary, modules = collect_all(package, filter_submodules=lambda name: not name.startswith(("mcp.cli", "fastmcp.cli", "fastmcp.utilities.tests")))
    datas += data
    binaries += binary
    hiddenimports += modules
for package in ("fastmcp", "mcp"):
    datas += copy_metadata(package, recursive=True)

a = Analysis([str(root / "scripts/standalone.py")], pathex=[str(root / "backend/src")],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=["mcp.cli", "fastmcp.cli", "fastmcp.utilities.tests", "IPython", "pytest", "ipykernel", "jupyter_server", "tkinter"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CyColabConnect",
          debug=False, strip=False, upx=False, console=os.name != "nt",
          version=windows_version("CyColabConnect.exe"),
          icon=str(root / "backend/src/colabconnect/assets/app.ico") if os.name == "nt" else None)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CyColabConnect-cli",
          debug=False, strip=False, upx=False, console=True,
          version=windows_version("CyColabConnect-cli.exe"),
          icon=str(root / "backend/src/colabconnect/assets/app.ico") if os.name == "nt" else None)
coll = COLLECT(exe, cli, a.binaries, a.datas, strip=False, upx=False, name="CyColabConnect")
