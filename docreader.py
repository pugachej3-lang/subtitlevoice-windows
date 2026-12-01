"""Чтение документов (PDF, Word, Excel, PowerPoint, TXT) вслух с подсветкой читаемого предложения."""
import re
import threading
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import translate as tr
from config import log

EXTS = (".pdf", ".docx", ".xlsx", ".xlsm", ".pptx", ".txt", ".md", ".epub", ".fb2", ".zip", ".rtf", ".html", ".htm", ".odt", ".ods", ".odp", ".djvu", ".djv")
MAX_ROWS = 5000
MAX_SENT = 400

import html as _html
import os
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser

_BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "title", "text:p", "text:h", "table:table-row"}


class _Strip(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        if tag in _BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip - 1)
        if tag in _BLOCK:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def _clean(t):
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    return "\n".join(l.strip() for l in t.split("\n") if l.strip())


def html_to_text(raw):
    if isinstance(raw, bytes):
        m = re.search(rb"charset=[\"']?([\w-]+)", raw[:2000])
        enc = m.group(1).decode() if m else "utf-8"
        try:
            raw = raw.decode(enc)
        except Exception:
            raw = raw.decode("utf-8", "replace")
    p = _Strip()
    p.feed(raw)
    return _clean("".join(p.out))


def _xml_text(raw):
    """Текст из XML (fb2, odf): абзацы - по концам тегов."""
    if isinstance(raw, bytes):
        m = re.match(rb"\s*<\?xml[^>]*encoding=[\"']([\w-]+)", raw)
        try:
            raw = raw.decode(m.group(1).decode() if m else "utf-8")
        except Exception:
            raw = raw.decode("utf-8", "replace")
    raw = re.sub(r"<binary[^>]*>.*?</binary>", "", raw, flags=re.S)       # картинки fb2 в base64
    raw = re.sub(r"</(p|title|subtitle|v|text:p|text:h|table:table-row|stanza|section|cite|epigraph)>", "\n", raw)
    raw = re.sub(r"<(empty-line|text:line-break)\s*/>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    return _clean(_html.unescape(raw))


def _rtf_text(raw):
    t = raw.decode("latin-1") if isinstance(raw, bytes) else raw
    m = re.search(r"\\ansicpg(\d+)", t)
    cp = "cp" + m.group(1) if m else "cp1251"
    for grp in ("fonttbl", "colortbl", "stylesheet", "info"):          # служебные группы целиком
        while True:
            i = t.find("{\\" + grp)
            if i < 0:
                break
            depth, j = 0, i
            while j < len(t):
                depth += (t[j] == "{") - (t[j] == "}")
                j += 1
                if depth == 0:
                    break
            t = t[:i] + t[j:]
    def hx(m):
        try:
            return bytes([int(m.group(1), 16)]).decode(cp)
        except Exception:
            return "?"
    t = re.sub(r"\\'([0-9a-fA-F]{2})", hx, t)
    t = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), t)
    t = re.sub(r"\\(par|line|row)\b ?", "\n", t)
    t = re.sub(r"\{\\\*[^{}]*\}", "", t)
    t = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", t)
    t = re.sub(r"[{}]", "", t)
    return _clean(t)


def _find_djvutxt():
    p = shutil.which("djvutxt")
    if p:
        return p
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "") + r"\Programs"):
        for d in ("DjVuLibre", "DjVuLibre-3.5"):
            c = os.path.join(base, d, "djvutxt.exe")
            if base and os.path.exists(c):
                return c
    return None


def _djvu(path):
    exe = _find_djvutxt()
    if not exe:
        raise RuntimeError("Для DjVu нужна бесплатная программа DjVuLibre.\nУстановите её командой в командной строке:\nwinget install DjVuLibre.DjVuLibre\nи откройте файл снова.")
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run([exe, str(path), "-"], capture_output=True, creationflags=flags, timeout=300)
    txt = r.stdout.decode("utf-8", "replace")
    pages = [t.strip() for t in txt.split("\x0c")]
    out = [(f"Страница {i}", re.sub(r"[ \t]*\n[ \t]*", "\n", t)) for i, t in enumerate(pages, 1) if t]
    if not out:
        raise RuntimeError("В DjVu-файле нет текстового слоя (это скан-картинки). Распознавание сканов не поддерживается.")
    return out


def _read_text_file(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1251", "utf-16"):
        try:
            return raw.decode(enc)
        except Exception:
            pass
    return raw.decode("utf-8", "replace")


def extract(path):
    """Возвращает список блоков (заголовок, текст). Заголовок - 'Страница 3', 'Слайд 2' и т.п. (читается вслух не будет)."""
    ext = Path(path).suffix.lower()
    blocks = []
    if ext == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(path))
        if r.is_encrypted:
            try:
                r.decrypt("")
            except Exception:
                raise RuntimeError("PDF защищён паролем")
        for i, page in enumerate(r.pages, 1):
            t = (page.extract_text() or "").strip()
            if t:
                blocks.append((f"Страница {i}", t))
    elif ext == ".docx":
        import docx
        d = docx.Document(str(path))
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        parts = []
        for el in d.element.body.iterchildren():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "p":
                t = Paragraph(el, d).text.strip()
                if t:
                    parts.append(t)
            elif tag == "tbl":
                for row in Table(el, d).rows:
                    cells = []
                    for c in row.cells:
                        ct = c.text.strip()
                        if ct and (not cells or cells[-1] != ct):
                            cells.append(ct)
                    if cells:
                        parts.append(". ".join(cells))
        if parts:
            blocks.append(("", "\n".join(parts)))
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        for ws in wb.worksheets:
            lines = []
            for n, row in enumerate(ws.iter_rows(values_only=True), 1):
                if n > MAX_ROWS:
                    lines.append("(остальные строки пропущены)")
                    break
                vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if vals:
                    lines.append(f"Строка {n}: " + ", ".join(vals) + ".")
            if lines:
                blocks.append((f"Лист {ws.title}", "\n".join(lines)))
        wb.close()
    elif ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(str(path))

        def shape_texts(shapes, out):
            for sh in shapes:
                try:
                    if sh.shape_type == 6:            # группа
                        shape_texts(sh.shapes, out)
                        continue
                    if getattr(sh, "has_table", False) and sh.has_table:
                        for row in sh.table.rows:
                            cells = [c.text.strip() for c in row.cells if c.text.strip()]
                            if cells:
                                out.append(". ".join(cells))
                    elif sh.has_text_frame:
                        for p in sh.text_frame.paragraphs:
                            t = "".join(r.text for r in p.runs).strip() or p.text.strip()
                            if t:
                                out.append(t)
                except Exception:
                    continue

        for i, slide in enumerate(prs.slides, 1):
            out = []
            shape_texts(slide.shapes, out)
            try:
                if slide.has_notes_slide:
                    nt = slide.notes_slide.notes_text_frame.text.strip()
                    if nt:
                        out.append("Заметки: " + nt)
            except Exception:
                pass
            if out:
                blocks.append((f"Слайд {i}", "\n".join(out)))
    elif ext in (".djvu", ".djv"):
        blocks = _djvu(path)
    elif ext == ".epub":
        z = zipfile.ZipFile(str(path))
        names = z.namelist()
        order = []
        try:
            opf = next(n for n in names if n.lower().endswith(".opf"))
            base = opf.rpartition("/")[0]
            x = z.read(opf).decode("utf-8", "replace")
            man = dict(re.findall(r'<(?:\w+:)?item[^>]*?id="([^"]+)"[^>]*?href="([^"]+)"', x))
            man.update({a: b for b, a in re.findall(r'<(?:\w+:)?item[^>]*?href="([^"]+)"[^>]*?id="([^"]+)"', x)})
            from urllib.parse import unquote
            for idref in re.findall(r'<(?:\w+:)?itemref[^>]*?idref="([^"]+)"', x):
                if idref in man:
                    order.append((base + "/" if base else "") + unquote(man[idref]))
        except Exception:
            pass
        if not order:
            order = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
        for i, n in enumerate(order, 1):
            try:
                t = html_to_text(z.read(n))
            except Exception:
                continue
            if t:
                blocks.append((f"Часть {i}", t))
    elif ext in (".fb2", ".zip"):
        if ext == ".zip":
            z = zipfile.ZipFile(str(path))
            fn = next((n for n in z.namelist() if n.lower().endswith(".fb2")), None)
            if not fn:
                raise RuntimeError("В ZIP-архиве нет файла .fb2")
            raw = z.read(fn)
        else:
            raw = Path(path).read_bytes()
        t = _xml_text(raw)
        if t:
            blocks.append(("", t))
    elif ext in (".odt", ".ods", ".odp"):
        t = _xml_text(zipfile.ZipFile(str(path)).read("content.xml"))
        if t:
            blocks.append(("", t))
    elif ext == ".rtf":
        t = _rtf_text(Path(path).read_bytes())
        if t:
            blocks.append(("", t))
    elif ext in (".html", ".htm"):
        t = html_to_text(Path(path).read_bytes())
        if t:
            blocks.append(("", t))
    elif ext in (".txt", ".md"):
        t = _read_text_file(path).strip()
        if t:
            blocks.append(("", t))
    else:
        raise RuntimeError("Неподдерживаемый формат: " + ext + "\nПоддерживаются: PDF, DOCX, XLSX, PPTX, EPUB, FB2 (и .fb2.zip), RTF, HTML, ODT/ODS/ODP, DjVu, TXT.\nСтарые .doc/.xls/.ppt и MOBI сохраните в другом формате (например, EPUB).")
    return blocks


_SPLIT = re.compile(r"(?<=[.!?…])[\"'»)\]]*\s+|\n+")


def split_sentences(text):
    """Список (начало, конец) предложений в text."""
    spans = []
    pos = 0
    for m in _SPLIT.finditer(text):
        spans.append((pos, m.start() + len(m.group(0).rstrip())))
        pos = m.end()
    spans.append((pos, len(text)))
    out = []
    for a, b in spans:
        while b - a > MAX_SENT:                       # слишком длинные режем по пробелу
            cut = text.rfind(" ", a, a + MAX_SENT)
            if cut <= a:
                cut = a + MAX_SENT
            out.append((a, cut))
            a = cut + 1
        if text[a:b].strip() and re.search(r"\w", text[a:b]):
            out.append((a, b))
    return out


class DocWindow:
    AHEAD = 3

    def __init__(self, app):
        self.app = app
        self.sp = app.speaker
        self.sents = []           # (start, end, озвучиваемый текст)
        self.idx = 0
        self.fed = 0
        self.gen = 0
        self.playing = False
        self.paused = False
        self.doc_lang = None
        self.size = 13
        self.win = tk.Toplevel(app.root)
        self.win.title("Чтение документа")
        self.win.geometry("820x640")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        bar = ttk.Frame(self.win)
        bar.pack(fill="x", padx=8, pady=6)
        ttk.Button(bar, text="📂 Открыть…", command=self.open_file).pack(side="left")
        ttk.Button(bar, text="⏮", width=3, command=lambda: self.jump(-1)).pack(side="left", padx=(10, 0))
        self.play_btn = ttk.Button(bar, text="▶ Читать", command=self.toggle)
        self.play_btn.pack(side="left", padx=2)
        ttk.Button(bar, text="⏭", width=3, command=lambda: self.jump(1)).pack(side="left")
        ttk.Button(bar, text="■ Стоп", command=self.stop).pack(side="left", padx=2)
        ttk.Button(bar, text="A−", width=3, command=lambda: self.font(-1)).pack(side="right")
        ttk.Button(bar, text="A+", width=3, command=lambda: self.font(1)).pack(side="right", padx=2)
        bar2 = ttk.Frame(self.win)
        bar2.pack(fill="x", padx=8)
        ttk.Label(bar2, text="Язык чтения:").pack(side="left")
        self.mode = tk.StringVar(value="Как в документе")
        self.mode_cb = ttk.Combobox(bar2, textvariable=self.mode, state="readonly", width=34,
                                    values=["Как в документе", "Переводить на язык озвучки"])
        self.mode_cb.pack(side="left", padx=6)
        self.mode_cb.bind("<<ComboboxSelected>>", lambda e: self.restart_here())
        self.info = tk.StringVar(value="Откройте файл: PDF, Word, Excel, PowerPoint, книгу (EPUB, FB2, DjVu) или TXT. Двойной щелчок по тексту - читать с этого места.")
        ttk.Label(self.win, textvariable=self.info, wraplength=790, justify="left").pack(fill="x", padx=8, pady=4)
        fr = ttk.Frame(self.win)
        fr.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.text = tk.Text(fr, wrap="word", font=("Segoe UI", self.size), padx=10, pady=8, spacing3=4)
        sb = ttk.Scrollbar(fr, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("cur", background="#ffe14d", foreground="#000000")
        self.text.tag_configure("head", foreground="#777777", font=("Segoe UI", self.size - 2, "bold"))
        self.text.bind("<Double-Button-1>", self.on_dbl)
        self.text.bind("<Key>", lambda e: "break" if e.state & 4 == 0 and e.keysym not in ("Up", "Down", "Prior", "Next") else None)
        self.sp.on_start = self._on_start
        self.sp.on_end = self._on_end

    # ---- загрузка ----
    def open_file(self, path=None):
        if not path:
            path = filedialog.askopenfilename(parent=self.win, title="Выберите документ",
                filetypes=[("Документы и книги", "*.pdf *.docx *.xlsx *.xlsm *.pptx *.epub *.fb2 *.zip *.rtf *.html *.htm *.odt *.ods *.odp *.djvu *.djv *.txt *.md"), ("Все файлы", "*.*")])
        if not path:
            return
        self.stop()
        self.info.set("Загрузка файла: " + Path(path).name + " …")

        def work():
            try:
                blocks = extract(path)
                err = None
            except Exception as e:
                blocks, err = None, str(e)
                log(f"Чтение документа: {e}")
            self.app.ui_q.put(lambda: self._loaded(path, blocks, err))
        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, path, blocks, err):
        if not self.win.winfo_exists():
            return
        if err or not blocks:
            self.info.set("Не удалось прочитать текст из файла.")
            messagebox.showwarning("Чтение документа", err or "В файле не найден текст.\nЕсли это скан (картинки) - распознавание сканов не поддерживается.", parent=self.win)
            return
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.sents = []
        full = ""
        for head, body in blocks:
            if head:
                s = len(full)
                full += head + "\n"
                self.text.insert("end", head + "\n", "head")
            base = len(full)
            full += body + "\n\n"
            self.text.insert("end", body + "\n\n")
            for a, b in split_sentences(body):
                self.sents.append((base + a, base + b, body[a:b].strip()))
        self.idx = 0
        sample = " ".join(s[2] for s in self.sents[:40])[:2000]
        self.doc_lang, _ = tr.detect(sample)
        nm = tr.LANGS.get(self.doc_lang, {}).get("name", "не определён") if self.doc_lang else "не определён"
        self.info.set(f"{Path(path).name} — предложений: {len(self.sents)}. Язык документа: {nm}.")
        self.text.see("1.0")
        self.text.focus_set()

    # ---- чтение ----
    def _tr_args(self):
        """(lang для голоса, translate)"""
        tgt = self.app.target_lang()
        if self.mode.get().startswith("Перев") and self.doc_lang and self.doc_lang != tgt:
            return tgt, (self.doc_lang, tgt)
        return (self.doc_lang or None), None

    def toggle(self):
        if not self.sents:
            self.open_file()
            return
        if self.playing and not self.paused:
            self.paused = True
            self.sp.pause()
            self.play_btn.configure(text="▶ Продолжить")
        elif self.playing and self.paused:
            self.paused = False
            self.sp.resume()
            self.play_btn.configure(text="⏸ Пауза")
        else:
            self.start(self.idx)

    def start(self, i):
        if not self.sents:
            return
        self.sp.stop()
        self.gen += 1
        self.idx = max(0, min(i, len(self.sents) - 1))
        self.fed = self.idx
        self.playing, self.paused = True, False
        self.play_btn.configure(text="⏸ Пауза")
        self._show(self.idx)
        self._feed()

    def restart_here(self):
        if self.playing:
            self.start(self.idx)

    def _feed(self):
        lang, trans = self._tr_args()
        while self.playing and self.fed < len(self.sents) and self.fed - self.idx < self.AHEAD:
            self.sp.say(self.sents[self.fed][2], lang, tag=(self.gen, self.fed), translate=trans)
            self.fed += 1

    def stop(self):
        self.gen += 1
        self.playing = self.paused = False
        try:
            self.sp.stop()
        except Exception:
            pass
        try:
            self.play_btn.configure(text="▶ Читать")
        except Exception:
            pass

    def jump(self, d):
        if not self.sents:
            return
        i = max(0, min(self.idx + d, len(self.sents) - 1))
        if self.playing:
            self.start(i)
        else:
            self.idx = i
            self._show(i)

    def on_dbl(self, e):
        if not self.sents:
            return
        off = len(self.text.get("1.0", self.text.index(f"@{e.x},{e.y}")))
        for i, (a, b, _) in enumerate(self.sents):
            if off <= b:
                self.win.after(10, lambda i=i: self.start(i))
                return

    def _show(self, i):
        self.text.tag_remove("cur", "1.0", "end")
        a, b, _ = self.sents[i]
        self.text.tag_add("cur", f"1.0+{a}c", f"1.0+{b}c")
        self.text.see(f"1.0+{a}c")

    # вызываются из потока воспроизведения
    def _on_start(self, tag):
        self.app.ui_q.put(lambda: self._ui_start(tag))

    def _on_end(self, tag):
        self.app.ui_q.put(lambda: self._ui_end(tag))

    def _ui_start(self, tag):
        if not self.playing or tag[0] != self.gen or not self.win.winfo_exists():
            return
        self.idx = tag[1]
        self._show(self.idx)

    def _ui_end(self, tag):
        if not self.playing or tag[0] != self.gen or not self.win.winfo_exists():
            return
        self.idx = tag[1] + 1
        if self.idx >= len(self.sents):
            self.idx = 0
            self.stop()
            self.info.set("Чтение закончено.")
            return
        self._feed()

    def font(self, d):
        self.size = max(8, min(36, self.size + d))
        self.text.configure(font=("Segoe UI", self.size))
        self.text.tag_configure("head", font=("Segoe UI", self.size - 2, "bold"))

    def close(self):
        self.stop()
        self.sp.on_start = self.sp.on_end = None
        self.app.doc_win = None
        self.win.destroy()
