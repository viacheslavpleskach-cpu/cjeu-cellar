#!/usr/bin/env python3
"""Регресійні приклади шару CELLAR: перевірка щойно зібраного індексу перед публікацією релізу shar-cellar.

Автор: В'ячеслав Плескач. 16.12.2026.

Запуск (у процесі «Збірка шару CELLAR», після кроку «Індекс»):
  python3 -I tests/pryklady.py --teka vydannia [--robocha /tmp/pryklady]
Розпаковує cellar-*.sqlite.gz з теки --teka у робочу теку (за замовчуванням — тимчасова), запускає команди cjeu.py
без мережі й порівнює вивід з очікуваним. Код 0 — усі приклади пройшли; 1 — є збій (реліз не публікується).
Приклади — стабільні рішення, яких нова збірка не повинна «загубити»; поріг кількостей — з запасом.
"""
import argparse
import contextlib
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import types

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import cjeu  # noqa: E402


def a(**kw):
    baza = {"sud": None, "vid": None, "do": None, "sklad": None, "provadzhennia": None, "derzhava": None,
            "dopovidach": None, "gen_advokat": None, "rubryka": None, "storona": None, "vytiah": False, "tekst": None,
            "slova": None, "sort": "vidpovidnist", "limit": 1000, "vyvid": None}
    return types.SimpleNamespace(**{**baza, **kw})


def vyvid(f, args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        f(args)
    return out.getvalue()


PRYKLADY = [
    ("P01", "картка C-791/19: Велика палата, ECLI, 237 пунктів",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-791/19")),
     ["Велика палата", "ECLI:EU:C:2021:596", "237 пп."]),
    ("P02", "номер об'єднаної справи C-624/18 → C-585/18",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-624/18")),
     ["C-585/18 — Суд, Велика палата", "Об'єднані справи: C-585/18, C-624/18, C-625/18"]),
    ("P03", "дослівний п. 134 C-791/19",
     lambda: vyvid(cjeu.k_tekst, a(ident="C-791/19", punkty="134", shukaty=None, kontekst=0, rezoliutyvna=False)),
     ["п. 134.", "political control of the content of judicial decisions"]),
    ("P04", "пошук у тексті пунктів Суду: NEAR(content of judicial decisions, disciplinary)",
     lambda: vyvid(cjeu.k_poshuk, a(sud="C", tekst='NEAR("content of judicial decisions" disciplinary, 15)')),
     ["C-791/19", "C-204/21", "C-558/18"]),
    ("P05", "рішення, опубліковане лише витягом (JUDG_EXTRACT): T-76/15",
     lambda: vyvid(cjeu.k_kartka, a(ident="T-76/15")),
     ["T-76/15", "JUDG_EXTRACT", "витягом"]),
    ("P06", "Загальний суд: пошук у тексті пунктів",
     lambda: vyvid(cjeu.k_poshuk, a(sud="T", tekst='"independence of the judiciary"')),
     ["T-553/23"]),
    ("P07", "фільтри: Велика палата, преюдиційне звернення, Польща",
     lambda: vyvid(cjeu.k_poshuk, a(sklad="velyka", provadzhennia="preiudytsiine", derzhava="POL")),
     ["C-585/18", "C-487/19"]),
    ("P08", "старий запис об'єднаних справ «28 to 30-62»",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-29/62")),
     ["C-28/62", "C-30/62"]),
]


def kilkosti(m):
    """Кількості не мають просісти — інакше збірка, найімовірніше, щось загубила."""
    zbii = []
    if m.get("rishen", 0) < 25500:
        zbii.append(f"рішень {m.get('rishen')} < 25 500")
    if m.get("tekst_stan", {}).get("ok", 0) < 21000:
        zbii.append(f"текст за пунктами {m.get('tekst_stan', {}).get('ok')} < 21 000")
    if m.get("skhema", 0) < 2:
        zbii.append(f"схема індексу {m.get('skhema')} < 2")
    return zbii


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teka", required=True, help="тека з cellar-*.sqlite.gz і meta.json (вихід zbir.py indeks)")
    ap.add_argument("--robocha", help="куди розпакувати (за замовчуванням — тимчасова тека)")
    x = ap.parse_args()
    rob = x.robocha or tempfile.mkdtemp(prefix="pryklady-")
    os.makedirs(rob, exist_ok=True)
    for k, n in cjeu.FAILY.items():
        with gzip.open(os.path.join(x.teka, n + ".gz"), "rb") as fi, open(os.path.join(rob, n), "wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)
    shutil.copy(os.path.join(x.teka, "meta.json"), os.path.join(rob, "meta.json"))
    cjeu.KESH = rob
    cjeu.onovyty = lambda *a_, **k_: cjeu.lok_meta()
    cjeu.potribni_punkty = lambda sudy: None
    zbii = [f"K00 кількості: {z}" for z in kilkosti(json.load(open(os.path.join(rob, "meta.json"), encoding="utf-8")))]
    for kod, opys, f, ochik in PRYKLADY:
        try:
            v = f()
            brak = [o for o in ochik if o not in v]
        except SystemExit as e:
            brak = [f"SystemExit: {e}"]
        except Exception as e:  # noqa: BLE001
            brak = [f"{type(e).__name__}: {e}"]
        print(f"{'✓' if not brak else '✗'} {kod} {opys}" + (f" — бракує: {brak}" if brak else ""))
        if brak:
            zbii.append(f"{kod} {opys}: {brak}")
    if not x.robocha:
        shutil.rmtree(rob, ignore_errors=True)
    if zbii:
        print(f"\nРегресійні приклади: збоїв {len(zbii)} — реліз не публікується.", file=sys.stderr)
        for z in zbii:
            print("  " + z, file=sys.stderr)
        sys.exit(1)
    print(f"\nРегресійні приклади: {len(PRYKLADY)} з {len(PRYKLADY)} і кількості — гаразд.")


if __name__ == "__main__":
    main()
