"""Каталог языков, определение языка и офлайн-перевод (Argos Translate) между любыми языками."""
import base64
import re
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from config import log


def _L(name, name_en, ocr, cap, argos, edge, detect, sample):
    return {"name": name, "name_en": name_en, "ocr": ocr, "cap": cap, "argos": argos,
            "edge": edge, "detect": detect, "sample": sample}


# ocr/cap = None: Windows не умеет читать этот язык с экрана, но он доступен как язык озвучки и перевода
LANGS = {
    "ru": _L("Русский", "Russian", "ru", "ru-RU", "ru", "ru-RU-DmitryNeural", ["ru"],
             "Здравствуй, незнакомец. Это проверка голоса."),
    "en": _L("Английский", "English", "en-US", "en-US", "en", "en-US-GuyNeural", ["en"],
             "Hello, stranger. This is a voice test."),
    "es": _L("Испанский", "Spanish", "es-ES", "es-ES", "es", "es-ES-AlvaroNeural", ["es"],
             "Hola, forastero. Esto es una prueba de voz."),
    "de": _L("Немецкий", "German", "de-DE", "de-DE", "de", "de-DE-ConradNeural", ["de"],
             "Hallo, Fremder. Das ist ein Stimmtest."),
    "fr": _L("Французский", "French", "fr-FR", "fr-FR", "fr", "fr-FR-HenriNeural", ["fr"],
             "Bonjour, étranger. Ceci est un test de voix."),
    "it": _L("Итальянский", "Italian", "it-IT", "it-IT", "it", "it-IT-DiegoNeural", ["it"],
             "Ciao, straniero. Questo è un test della voce."),
    "pt": _L("Португальский", "Portuguese", "pt-BR", "pt-BR", "pt", "pt-BR-AntonioNeural", ["pt"],
             "Olá, estranho. Isto é um teste de voz."),
    "pl": _L("Польский", "Polish", "pl-PL", "pl-PL", "pl", "pl-PL-MarekNeural", ["pl"],
             "Witaj, nieznajomy. To jest test głosu."),
    "tr": _L("Турецкий", "Turkish", "tr-TR", "tr-TR", "tr", "tr-TR-AhmetNeural", ["tr"],
             "Merhaba, yabancı. Bu bir ses testidir."),
    "uk": _L("Украинский", "Ukrainian", "uk-UA", "uk-UA", "uk", "uk-UA-OstapNeural", ["uk"],
             "Привіт, незнайомцю. Це перевірка голосу."),
    "cs": _L("Чешский", "Czech", "cs-CZ", "cs-CZ", "cs", "cs-CZ-AntoninNeural", ["cs"],
             "Ahoj, cizinče. Toto je test hlasu."),
    "nl": _L("Нидерландский", "Dutch", "nl-NL", "nl-NL", "nl", "nl-NL-MaartenNeural", ["nl"],
             "Hallo, vreemdeling. Dit is een stemtest."),
    "sv": _L("Шведский", "Swedish", "sv-SE", "sv-SE", "sv", "sv-SE-MattiasNeural", ["sv"],
             "Hej, främling. Det här är ett rösttest."),
    "da": _L("Датский", "Danish", "da-DK", "da-DK", "da", "da-DK-JeppeNeural", ["da"],
             "Hej, fremmede. Dette er en stemmetest."),
    "fi": _L("Финский", "Finnish", "fi-FI", "fi-FI", "fi", "fi-FI-HarriNeural", ["fi"],
             "Hei, vieras. Tämä on äänitesti."),
    "nb": _L("Норвежский", "Norwegian", "nb-NO", "nb-NO", "nb", "nb-NO-FinnNeural", ["no"],
             "Hei, fremmed. Dette er en stemmetest."),
    "hu": _L("Венгерский", "Hungarian", "hu-HU", "hu-HU", "hu", "hu-HU-TamasNeural", ["hu"],
             "Szia, idegen. Ez egy hangteszt."),
    "ro": _L("Румынский", "Romanian", "ro-RO", "ro-RO", "ro", "ro-RO-EmilNeural", ["ro"],
             "Salut, străine. Acesta este un test vocal."),
    "bg": _L("Болгарский", "Bulgarian", "bg-BG", "bg-BG", "bg", "bg-BG-BorislavNeural", ["bg"],
             "Здравей, непознати. Това е тест на гласа."),
    "el": _L("Греческий", "Greek", "el-GR", "el-GR", "el", "el-GR-NestorasNeural", ["el"],
             "Γεια σου, ξένε. Αυτή είναι μια δοκιμή φωνής."),
    "sk": _L("Словацкий", "Slovak", "sk-SK", "sk-SK", "sk", "sk-SK-LukasNeural", ["sk"],
             "Ahoj, cudzinec. Toto je test hlasu."),
    "hr": _L("Хорватский", "Croatian", "hr-HR", "hr-HR", "hr", "hr-HR-SreckoNeural", ["hr"],
             "Bok, strancu. Ovo je test glasa."),
    "sl": _L("Словенский", "Slovenian", "sl-SI", "sl-SI", "sl", "sl-SI-RokNeural", ["sl"],
             "Živjo, tujec. To je test glasu."),
    "ar": _L("Арабский", "Arabic", "ar-SA", "ar-SA", "ar", "ar-SA-HamedNeural", ["ar"],
             "مرحبا أيها الغريب. هذا اختبار للصوت."),
    "ja": _L("Японский", "Japanese", "ja-JP", "ja-JP", "ja", "ja-JP-KeitaNeural", ["ja"],
             "こんにちは、見知らぬ人。これは音声テストです。"),
    "ko": _L("Корейский", "Korean", "ko-KR", "ko-KR", "ko", "ko-KR-InJoonNeural", ["ko"],
             "안녕하세요, 낯선 사람. 음성 테스트입니다."),
    "zh": _L("Китайский (упрощённый)", "Chinese", "zh-Hans-CN", "zh-CN", "zh", "zh-CN-YunxiNeural",
             ["zh-cn", "zh-tw"], "你好，陌生人。这是语音测试。"),
    "hi": _L("Хинди", "Hindi", None, None, "hi", "hi-IN-MadhurNeural", ["hi"],
             "नमस्ते, अजनबी। यह आवाज़ का परीक्षण है।"),
    "id": _L("Индонезийский", "Indonesian", None, None, "id", "id-ID-ArdiNeural", ["id"],
             "Halo, orang asing. Ini adalah tes suara."),
    "he": _L("Иврит", "Hebrew", None, None, "he", "he-IL-AvriNeural", ["he"],
             "שלום, זר. זוהי בדיקת קול."),
    "th": _L("Тайский", "Thai", None, None, "th", "th-TH-NiwatNeural", ["th"],
             "สวัสดี คนแปลกหน้า นี่คือการทดสอบเสียง"),
    "vi": _L("Вьетнамский", "Vietnamese", None, None, "vi", "vi-VN-NamMinhNeural", ["vi"],
             "Xin chào, người lạ. Đây là bài kiểm tra giọng nói."),
    "ca": _L("Каталанский", "Catalan", None, None, "ca", "ca-ES-EnricNeural", ["ca"],
             "Hola, foraster. Aquesta és una prova de veu."),
    "et": _L("Эстонский", "Estonian", None, None, "et", "et-EE-KertNeural", ["et"],
             "Tere, võõras. See on hääle test."),
    "fa": _L("Персидский", "Persian", None, None, "fa", "fa-IR-FaridNeural", ["fa"],
             "سلام، غریبه. این یک آزمایش صدا است."),
    "lt": _L("Литовский", "Lithuanian", None, None, "lt", "lt-LT-LeonasNeural", ["lt"],
             "Sveikas, nepažįstamasis. Tai balso testas."),
    "lv": _L("Латышский", "Latvian", None, None, "lv", "lv-LV-NilsNeural", ["lv"],
             "Sveiki, svešiniek. Šis ir balss tests."),
    "ms": _L("Малайский", "Malay", None, None, "ms", "ms-MY-OsmanNeural", [],
             "Helo, orang asing. Ini ialah ujian suara."),
    "sq": _L("Албанский", "Albanian", None, None, "sq", "sq-AL-IlirNeural", ["sq"],
             "Përshëndetje, i huaj. Ky është një test zëri."),
    "ga": _L("Ирландский", "Irish", None, None, "ga", "ga-IE-ColmNeural", [],
             "Dia duit, a strainséir. Is tástáil gutha é seo."),
    "az": _L("Азербайджанский", "Azerbaijani", None, None, "az", "az-AZ-BabekNeural", [],
             "Salam, yad adam. Bu səs testidir."),
    "ur": _L("Урду", "Urdu", None, None, "ur", "ur-PK-AsadNeural", ["ur"],
             "ہیلو، اجنبی۔ یہ آواز کا ٹیسٹ ہے۔"),
    "tl": _L("Филиппинский", "Filipino", None, None, "tl", "fil-PH-AngeloNeural", ["tl"],
             "Kumusta, estranghero. Ito ay isang pagsubok ng boses."),
    "sr": _L("Сербский", "Serbian", None, None, "sr", "sr-RS-NicholasNeural", [],
             "Здраво, странче. Ово је тест гласа."),
}
CJK = ("zh", "ja", "ko")
DETECT_TO_CODE = {d: code for code, v in LANGS.items() for d in v["detect"]}
OCR_LANGS = [c for c, v in LANGS.items() if v["ocr"]]      # языки, которые можно читать с экрана
ALL_LANGS = list(LANGS)

_routes = {}
_lock = threading.Lock()


# ---------------------------------------------------------------- определение языка текста
def detector_available():
    try:
        return importlib.util.find_spec("langdetect") is not None
    except Exception:
        return False


def detect(text):
    """Возвращает (код языка из каталога, вероятность) или (None, 0.0)."""
    if not text or not detector_available():
        return None, 0.0
    try:
        from langdetect import DetectorFactory, detect_langs
        DetectorFactory.seed = 0
        best = detect_langs(text)[0]
    except Exception:
        return None, 0.0
    code = DETECT_TO_CODE.get(str(best.lang).lower())
    return (code, float(best.prob)) if code else (None, 0.0)


# ---------------------------------------------------------------- компонент перевода
def component_installed():
    try:
        return importlib.util.find_spec("argostranslate") is not None
    except Exception:
        return False


def install_component():
    """Ставит библиотеку перевода через pip в окружение программы. Возвращает (успех, текст)."""
    if getattr(sys, "frozen", False):
        if component_installed():
            return True, "Компонент перевода встроен в программу."
        return False, "В этой сборке нет компонента перевода. Установите последнюю версию программы."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run([sys.executable, "-m", "pip", "install", "argostranslate"],
                           capture_output=True, text=True, creationflags=flags, timeout=1800)
    except Exception as e:
        return False, str(e)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-6:])
    return p.returncode == 0, tail


def install_ocr(codes):
    """Ставит распознавание текста Windows для языков (нужны права администратора: Windows спросит подтверждение).
    Результат установки каждого языка пишется в журнал, чтобы показать настоящую причину ошибки."""
    caps = [LANGS[c]["cap"] for c in codes if LANGS[c]["cap"]]
    if not caps:
        return True, ""
    logf = os.path.join(tempfile.gettempdir(), "subvoice_ocr.log")
    try:
        os.remove(logf)
    except OSError:
        pass
    parts = ["$ErrorActionPreference='Continue'", f"$log='{logf}'"]
    for cap in caps:
        name = f"Language.OCR~~~{cap}~~~0.0.1.0"
        parts.append(
            f"try {{ $r = Add-WindowsCapability -Online -Name '{name}' -ErrorAction Stop; "
            f"$s = (Get-WindowsCapability -Online -Name '{name}').State; "
            f"Add-Content $log (\"{cap}: \" + $s + \" restart=\" + $r.RestartNeeded) }} "
            f"catch {{ Add-Content $log (\"{cap}: ERROR \" + $_.Exception.Message) }}")
    script = "; ".join(parts)
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    cmd = ("Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden "
           f"-ArgumentList '-NoProfile','-EncodedCommand','{enc}'")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, creationflags=flags, timeout=3600)
    except Exception as e:
        return False, str(e)
    if p.returncode != 0:
        return False, "Установка распознавания отменена или не удалась. " + (p.stderr or "").strip()[-300:]
    try:
        with open(logf, "r", encoding="utf-8-sig", errors="replace") as f:
            res = f.read().strip()
    except OSError:
        return False, "Установка распознавания не была подтверждена (окно запроса администратора закрыто или отклонено)."
    errs = [ln for ln in res.splitlines() if "ERROR" in ln]
    if errs:
        return False, ("Windows не смогла установить распознавание текста:\n" + "\n".join(errs[:3]) +
                       "\nПроверьте интернет и службу Центра обновления Windows, затем повторите.")
    log("Распознавание текста Windows:\n" + res)
    return True, res


def _download(url, dest, progress):
    req = urllib.request.Request(url, headers={"User-Agent": "SubtitleVoice/1.2"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(min(99, int(done * 100 / total)))


def _installed_route(src_code, dst_code):
    from argostranslate import translate as T
    langs = T.get_installed_languages()
    src = next((l for l in langs if l.code == src_code), None)
    dst = next((l for l in langs if l.code == dst_code), None)
    if src is None or dst is None:
        return None
    return src.get_translation(dst)


# языки, для которых в офлайн-переводчике Argos нет языковых пакетов: их можно только озвучивать
NO_PACK = {"hr", "sr"}


def same_language(a, b):
    """Один и тот же язык для озвучки (хорватский и сербский почти не различаются при распознавании)."""
    return a == b or (a in NO_PACK and b in NO_PACK)


def pair_possible(src, dst):
    """Есть ли вообще офлайн-перевод src -> dst."""
    if same_language(src, dst):
        return True
    return LANGS[src]["argos"] not in NO_PACK and LANGS[dst]["argos"] not in NO_PACK


def pair_ready(src, dst):
    """Можно ли переводить src -> dst (учитывает перевод через английский)."""
    if src == dst:
        return True
    if not component_installed():
        return False
    try:
        return _installed_route(LANGS[src]["argos"], LANGS[dst]["argos"]) is not None
    except Exception:
        return False


def install_pair(src, dst, progress=None):
    """Скачивает и ставит языковые пакеты для перевода src -> dst (напрямую или через английский)."""
    if src == dst:
        return True, "Перевод не нужен."
    if not component_installed():
        return False, "Сначала установите компонент перевода."
    import argostranslate.package as P

    try:
        P.update_package_index()
        available = P.get_available_packages()
    except Exception as e:
        return False, f"Не удалось получить список языковых пакетов (нужен интернет): {e}"

    a, b = LANGS[src]["argos"], LANGS[dst]["argos"]
    have = {(p.from_code, p.to_code): p for p in available}
    if (a, b) in have:
        pairs = [(a, b)]
    elif (a, "en") in have and ("en", b) in have:
        pairs = [(a, "en"), ("en", b)]
    elif a == "en" or b == "en":
        pairs = [(a, b)]
    else:
        pairs = [(a, "en"), ("en", b)]

    todo = []
    for x, y in pairs:
        try:
            if _installed_route(x, y) is not None:
                continue
        except Exception:
            pass
        todo.append((x, y))

    for i, (x, y) in enumerate(todo):
        def sub(p, i=i):
            if progress:
                progress((i * 100 + p) / len(todo))
        pkg = have.get((x, y))
        if pkg is None:
            return False, (f"Для пары «{LANGS[src]['name']} → {LANGS[dst]['name']}» нет языкового пакета {x} → {y}. "
                           "Такой перевод недоступен офлайн.")
        log(f"Скачиваю языковой пакет {x} → {y}…")
        try:
            links = getattr(pkg, "links", None) or []
            if links:
                tmp = os.path.join(tempfile.mkdtemp(prefix="subvoice_pk_"), f"{x}_{y}.argosmodel")
                _download(links[0], tmp, sub)
                P.install_from_path(tmp)
            else:
                P.install_from_path(pkg.download())
        except Exception as e:
            return False, f"Не удалось установить пакет {x} → {y}: {e}"
        sub(100)
    with _lock:
        _routes.clear()
    return True, f"Готово: {LANGS[src]['name']} → {LANGS[dst]['name']}."


# ---------------------------------------------------------------- онлайн-перевод (необязательный)
ONLINE = {"provider": "offline", "key": ""}          # offline | google | deepl | gcloud
_online_fail_until = 0.0
_online_cache = {}
_GOOGLE_CODES = {"nb": "no", "he": "iw", "zh": "zh-CN", "tl": "tl"}
_DEEPL_TARGET = {"en": "EN-US", "pt": "PT-PT", "zh": "ZH", "nb": "NB"}
ONLINE_PROVIDERS = [("offline", "Офлайн (Argos) — по умолчанию, без интернета"),
                    ("google", "Google (онлайн, без ключа)"),
                    ("deepl", "DeepL (онлайн, нужен ключ)"),
                    ("gcloud", "Google Cloud Translate (онлайн, нужен ключ)")]


def set_online(provider, key=""):
    ONLINE["provider"] = provider if provider in dict(ONLINE_PROVIDERS) else "offline"
    ONLINE["key"] = (key or "").strip()
    global _online_fail_until
    _online_fail_until = 0.0


def _http(url, data=None, headers=None, timeout=7):
    """HTTP-запрос (в тестах подменяется). Возвращает текст ответа."""
    req = urllib.request.Request(url, data=data, headers=headers or {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _online_chunk(text, src, dst):
    prov, key = ONLINE["provider"], ONLINE["key"]
    if prov == "google":
        q = urllib.parse.urlencode({"client": "gtx", "sl": _GOOGLE_CODES.get(src, src), "tl": _GOOGLE_CODES.get(dst, dst),
                                    "dt": "t", "q": text})
        data = json.loads(_http("https://translate.googleapis.com/translate_a/single?" + q))
        return "".join(part[0] for part in data[0] if part and part[0])
    if prov == "deepl":
        if not key:
            raise RuntimeError("не указан ключ DeepL")
        host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
        body = urllib.parse.urlencode({"text": text, "source_lang": src.upper() if src != "nb" else "NB",
                                       "target_lang": _DEEPL_TARGET.get(dst, dst.upper())}).encode()
        data = json.loads(_http(f"https://{host}/v2/translate", body,
                                {"Authorization": f"DeepL-Auth-Key {key}", "User-Agent": "SubtitleVoice"}))
        return data["translations"][0]["text"]
    if prov == "gcloud":
        if not key:
            raise RuntimeError("не указан ключ Google Cloud")
        body = urllib.parse.urlencode({"q": text, "source": _GOOGLE_CODES.get(src, src), "target": _GOOGLE_CODES.get(dst, dst),
                                       "format": "text", "key": key}).encode()
        data = json.loads(_http("https://translation.googleapis.com/language/translate/v2", body))
        import html
        return html.unescape(data["data"]["translations"][0]["translatedText"])
    raise RuntimeError("онлайн-перевод выключен")


def _translate_online(text, src, dst):
    """Онлайн-перевод. None: не получилось (нет сети, ошибка ключа, лимит) - тогда работает офлайн-перевод."""
    global _online_fail_until
    if ONLINE["provider"] == "offline" or time.time() < _online_fail_until:
        return None
    ckey = (ONLINE["provider"], src, dst, text)
    if ckey in _online_cache:
        return _online_cache[ckey]
    try:
        outs = []
        for ch in _chunks(_fix_caps(text), 700):
            if not any(c.isalpha() for c in ch):
                outs.append(ch)
                continue
            outs.append(_online_chunk(ch, src, dst))
        out = _dedupe(" ".join(o.strip() for o in outs if o and o.strip()))
    except Exception as e:
        _online_fail_until = time.time() + 30
        log(f"Онлайн-перевод недоступен ({type(e).__name__}: {e}); 30 секунд работает офлайн-перевод.")
        return None
    if out:
        if len(_online_cache) > 400:
            _online_cache.clear()
        _online_cache[ckey] = out
    return out or None


_torch_done = False


def patch_torch():
    """torch>=2.6 по умолчанию грузит файлы с weights_only=True, и модели stanza (деление на предложения
    в Argos) падают с UnpicklingError. Файлы наши, из пакетов Argos, поэтому разрешаем обычную загрузку."""
    global _torch_done
    if _torch_done:
        return
    _torch_done = True
    try:
        import torch
        orig = torch.load

        def load(*a, **k):
            k["weights_only"] = False
            return orig(*a, **k)
        torch.load = load
        log("torch.load: weights_only отключён для моделей перевода")
    except Exception as e:
        log(f"torch patch: {e}")


def translate(text, src, dst):
    """Перевод. Возвращает None, если перевод недоступен. Если языки совпадают, текст не меняется."""
    if src == dst:
        return text
    online = _translate_online(text, src, dst)
    if online:
        return online
    patch_torch()
    key = (LANGS[src]["argos"], LANGS[dst]["argos"])
    with _lock:
        route = _routes.get(key)
    if route is None:
        try:
            route = _installed_route(*key)
        except Exception as e:
            log(f"Ошибка перевода: {e}")
            return None
        if route is None:
            return None
        with _lock:
            _routes[key] = route
    try:
        outs = [_safe_translate(route, ch) for ch in _chunks(text)]
    except Exception as e:
        log(f"Ошибка перевода: {e}")
        return None
    return " ".join(o.strip() for o in outs if o and o.strip()) or None


def _fix_caps(s):
    """ЗАГОЛОВКИ КАПСЛОКОМ модель переводит плохо (повторяет слова): переводим их обычным регистром."""
    letters = [c for c in s if c.isalpha()]
    if len(letters) >= 4 and sum(1 for c in letters if c.isupper()) / len(letters) > 0.7:
        s = s.lower()
        return s[:1].upper() + s[1:]
    return s


def _dedupe(s):
    """Схлопывает зацикливание модели: одно и то же слово или группа слов подряд больше двух раз."""
    words = s.split()
    for n in (1, 2, 3):
        out, i = [], 0
        while i < len(words):
            out.extend(words[i:i + n])
            j = i + n
            while words[j:j + n] == words[i:i + n] and len(words[i:i + n]) == n:
                j += n
            reps = (j - i) // n
            if reps > 2:
                i = j
            else:
                i += n
                if reps == 2:
                    out.extend(words[i:i + n])
                    i += n
        words = out
    return " ".join(words)


def _safe_translate(route, chunk):
    src = _fix_caps(chunk)
    if not any(c.isalpha() for c in src):
        return src
    out = route.translate(src) or ""
    if len(out) > 2.5 * len(src) + 30:                       # явное зацикливание: пробуем ещё раз с нижним регистром
        out = route.translate(src.lower()) or out
    out = _dedupe(out)
    if len(out) > 2.5 * len(src) + 30:
        out = out[:int(2.5 * len(src)) + 30].rsplit(" ", 1)[0]
    return out


def _chunks(text, limit=220):
    """Делит длинный текст на предложения: перевод коротких кусков точнее, чем целой страницы."""
    parts = [p for p in re.split(r"(?<=[.!?…;:])\s+", text.strip()) if p]
    out, cur = [], ""
    for p in parts:
        while len(p) > limit * 1.5:                       # очень длинное «предложение» без знаков - режем по словам
            cut = p.rfind(" ", 0, limit)
            cut = cut if cut > 40 else limit
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if cur and len(cur) + len(p) + 1 > limit:
            out.append(cur)
            cur = p
        else:
            cur = (cur + " " + p).strip()
    if cur:
        out.append(cur)
    return out or [text]
