"""Creates assets/computer-mcp.ico and a desktop shortcut that opens the control panel.
python tools/make_shortcut.py
"""
import sys
from pathlib import Path

import comtypes.client
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "assets" / "computer-mcp.ico"


def make_icon() -> None:
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, size - 8, size - 8), fill="#F2C230", outline="#1F2A33", width=14)
    d.ellipse((58, 58, size - 58, size - 58), fill="#C8261D", outline="#8E1A14", width=8)
    ICON.parent.mkdir(exist_ok=True)
    img.save(ICON, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def make_shortcut() -> Path:
    shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
    desktop = Path(shell.SpecialFolders("Desktop"))
    lnk = desktop / "computer-mcp.lnk"
    sc = shell.CreateShortcut(str(lnk))
    sc.TargetPath = str(ROOT / ".venv" / "Scripts" / "pythonw.exe")
    sc.Arguments = "-m computer_mcp.panel"
    sc.WorkingDirectory = str(ROOT)
    sc.IconLocation = f"{ICON},0"
    sc.Description = "Пульт агента computer-mcp: стоп, пауза, просмотр скрытых окон"
    sc.Save()
    return lnk


if __name__ == "__main__":
    make_icon()
    print(make_shortcut())
    sys.exit(0)
