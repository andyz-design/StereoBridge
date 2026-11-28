"""Release helpers used by build-release.ps1.

    python scripts/release.py version                       print APP_VERSION from server.py
    python scripts/release.py version-info OUT.txt          write the PyInstaller version resource
    python scripts/release.py package EXE OUT_DIR           build StereoBridge-v<ver>-windows-x64.zip

Kept in Python (not PowerShell) because zip entries need UTF-8 names (Chinese launcher names) and
the third-party licence texts are read from the installed package metadata.
"""
from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging" / "windows"
# Runtime dependencies that end up inside StereoBridge.exe (aiohttp and its helpers, NumPy, SoundCard).
BUNDLED = ("aiohttp", "aiohappyeyeballs", "aiosignal", "attrs", "frozenlist", "multidict", "propcache",
           "yarl", "idna", "numpy", "SoundCard", "cffi", "pycparser", "pyinstaller")


def version() -> str:
    text = (ROOT / "server.py").read_text("utf-8")
    m = re.search(r'^APP_VERSION = "([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("APP_VERSION not found in server.py")
    return m.group(1)


def version_info(out: Path) -> None:
    parts = [int(p) for p in re.findall(r"\d+", version())[:4]]
    parts += [0] * (4 - len(parts))
    ver = version()
    out.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(parts)}, prodvers={tuple(parts)}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'StereoBridge contributors'),
      StringStruct('FileDescription', 'StereoBridge - phones and tablets as surround speakers'),
      StringStruct('FileVersion', '{ver}'),
      StringStruct('InternalName', 'StereoBridge'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'StereoBridge.exe'),
      StringStruct('ProductName', 'StereoBridge'),
      StringStruct('ProductVersion', '{ver}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", "utf-8")


def licence_files(dist_name: str) -> list[tuple[str, bytes]]:
    try:
        dist = metadata.distribution(dist_name)
    except metadata.PackageNotFoundError:
        return []
    found = []
    for f in dist.files or []:
        name = f.name.upper()
        parts = f.parts
        info = next((i for i, p in enumerate(parts) if p.endswith(".dist-info")), None)
        if info is None or not any(k in name for k in ("LICENSE", "LICENCE", "COPYING", "NOTICE")):
            continue
        rel = "/".join(parts[info + 1:])         # keep sub-paths: numpy ships several LICENSE files
        try:
            found.append((rel, Path(f.locate()).read_bytes()))
        except OSError:
            pass
    if not found and dist.metadata.get("License"):
        found.append(("LICENSE.txt", dist.metadata["License"].encode("utf-8")))
    return found


def crlf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def package(exe: Path, out_dir: Path) -> Path:
    ver = version()
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / f"StereoBridge-v{ver}-windows-x64.zip"
    top = f"StereoBridge-v{ver}"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(exe, f"{top}/StereoBridge.exe")
        for cmd in sorted(PACKAGING.glob("*.cmd")):
            z.writestr(f"{top}/{cmd.name}", crlf(cmd.read_bytes()))          # cmd.exe wants CRLF
        notes = (PACKAGING / "使用说明.txt").read_text("utf-8").replace("{VERSION}", ver)
        z.writestr(f"{top}/使用说明.txt", b"\xef\xbb\xbf" + crlf(notes.encode("utf-8")))   # BOM: Notepad
        notes_en = (PACKAGING / "README-EN.txt").read_text("utf-8").replace("{VERSION}", ver)
        z.writestr(f"{top}/README-EN.txt", b"\xef\xbb\xbf" + crlf(notes_en.encode("utf-8")))
        z.writestr(f"{top}/LICENSE.txt", crlf((ROOT / "LICENSE").read_bytes()))
        for dist in BUNDLED:
            for name, data in licence_files(dist):
                z.writestr(f"{top}/licenses/{dist}/{name}", data)
        z.writestr(f"{top}/licenses/Python/LICENSE.txt",
                   (Path(sys.base_prefix) / "LICENSE.txt").read_bytes()
                   if (Path(sys.base_prefix) / "LICENSE.txt").exists() else b"Python Software Foundation License")
    digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
    (out_dir / (zpath.name + ".sha256")).write_text(f"{digest}  {zpath.name}\n", "utf-8")
    print(f"{zpath}\nSHA-256 {digest}\nsize {zpath.stat().st_size / 1e6:.1f} MB")
    return zpath


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "version":
        print(version())
    elif cmd == "version-info":
        version_info(Path(sys.argv[2]))
    elif cmd == "package":
        package(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit(__doc__)
