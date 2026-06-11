import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
APP_NAME = "PlasticAIReview"
APP_VERSION = f"v{date.today().strftime('%Y.%m.%d')}"
SCRIPT_PATH = ROOT_DIR / "plastic_tool.py"
PNG_LOGO_PATH = ROOT_DIR / "image.png"
ICO_LOGO_PATH = ROOT_DIR / "image.ico"

DIFF_EXE_CANDIDATES = [
    ROOT_DIR / "diff.exe",
    Path(r"C:\Program Files\Git\usr\bin\diff.exe"),
    Path(r"C:\Program Files (x86)\Git\usr\bin\diff.exe"),
]


def create_icon():
    if not PNG_LOGO_PATH.is_file():
        return None
    try:
        from PIL import Image
    except ImportError:
        print("Pillow not installed - skipping icon conversion. Run: pip install pillow")
        return ICO_LOGO_PATH if ICO_LOGO_PATH.is_file() else None

    with Image.open(PNG_LOGO_PATH) as img:
        img.save(
            ICO_LOGO_PATH,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )
    return ICO_LOGO_PATH


def find_diff_exe():
    for candidate in DIFF_EXE_CANDIDATES:
        if candidate.is_file():
            return candidate
    found = shutil.which("diff")
    return Path(found) if found else None


def build_app(app_name=APP_NAME):
    print(f"Building {app_name} {APP_VERSION}")

    icon_path = create_icon()
    diff_exe = find_diff_exe()

    if diff_exe:
        print(f"Bundling diff.exe from: {diff_exe}")
    else:
        print("WARNING: diff.exe not found - the app will offer Git for Windows installation at runtime.")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", app_name,
        "--add-data", f"{PNG_LOGO_PATH};.",
    ]

    if diff_exe:
        cmd += ["--add-binary", f"{diff_exe};."]

    if icon_path:
        cmd += ["--icon", str(icon_path)]

    cmd.append(str(SCRIPT_PATH))

    subprocess.run(cmd, cwd=ROOT_DIR, check=True)
    print(f"\nDone. Executable: dist\\{app_name}.exe  ({APP_VERSION})")


if __name__ == "__main__":
    build_app(sys.argv[1] if len(sys.argv) > 1 else APP_NAME)
