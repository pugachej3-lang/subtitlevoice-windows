"""Встроенное распознавание текста Tesseract: работает офлайн для языков, которых нет в распознавании Windows
(например, испанский). Папка tesseract (tesseract.exe + tessdata) кладётся в программу при сборке."""
import csv
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TESS = {"en": "eng", "es": "spa", "ru": "rus", "uk": "ukr", "de": "deu", "fr": "fra", "it": "ita", "pt": "por",
        "pl": "pol", "nl": "nld", "tr": "tur", "cs": "ces", "ca": "cat", "ro": "ron", "sv": "swe", "fi": "fin",
        "hu": "hun", "bg": "bul", "el": "ell", "hr": "hrv"}
LAST = {"rc": None, "err": "", "out": ""}
MIN_CONF = 35          # слова с меньшей уверенностью считаем мусором


def _dir():
    for base in (Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "_MEIPASS", None) else None,
                 Path(sys.executable).parent, Path(__file__).resolve().parent):
        if base is None:
            continue
        for sub in (base / "tesseract", base / "_internal" / "tesseract"):
            if (sub / "tesseract.exe").exists():
                return sub
    return None


def available(code):
    d = _dir()
    lang = TESS.get(code)
    return bool(d and lang and (d / "tessdata" / f"{lang}.traineddata").exists())


class TessEngine:
    def __init__(self, code):
        self.code = code
        self.dir = _dir()
        self.lang = TESS[code]

    def recognize(self, img):
        """img: PIL-картинка (после подготовки). Возвращает (текст, рамка (x, y, w, h) или None)."""
        fd, path = tempfile.mkstemp(prefix="subvoice_ocr_", suffix=".png")
        os.close(fd)
        try:
            img.convert("L").save(path)
            psm = "3" if img.height > 900 else "6"
            cmd = [str(self.dir / "tesseract.exe"), path, "stdout", "-l", self.lang, "--tessdata-dir",
                   str(self.dir / "tessdata"), "--psm", psm, "-c", "tessedit_create_tsv=1"]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            r = subprocess.run(cmd, capture_output=True, creationflags=flags, timeout=25)
            out = r.stdout.decode("utf-8", errors="replace")
            LAST.update(rc=r.returncode, err=r.stderr.decode("utf-8", errors="replace")[:300], out=out[:300])
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        lines, order = {}, []
        x0 = y0 = 10 ** 9
        x1 = y1 = -1
        for row in csv.reader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) < 12 or row[0] == "level" or row[0] != "5":
                continue
            try:
                conf = float(row[10])
                x, y, w, h = (int(row[i]) for i in (6, 7, 8, 9))
            except ValueError:
                continue
            word = row[11].strip()
            if not word or conf < MIN_CONF:
                continue
            key = (row[2], row[3], row[4])
            if key not in lines:
                lines[key] = []
                order.append(key)
            lines[key].append(word)
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + w), max(y1, y + h)
        text = "\n".join(" ".join(lines[k]) for k in order)
        return text, ((x0, y0, x1 - x0, y1 - y0) if x1 >= 0 else None)
