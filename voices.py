"""Каталоги голосов: Piper (офлайн, любые языки), Edge (онлайн), голоса Windows. Скачивание голосов Piper."""
import asyncio
import json
import threading
import time
import urllib.request

from config import DATA_DIR, VOICES_DIR, log
from translate import LANGS

PIPER_INDEX_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"
PIPER_FILES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
PIPER_CACHE = DATA_DIR / "piper_voices.json"
EDGE_CACHE = DATA_DIR / "edge_voices.json"
CACHE_DAYS = 7

# запасной каталог, пока список с сервера не загружен
FALLBACK_PIPER = {
    "ru_RU-denis-medium": {"family": "ru", "name": "denis", "quality": "medium", "size": 63201294},
    "ru_RU-ruslan-medium": {"family": "ru", "name": "ruslan", "quality": "medium", "size": 63201294},
    "ru_RU-dmitri-medium": {"family": "ru", "name": "dmitri", "quality": "medium", "size": 63201294},
    "ru_RU-irina-medium": {"family": "ru", "name": "irina", "quality": "medium", "size": 63201294},
}
MALE_HINT = {"denis", "ruslan", "dmitri", "ryan", "joe", "john", "danny", "bryce", "norman", "alan", "arctic",
             "thorsten", "karlsson", "davefx", "carlfm", "faber", "edresson", "darkman", "riccardo", "tom", "gilles",
             "dfki", "fettah", "fahrettin", "jirka", "rdh", "talesh"}
FEMALE_HINT = {"irina", "anna", "amy", "kathleen", "lessac", "libritts", "ljspeech", "eva_k", "kerstin", "siwis",
               "upmc", "mls", "gwryw", "paola", "lili", "mari", "gosia", "darkman_f", "jenny", "alba", "cori"}
RU_FEATURED = ["irina", "denis", "dmitri", "ruslan"]          # русские нейроголоса: показываются первыми
RU_NAMES = {"irina": "Ирина", "denis": "Денис", "dmitri": "Дмитрий", "ruslan": "Руслан"}
_lock = threading.Lock()
_piper = None
_edge = None


def _fresh(path):
    try:
        return path.exists() and (time.time() - path.stat().st_mtime) < CACHE_DAYS * 86400
    except Exception:
        return False


# ---------------------------------------------------------------- Piper
def _parse_piper(raw):
    out = {}
    for key, v in raw.items():
        try:
            if int(v.get("num_speakers", 1)) != 1:       # многоголосые модели пропускаем
                continue
            lang = v.get("language")
            code = lang.get("code") if isinstance(lang, dict) else lang
            family = (lang.get("family") if isinstance(lang, dict) else None) or str(code).split("_")[0]
            size = 0
            for fname, meta in (v.get("files") or {}).items():
                if fname.endswith(".onnx"):
                    size = int(meta.get("size_bytes", 0))
            out[key] = {"family": family.lower(), "name": v.get("name", key), "quality": v.get("quality", ""),
                        "size": size}
        except Exception:
            continue
    return out or None


def piper_catalog():
    """Каталог голосов Piper: {ключ: {family, name, quality, size}}."""
    global _piper
    with _lock:
        if _piper is None:
            try:
                _piper = _parse_piper(json.loads(PIPER_CACHE.read_text(encoding="utf-8"))) if PIPER_CACHE.exists() else None
            except Exception:
                _piper = None
            if _piper is None:
                _piper = dict(FALLBACK_PIPER)
            for k, v in FALLBACK_PIPER.items():          # четыре русских голоса есть всегда
                _piper.setdefault(k, v)
        return _piper


def refresh_piper_catalog(force=False):
    """Загружает актуальный список голосов Piper с сервера. Возвращает True, если список обновлён."""
    global _piper
    if not force and _fresh(PIPER_CACHE):
        return False
    try:
        req = urllib.request.Request(PIPER_INDEX_URL, headers={"User-Agent": "SubtitleVoice/1.2"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        parsed = _parse_piper(json.loads(data.decode("utf-8")))
        if not parsed:
            return False
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        PIPER_CACHE.write_bytes(data)
        with _lock:
            _piper = parsed
        return True
    except Exception as e:
        log(f"Список голосов Piper не обновлён: {e}")
        return False


def piper_voices_for(lang):
    """Голоса Piper для языка из каталога, мужские (по имени) выше, затем по качеству."""
    fam = {"nb": "no"}.get(lang, lang)
    q = {"high": 0, "medium": 1, "low": 2, "x_low": 3}
    items = [(k, v) for k, v in piper_catalog().items() if v["family"] == fam]
    if lang == "ru":
        feat = {n: i for i, n in enumerate(RU_FEATURED)}
        items.sort(key=lambda kv: (feat.get(kv[1]["name"].lower(), 99), q.get(kv[1]["quality"], 4), kv[1]["name"]))
        return items
    items.sort(key=lambda kv: (kv[1]["name"].lower() not in MALE_HINT, q.get(kv[1]["quality"], 4), kv[1]["name"]))
    return items


def piper_paths(key):
    lang_region, rest = key.split("-", 1)
    name, quality = rest.rsplit("-", 1)
    family = lang_region.split("_")[0]
    rel = f"{family}/{lang_region}/{name}/{quality}/{key}"
    return rel + ".onnx", rel + ".onnx.json"


def piper_local(key):
    return VOICES_DIR / f"{key}.onnx", VOICES_DIR / f"{key}.onnx.json"


def piper_available(key):
    try:
        model, conf = piper_local(key)
        return model.exists() and conf.exists() and model.stat().st_size > 500_000
    except Exception:
        return False


def download_piper_voice(key, progress=None):
    """Скачивает голос Piper в папку голосов. progress(0..100)."""
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    onnx_rel, json_rel = piper_paths(key)
    for rel, big in ((json_rel, False), (onnx_rel, True)):
        dest = VOICES_DIR / rel.rsplit("/", 1)[-1]
        tmp = dest.with_name(dest.name + ".part")
        req = urllib.request.Request(PIPER_FILES_URL + rel, headers={"User-Agent": "SubtitleVoice/1.2"})
        with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress and big and total:
                    progress(int(done * 100 / total))
        tmp.replace(dest)
    if progress:
        progress(100)


def piper_label(key, info=None):
    """Например: «Ирина — женский (нейросеть, офлайн)  ✓ скачан»."""
    info = info or piper_catalog().get(key) or {}
    raw = str(info.get("name", key))
    low = raw.lower()
    name = RU_NAMES.get(low, raw.capitalize()) if key.startswith("ru_") else raw.capitalize()
    gender = "мужской" if low in MALE_HINT else ("женский" if low in FEMALE_HINT else "")
    state = "✓ скачан" if piper_available(key) else "— нужно скачать"
    if gender:
        return f"{name} — {gender} (нейросеть, офлайн)  {state}"
    q = info.get("quality", "")
    return f"{name} ({q}, нейросеть, офлайн)  {state}"


# ---------------------------------------------------------------- Edge
def _parse_edge(items):
    out = {}
    for v in items:
        loc = str(v.get("Locale", ""))
        lang = loc.split("-")[0].lower()
        out.setdefault(lang, []).append({"name": v.get("ShortName"), "gender": v.get("Gender", ""), "locale": loc})
    return out or None


def edge_catalog():
    global _edge
    with _lock:
        if _edge is None:
            try:
                _edge = _parse_edge(json.loads(EDGE_CACHE.read_text(encoding="utf-8"))) if EDGE_CACHE.exists() else None
            except Exception:
                _edge = None
            if _edge is None:
                _edge = {}
        return _edge


def refresh_edge_catalog(force=False):
    global _edge
    if not force and _fresh(EDGE_CACHE):
        return False
    try:
        import edge_tts
        items = asyncio.run(edge_tts.list_voices())
        parsed = _parse_edge(items)
        if not parsed:
            return False
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        EDGE_CACHE.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        with _lock:
            _edge = parsed
        return True
    except Exception as e:
        log(f"Список голосов Edge не обновлён: {e}")
        return False


def edge_voices_for(lang):
    """[(короткое имя, подпись)] для языка; мужские голоса выше. Без интернета — один голос по умолчанию."""
    fam = {"nb": "nb", "tl": "fil"}.get(lang, lang)
    items = edge_catalog().get(fam, [])
    items = sorted(items, key=lambda v: (v["gender"] != "Male", v["name"]))
    if not items:
        d = LANGS[lang]["edge"]
        return [(d, f"{d.split('-', 2)[-1].replace('Neural', '')} (по умолчанию)")]
    out = []
    for v in items:
        nm = v["name"].split("-", 2)[-1].replace("Neural", "")
        g = {"Male": "мужской", "Female": "женский"}.get(v["gender"], v["gender"])
        out.append((v["name"], f"{nm} — {v['locale']}, {g}"))
    return out


# ---------------------------------------------------------------- выбор голоса в настройках
def default_voice(lang, engine):
    if engine == "edge":
        return LANGS[lang]["edge"]
    if engine == "piper":
        if lang == "ru":
            return "ru_RU-denis-medium"
        items = piper_voices_for(lang)
        for k, _ in items:
            if piper_available(k):
                return k
        return items[0][0] if items else ""
    return ""


def get_voice(cfg, engine, lang=None):
    lang = lang or cfg["target_lang"]
    v = (cfg["voices"].get(lang) or {}).get(engine, "")
    return v or default_voice(lang, engine)


def set_voice(cfg, engine, value, lang=None):
    lang = lang or cfg["target_lang"]
    cfg["voices"].setdefault(lang, {})[engine] = value


# ---------------------------------------------------------------- голоса Windows (SAPI)
def run_in_com_thread(fn):
    box = {}

    def work():
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pass
        try:
            box["result"] = fn()
        except Exception as e:
            box["error"] = e
        try:
            import pythoncom
            pythoncom.CoUninitialize()
        except Exception:
            pass

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(15)
    return box.get("result")


def list_sapi_voices():
    def work():
        import win32com.client
        sp = win32com.client.Dispatch("SAPI.SpVoice")
        voices = sp.GetVoices()
        return [voices.Item(i).GetDescription() for i in range(voices.Count)]

    try:
        return run_in_com_thread(work) or []
    except Exception:
        return []


def sapi_matches(lang, names):
    """Голоса Windows, подходящие языку (по названию), иначе все."""
    en = LANGS[lang]["name_en"].lower()
    loc = (LANGS[lang]["edge"].split("-")[0] + "-").lower()
    hit = [n for n in names if en in n.lower() or loc in n.lower()]
    return hit or names
