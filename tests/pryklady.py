#!/usr/bin/env python3
"""Регресійні приклади шару CELLAR: перевірка щойно зібраного індексу перед публікацією релізу shar-cellar.

Автор: В'ячеслав Плескач. 16.12.2026; галузі (P09, P10, пороги) — 18.12.2026; нуль і розширення (P11, P12), пороги розбору
нумерації — 20.12.2026 (аудит практики № 26, 34).

Запуск (у процесі «Збірка шару CELLAR», після кроку «Індекс»):
  python3 -I tests/pryklady.py --teka vydannia [--robocha /tmp/pryklady]
Повний індекс (процес «Збірка індексу Суду ЄС» приватного cjeu-indeks) — з --povnyi: файли cjeu-*.sqlite.gz,
додаткові приклади I01–I06 і пороги даних IUROPA.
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
            "slova": None, "sort": "vidpovidnist", "limit": 1000, "vyvid": None, "rezultat": None, "haluz": None,
            "znachennia": None}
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
    ("P09", "галузь «незалежність суддів»: C-64/16, C-585/18, C-791/19 (коди довідника й текст пунктів)",
     lambda: vyvid(cjeu.k_poshuk, a(sud="C", haluz="sudova_vlada", vid="2018-01-01", do="2021-12-31")),
     ["C-64/16", "C-585/18", "C-791/19"]),
    ("P10", "державна допомога — вид значення 1 (ст. 264 Угоди про асоціацію)",
     lambda: vyvid(cjeu.k_haluzi, a()),
     ["derzhavna_dopomoha", "1 — міжнародний договір України прямо відсилає"]),
    # аудит практики № 34 (20.12.2026): контрольований нуль — фраза без збігу, а ширший варіант (основи слів), який
    # cjeu.py пропонує за нуля, знаходить C-791/19 (на індексі 20.12.2026 — 36 рішень)
    ("P11", "нуль за фразою «disciplinary regimes for judges»",
     lambda: vyvid(cjeu.k_poshuk, a(sud="C", tekst='"disciplinary regimes for judges"')),
     ["Знайдено рішень: 0"]),
    ("P12", "розширення нуля P11: основи слів — C-791/19",
     lambda: vyvid(cjeu.k_poshuk, a(sud="C", tekst="disciplin* AND regim* AND judge*")),
     ["C-791/19", "C-204/21"]),
]

# Лише для повного індексу (CELLAR + IUROPA, приватний cjeu-indeks): --povnyi
PRYKLADY_POVNYI = [
    ("I01", "картка C-791/19: палата, суддя-доповідач і результат з IUROPA",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-791/19")),
     ["IUROPA: палата — Grand Chamber", "Prechal", "Процедури й результати: action for failure to fulfill obligations"]),
    ("I02", "картка C-585/18: національний суд запиту і тези IUROPA",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-585/18")),
     ["Запит: ", "Тези IUROPA (headnotes, "]),
    ("I03", "текст з IUROPA там, де в CELLAR його не було (C-134/15) і де був лише французький (C-937/19)",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-134/15")) + vyvid(cjeu.k_kartka, a(ident="C-937/19")),
     ["пп., англійською; текст — IUROPA"]),
    ("I04", "--slova шукає в тезах і ключових словах IUROPA, --rezultat",
     lambda: vyvid(cjeu.k_poshuk, a(sud="C", slova='"independence of judges"', rezultat="successful")),
     ["C-791/19"]),
    ("I05", "лінія практики від C-64/16: задоволені позови про невиконання зобов'язань, пункти зі згадкою",
     lambda: vyvid(cjeu.k_liniia, a(ident="C-64/16", hlybyna=1, bez_punktiv=False, provadzhennia="nevykonannia",
                                    rezultat="successful")),
     ["C-619/18", "C-192/18", "згадує C-64/16 у пп."]),
    ("I06", "рішення лише з IUROPA (у CELLAR і EUR-Lex немає): C-42/03",
     lambda: vyvid(cjeu.k_kartka, a(ident="C-42/03")),
     ["Запис лише з IUROPA", "curia.europa.eu"]),
]


def kilkosti_povnyi(m):
    zbii = []
    if m.get("zshyto", 0) < 24500:
        zbii.append(f"зшито з IUROPA {m.get('zshyto')} < 24 500")
    if m.get("tekst_stan", {}).get("ok", 0) < 24500:
        zbii.append(f"текст за пунктами {m.get('tekst_stan', {}).get('ok')} < 24 500")
    if m.get("tezy", 0) < 90000:
        zbii.append(f"тез {m.get('tezy')} < 90 000")
    if m.get("zapys", {}).get("iuropa", 0) < 200:
        zbii.append(f"рішень лише з IUROPA {m.get('zapys', {}).get('iuropa')} < 200")
    if m.get("skhema", 0) < 3:
        zbii.append(f"схема повного індексу {m.get('skhema')} < 3")
    return zbii


def kilkosti(m):
    """Кількості не мають просісти — інакше збірка, найімовірніше, щось загубила."""
    zbii = []
    if m.get("rishen", 0) < 25500:
        zbii.append(f"рішень {m.get('rishen')} < 25 500")
    if m.get("tekst_stan", {}).get("ok", 0) < 21000:
        zbii.append(f"текст за пунктами {m.get('tekst_stan', {}).get('ok')} < 21 000")
    if m.get("skhema", 0) < 3:
        zbii.append(f"схема індексу {m.get('skhema')} < 3")
    if m.get("bez_haluzi", 10 ** 6) > 2000:
        zbii.append(f"рішень без галузі {m.get('bez_haluzi')} > 2 000 (запит категорій CELLAR, імовірно, не вдався)")
    if m.get("haluzi", {}).get("sudova_vlada", 0) < 80:
        zbii.append(f"галузь sudova_vlada: {m.get('haluzi', {}).get('sudova_vlada')} < 80")
    rb = m.get("rozbir") or {}
    if m.get("skhema", 0) >= 4 and not m.get("iuropa_rishen"):
        # замір 20.12.2026 (аудит № 26): пропуск номерів без «…» — 279, повтор — 53 на ≈24 тис. текстів; різке зростання —
        # ознака зміни розмітки CELLAR чи збою розбору
        if rb.get("propusk", 0) > 1000:
            zbii.append(f"пропуск номерів пунктів без «…»: {rb.get('propusk')} > 1 000 (розбір, імовірно, зламався)")
        if rb.get("povtor", 0) > 300:
            zbii.append(f"повтор номера пункту: {rb.get('povtor')} > 300 (розбір, імовірно, зламався)")
    return zbii


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teka", required=True, help="тека з cellar-*.sqlite.gz і meta.json (вихід zbir.py indeks)")
    ap.add_argument("--robocha", help="куди розпакувати (за замовчуванням — тимчасова тека)")
    ap.add_argument("--povnyi", action="store_true",
                    help="повний індекс cjeu-*.sqlite.gz (приватний cjeu-indeks): ще приклади й пороги IUROPA")
    x = ap.parse_args()
    if x.povnyi:
        cjeu.FAILY = cjeu.FAILY_POVNYI
    rob = x.robocha or tempfile.mkdtemp(prefix="pryklady-")
    os.makedirs(rob, exist_ok=True)
    for k, n in cjeu.FAILY.items():
        with gzip.open(os.path.join(x.teka, n + ".gz"), "rb") as fi, open(os.path.join(rob, n), "wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)
    shutil.copy(os.path.join(x.teka, "meta.json"), os.path.join(rob, "meta.json"))
    cjeu.KESH = rob
    cjeu.onovyty = lambda *a_, **k_: cjeu.lok_meta()
    cjeu.potribni_punkty = lambda sudy: None
    mj = json.load(open(os.path.join(rob, "meta.json"), encoding="utf-8"))
    zbii = [f"K00 кількості: {z}" for z in kilkosti(mj) + (kilkosti_povnyi(mj) if x.povnyi else [])]
    nabir = PRYKLADY + (PRYKLADY_POVNYI if x.povnyi else [])
    for kod, opys, f, ochik in nabir:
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
    print(f"\nРегресійні приклади: {len(nabir)} з {len(nabir)} і кількості — гаразд.")


if __name__ == "__main__":
    main()
