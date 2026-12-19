"""CI: реальный перевод es->ru через Argos с разными способами деления на предложения (диагностика и регрессия)."""
import sys as _s
_s.stdout.reconfigure(encoding="utf-8", errors="replace")
import sys
import traceback

sys.path.insert(0, ".")
import translate as _tr
_tr.patch_torch()
import argostranslate.package as p
import argostranslate.settings as s
import argostranslate.translate as t

print("argos settings chunk_type =", getattr(s, "chunk_type", "n/a"))
try:
    print("ChunkType members:", [m.name for m in s.ChunkType])
except Exception as e:
    print("no ChunkType:", e)

p.update_package_index()
av = p.get_available_packages()
for a, b in (("es", "en"), ("en", "ru")):
    pk = next(x for x in av if x.from_code == a and x.to_code == b)
    p.install_from_path(pk.download())
    print("installed", a, b)

TEXT = "Pues sí, mira allí, ese teatro tiene una fachada muy bonita."
res = {}
modes = []
try:
    modes = [m for m in s.ChunkType]
except Exception:
    pass
for m in modes or [None]:
    if m is not None:
        s.chunk_type = m
    try:
        out = t.translate(TEXT, "es", "ru")
        res[getattr(m, "name", "default")] = out
        print("OK  ", getattr(m, "name", "default"), "->", out)
    except BaseException as e:
        res[getattr(m, "name", "default")] = None
        print("FAIL", getattr(m, "name", "default"), type(e).__name__, str(e)[:200].replace("\n", " "))
print("RESULT", res)
ok = any(v for v in res.values())
print("ANY_OK", ok)
sys.exit(0 if ok else 1)
