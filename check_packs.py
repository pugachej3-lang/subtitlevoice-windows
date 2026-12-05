"""Справочно (для сборки): какие языки есть в офлайн-переводчике Argos."""
import argostranslate.package as P
from translate import LANGS

P.update_package_index()
have = {(p.from_code, p.to_code) for p in P.get_available_packages()}
missing = []
for code, v in LANGS.items():
    a = v["argos"]
    if a == "en":
        continue
    if not ((a, "en") in have and ("en", a) in have):
        missing.append((code, v["name"], (a, "en") in have, ("en", a) in have))
print("TOTAL packages:", len(have))
print("LANGS WITHOUT FULL PAIR (to_en, from_en):")
for m in missing:
    print(" ", m)
print("MISSING_COUNT", len(missing))
