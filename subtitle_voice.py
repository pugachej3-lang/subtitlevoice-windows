"""
Subtitle Voice — озвучка субтитров из игр и видео.
Читает область экрана с субтитрами (OCR Windows) и озвучивает текст
нейросетевым мужским голосом Microsoft Dmitry (edge-tts).
Все строки озвучиваются по очереди, без обрывов.
Если интернета нет - запасной системный голос Windows.
Горячие клавиши: F8 - пауза/продолжить (очередь очищается), F9 - выбрать область заново, F10 - выход.
"""
import asyncio
import ctypes
import difflib
import json
import os
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import edge_tts
import mss
import pygame
from PIL import Image, ImageOps
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import (
    BitmapAlphaMode,
    BitmapPixelFormat,
    SoftwareBitmap,
)
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

CONFIG_PATH = Path(__file__).with_name("config.json")
DEFAULT_CONFIG = {
    "region": None,                      # {"left":..,"top":..,"width":..,"height":..}
    "interval": 0.25,                    # как часто проверять экран, сек
    "threshold": 175,                    # порог яркости для белых субтитров (0 = выключить)
    "scale": 2,                          # увеличение картинки перед OCR
    "language": "ru",                    # язык OCR
    "min_chars": 3,                      # игнорировать совсем короткие строки
    "same_ratio": 0.85,                  # похожесть текста, выше которой считаем строку той же
    "edge_voice": "ru-RU-DmitryNeural",  # мужской нейроголос
    "speed_percent": 0,                  # скорость речи, например 10 или -10 (проценты)
    "volume_percent": 0,                 # громкость, например 10 или -20 (проценты)
    "rate": 1,                           # запасной голос Windows: скорость -10..10
    "volume": 100,                       # запасной голос Windows: громкость 0..100
}

VK_F8, VK_F9, VK_F10 = 0x77, 0x78, 0x79


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            print("Не удалось прочитать config.json, использую настройки по умолчанию.")
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def key_down(vk):
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def select_region():
    """Полноэкранный полупрозрачный оверлей: выделите мышью область субтитров."""
    import tkinter as tk

    result = {}
    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.3)
    root.configure(bg="black", cursor="cross")
    canvas = tk.Canvas(root, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    canvas.create_text(
        root.winfo_screenwidth() // 2, 60,
        text="Выделите мышью область, где появляются субтитры. Esc - отмена",
        fill="white", font=("Segoe UI", 20),
    )
    state = {"x0": 0, "y0": 0, "rect": None}

    def on_press(e):
        state["x0"], state["y0"] = e.x_root, e.y_root
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=3)

    def on_drag(e):
        canvas.coords(state["rect"], state["x0"], state["y0"], e.x_root, e.y_root)

    def on_release(e):
        x0, y0, x1, y1 = state["x0"], state["y0"], e.x_root, e.y_root
        left, top = min(x0, x1), min(y0, y1)
        w, h = abs(x1 - x0), abs(y1 - y0)
        if w > 20 and h > 10:
            result["region"] = {"left": left, "top": top, "width": w, "height": h}
        root.destroy()

    root.bind("<ButtonPress-1>", on_press)
    root.bind("<B1-Motion>", on_drag)
    root.bind("<ButtonRelease-1>", on_release)
    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()
    return result.get("region")


def drain(q):
    try:
        while True:
            q.get_nowait()
    except queue.Empty:
        pass


class Speaker:
    """
    Очередь озвучки. Новые строки не обрывают текущую, а встают в конец.
    Два потока: генератор (текст -> mp3 заранее) и проигрыватель (играет по порядку).
    Нейроголос Edge (мужской Dmitry); при ошибке - голос Windows (SAPI).
    """

    def __init__(self, cfg):
        self.cfg = cfg
        self.voice = cfg["edge_voice"]
        self.rate = f"{int(cfg['speed_percent']):+d}%"
        self.volume = f"{int(cfg['volume_percent']):+d}%"
        self.epoch = 0           # увеличивается при паузе - старые задания отбрасываются
        self.counter = 0
        self.text_q = queue.Queue()
        self.audio_q = queue.Queue()
        self.tmpdir = tempfile.mkdtemp(prefix="subvoice_")
        self.sapi = None
        pygame.mixer.init()
        print("Голос:", self.voice)
        threading.Thread(target=self._generator, daemon=True).start()
        threading.Thread(target=self._player, daemon=True).start()

    def say(self, text):
        """Добавить строку в конец очереди."""
        self.text_q.put((self.epoch, text))

    def stop(self):
        """Прервать текущую речь и очистить очередь."""
        self.epoch += 1
        drain(self.text_q)
        drain(self.audio_q)
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass

    def close(self):
        self.stop()
        try:
            pygame.mixer.quit()
        except Exception:
            pass
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # --- внутреннее ---
    @staticmethod
    def _com_init():
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pass

    def _generator(self):
        """Заранее превращает текст в mp3, пока проигрывается предыдущая фраза."""
        while True:
            epoch, text = self.text_q.get()
            if epoch != self.epoch:
                continue
            self.counter += 1
            path = os.path.join(self.tmpdir, f"{self.counter}.mp3")
            try:
                communicate = edge_tts.Communicate(
                    text, self.voice, rate=self.rate, volume=self.volume
                )
                asyncio.run(communicate.save(path))
                self.audio_q.put((epoch, "mp3", path, text))
            except Exception as e:
                print("Нейроголос недоступен (нужен интернет), использую голос Windows:", e)
                self.audio_q.put((epoch, "sapi", None, text))

    def _player(self):
        """Проигрывает фразы строго по очереди, дожидаясь конца каждой."""
        self._com_init()
        while True:
            epoch, kind, path, text = self.audio_q.get()
            if epoch != self.epoch:
                self._remove(path)
                continue
            if kind == "mp3":
                try:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.play()
                except Exception as e:
                    print("Ошибка воспроизведения:", e)
                    self._remove(path)
                    continue
                while pygame.mixer.music.get_busy() and epoch == self.epoch:
                    time.sleep(0.03)
                try:
                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()
                except Exception:
                    pass
                self._remove(path)
            else:
                self._sapi_speak(epoch, text)

    def _sapi_speak(self, epoch, text):
        try:
            import win32com.client
            if self.sapi is None:
                self.sapi = win32com.client.Dispatch("SAPI.SpVoice")
                voices = self.sapi.GetVoices()
                for i in range(voices.Count):
                    name = voices.Item(i).GetDescription().lower()
                    if "russian" in name or "pavel" in name or "irina" in name or "ru-ru" in name:
                        self.sapi.Voice = voices.Item(i)
                        break
                self.sapi.Rate = int(self.cfg["rate"])
                self.sapi.Volume = int(self.cfg["volume"])
            self.sapi.Speak(text, 1)  # асинхронно, ждём конца сами
            while not self.sapi.WaitUntilDone(50):
                if epoch != self.epoch:
                    self.sapi.Speak("", 1 | 2)
                    break
        except Exception as e:
            print("Запасной голос тоже не сработал:", e)

    @staticmethod
    def _remove(path):
        if path:
            try:
                os.remove(path)
            except Exception:
                pass


def preprocess(img, cfg):
    img = img.convert("L")
    scale = max(1, int(cfg["scale"]))
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    thr = int(cfg["threshold"])
    if thr > 0:
        # светлый текст -> чёрный на белом фоне
        img = img.point(lambda p: 0 if p > thr else 255)
    else:
        img = ImageOps.autocontrast(img)
    return img.convert("RGBA")


async def recognize(engine, img):
    r, g, b, a = img.split()
    bgra = Image.merge("RGBA", (b, g, r, a))
    writer = DataWriter()
    writer.write_bytes(bytearray(bgra.tobytes()))
    bmp = SoftwareBitmap(BitmapPixelFormat.BGRA8, img.width, img.height, BitmapAlphaMode.PREMULTIPLIED)
    bmp.copy_from_buffer(writer.detach_buffer())
    result = await engine.recognize_async(bmp)
    return result.text


def clean(text):
    text = text.replace("\n", " ").replace("\r", " ")
    text = re.sub(r"[|_~^<>\\\[\]{}]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # координаты в реальных пикселях
    except Exception:
        pass

    cfg = load_config()
    engine = OcrEngine.try_create_from_language(Language(cfg["language"]))
    if engine is None:
        print("Русский язык OCR не установлен в Windows.")
        print("Параметры -> Время и язык -> Язык и регион -> Добавить язык -> Русский (с распознаванием текста).")
        sys.exit(1)

    if not cfg["region"]:
        print("Выберите область субтитров...")
        cfg["region"] = select_region()
        if not cfg["region"]:
            print("Область не выбрана. Выход.")
            sys.exit(1)
        save_config(cfg)

    speaker = Speaker(cfg)
    loop = asyncio.new_event_loop()
    print("Работает. F8 - пауза, F9 - выбрать область заново, F10 - выход.")

    paused = False
    prev_keys = {VK_F8: False, VK_F9: False, VK_F10: False}
    last_read = ""      # что прочитали в прошлом кадре
    last_spoken = ""    # что поставили в очередь последним
    empty_frames = 0

    try:
        with mss.mss() as sct:
            while True:
                # горячие клавиши (срабатывают по нажатию)
                for vk in prev_keys:
                    now = key_down(vk)
                    pressed = now and not prev_keys[vk]
                    prev_keys[vk] = now
                    if not pressed:
                        continue
                    if vk == VK_F10:
                        print("Выход.")
                        return
                    if vk == VK_F8:
                        paused = not paused
                        print("Пауза (очередь очищена)" if paused else "Продолжаю")
                        if paused:
                            speaker.stop()
                    if vk == VK_F9:
                        new_region = select_region()
                        if new_region:
                            cfg["region"] = new_region
                            save_config(cfg)
                            print("Область обновлена.")

                if paused:
                    time.sleep(0.1)
                    continue

                shot = sct.grab(cfg["region"])
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                try:
                    text = clean(loop.run_until_complete(recognize(engine, preprocess(img, cfg))))
                except Exception as e:
                    print("Ошибка OCR:", e)
                    time.sleep(0.5)
                    continue

                if len(text) < cfg["min_chars"]:
                    empty_frames += 1
                    if empty_frames >= 4:   # субтитры исчезли - можно снова читать такую же строку
                        last_read = ""
                        last_spoken = ""
                    time.sleep(cfg["interval"])
                    continue
                empty_frames = 0

                # в очередь ставим, когда текст стабилен два кадра подряд и отличается от прошлой строки
                stable = difflib.SequenceMatcher(None, text, last_read).ratio() > 0.9
                new = difflib.SequenceMatcher(None, text, last_spoken).ratio() < cfg["same_ratio"]
                if stable and new:
                    print("»", text)
                    speaker.say(text)
                    last_spoken = text
                last_read = text

                time.sleep(cfg["interval"])
    finally:
        speaker.close()


if __name__ == "__main__":
    main()
