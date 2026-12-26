#!/usr/bin/env python3
"""Пошук практики Суду ЄС і Загального суду в індексі шару CELLAR (скіл «praktyka-cjeu»).

Автор: В'ячеслав Плескач
Версія 1.0.0 (16.12.2026): перша версія — indeks, poshuk (метадані й текст пунктів), novi, kartka, tekst,
posylannia, kody, zhyvo, eurlex; реєстр .xlsx / .tsv.
Версія 1.1.0 (16.12.2026): повний індекс (CELLAR + IUROPA) з приватного cjeu-indeks, коли є доступ (gh) —
палата й склад суду, процедури й результати, тези, ключові слова IUROPA, національний суд запиту, посилання IUROPA,
тексти IUROPA там, де в CELLAR лише резюме чи французька; --rezultat; без доступу — шар CELLAR, як раніше.
Версія 1.1.1 (17.12.2026): процедура без результату (преюдиційні запити) — без «: None».
Версія 1.2.0 (17.12.2026): liniia — лінія практики від ключового рішення (хто посилається, хронологічно, з результатом,
складом і пунктами, де згадано ключову справу; другий рівень; фільтри; реєстр); poshuk --sort posylannia; рішення лише
з IUROPA (zapys = 'iuropa') — посилання на InfoCuria; позначка розбіжності судді-доповідача CELLAR / IUROPA.
Версія 1.3.0 (17.12.2026): галузі права (індекс схеми 3: коди довідника практики й предметної галузі CELLAR, ознаки
змісту) і значення для України — фільтри --haluz, --znachennia, команда haluzi, рядки в kartka й колонки реєстру.
Версія 1.3.1 (18.12.2026): meta.json релізу перевіряється не рідше ніж раз на 10 хв (було — раз на 6 год), тож індекс,
перезібраний того самого дня, підхоплюється одразу; межа — змінна CJEU_PEREVIRKA_KHV (хвилини, 0 — щоразу).
Версія 1.5.0 (20.12.2026, аудит «Судова практика у документах ВРП», етап 4):
  № 26 — стан розбору нумерації (пропуск номерів без «…», повтор) у kartka, tekst і реєстрі; резолютивна частина повністю;
  № 28 — спосіб зшивки з IUROPA (ECLI / CELEX / номер справи), кількість записів IUROPA на CELEX і розбіжність
         судді-доповідача — у kartka, консолі й обох реєстрах (колонки zviazok_iuropa, konflikt);
  № 29 — повнота переліку й стан звірки з EUR-Lex у підписі й indeks;
  № 31 — колонка dani (CELLAR чи CELLAR + IUROPA) і джерело повного індексу в реєстрі;
  № 32 — SHA-256 обов'язковий для кожного файла релізу; локальний файл перевіряється на зміну; новий комплект
         активується лише після перевірки всіх завантажених частин (інакше — попередній);
  № 33 — один клієнт на домен (zhyvo): пауза перед кожним запитом, включно з файлами після HTTP 300, обмежені повтори
         на 429/5xx (Retry-After), зупинка на блокуванні, кеш на 24 год;
  № 34 — нуль збігів у тексті пунктів: окремо «текстів у вибірці немає» і «тексти є, збігів немає» та кількості за
         ширшими варіантами запиту.

Індекс (SQLite + FTS5) збирає публічний репозиторій viacheslavpleskach-cpu/cjeu-cellar (процес «Збірка шару
CELLAR») і публікує в релізі «shar-cellar»; скрипт сам завантажує його в ~/.cache/cjeu (CJEU_CACHE) і далі працює
локально. Метадані (≈80 МБ) — одразу; тексти пунктів (≈700 МБ на кожен суд) — при першій потребі, окремо для
Суду (C) і Загального суду (T). Повний індекс з даними IUROPA (реліз «indeks» приватного cjeu-indeks) береться, якщо
gh має доступ до цього репозиторію (у чаті — після add_repo для читання); вибір — CJEU_DZHERELO або --dzherelo
auto|povnyi|cellar (за замовчуванням auto). Дані IUROPA — CC BY-NC-SA 4.0: лише некомерційне використання.

Джерело даних: Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз; тексти рішень —
Суд Європейського Союзу. Неофіційна копія; тексти розбито на пункти, зміст не змінено; актуальні тексти —
EUR-Lex (посилання в kartka).

Команди:
  indeks [--onovyty] [--punkty C,T]          стан індексу; завантажити або оновити (--punkty — і тексти пунктів)
  poshuk [фільтри] [--vyvid r.xlsx|r.tsv]    вибірка рішень за метаданими (--slova) і текстом пунктів (--tekst)
  novi --z РРРР-ММ-ДД [--do …] [фільтри]     рішення, ухвалені з дати (включно) до дати (не включно)
  kartka <справа | ECLI | CELEX>             реквізити, склад, ключові слова, рубрики, резолютивна частина, посилання
  tekst <справа> [--punkty 120-140,150] [--shukaty "фраза"] [--kontekst 1] [--rezoliutyvna] [--vyvid f.txt]
                                             дослівні пункти з номерами
  posylannia <справа> [--napriam vykhidni|vkhidni|obydva] [--hlybyna 1|2] [--limit 40]
                                             на що посилається рішення і які рішення посилаються на нього
  kody                                       коди складу суду й видів провадження з українськими назвами
  zhyvo <справа | CELEX> [--mova eng|fra] [--shukaty "фраза"] [--vyvid f.txt]
                                             рішення напряму з CELLAR (якого ще немає в індексі)
  eurlex "<запит EUR-Lex>" [--storinok 1] [--rozmir 20] [--mova en]
                                             пошук у вебсервісі EUR-Lex через процес «Пошук EUR-Lex» (потрібен gh
                                             з доступом до репозиторію cjeu-cellar; ліміт — 1 000 викликів на добу)

Фільтри poshuk/novi: --tekst (FTS5 у пунктах: "фраза", AND, OR, NOT, NEAR(a b, 10), префікс*), --slova (FTS5 у назві,
сторонах, ключових словах і рубриках), --sud C|T, --vid/--do (дата рішення), --sklad (velyka, povnyi, rozshyrena,
номер палати чи код), --provadzhennia (preiudytsiine, nevykonannia, skasuvannia, apeliatsiia, shkoda, sluzhba чи
код), --derzhava POL,HUN, --dopovidach, --gen-advokat, --rubryka, --storona, --vytiah, --limit, --sort; лише в повному
індексі — --rezultat (successful, unfounded, inadmissible, …), а --slova шукає й у тезах і ключових словах IUROPA.
Версія 1.5.7 (26.12.2026; зовнішній аудит СДІ, другий раунд): zhyvo каже «документа немає в індексі» лише після перевірки локальної
копії індексу; якщо документ там є — радить tekst і kartka, якщо копії немає — що не перевірено. Раніше — завжди «немає».
Версія 1.5.6 (24.12.2026; повний аудит 23.12.2026, № 25, 27): прізвища суддів, що стоять у тексті одразу після резолютивної
частини, більше не показуються як її кінець (6686 рішень з 25 440); --punkty приймає тире («134–136») і «п. 134», а
нерозпізнане — помилка з поясненням, а не ValueError.
Версія 1.5.5 (22.12.2026; самоперевірка після аудиту практики): після невдалої активації нового випуску кожен запуск
попереджає, що індекс старий (раніше наступні запуски — мовчки); meta.json випуску не того типу — попередній комплект, а не
AttributeError; кеш zhyvo — тимчасовий файл свій у кожного процесу, обрізаний файл — як відсутній.
Версія 1.5.4 (22.12.2026; рецензія раунду 5, Н25 — патч аудитора): lokalni.json, що містить не словник (список, null, рядок,
число), — як відсутній; раніше — AttributeError.
Версія 1.5.3 (22.12.2026; аудит практики, пакет раунду 5): порожній чи обрізаний meta.json у кеші (втрата живлення) — комплект
звіряється й за потреби завантажується знову, без мережі — відмова; раніше кожна команда падала, доки кеш не вилучать вручну.
Версія 1.5.2 (21.12.2026; аудит практики, пакет раунду 5): кілька одночасних процесів — замок кешу: один завантажує,
інші чекають і беруть готове (раніше з чотирьох одночасних перших запусків три падали, а читач міг дістати частини різних
випусків).
Версія 1.5.1 (21.12.2026; рецензія раунду 4 аудиту практики, Н16): локальний файл без SHA-256 самого файла (стан до 1.5.0 —
лише SHA архіву) або без очікуваного SHA архіву з маніфесту не вважається перевіреним — завантажується знову.
"""
import argparse
import contextlib
import csv
import datetime as dt
import gzip
import hashlib
import html
import json
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

VERSIIA = "1.5.7"
REPO = "viacheslavpleskach-cpu/cjeu-cellar"
RELIZ = f"https://github.com/{REPO}/releases/download/shar-cellar"
UA = "SDI-cjeu/1.0"
KESH = os.path.expanduser(os.environ.get("CJEU_CACHE", "~/.cache/cjeu"))
SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
CELEX_URL = "https://publications.europa.eu/resource/celex/"
EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:"
CURIA = "https://curia.europa.eu/juris/liste.jsf?num="


def url_rishennia(r):
    """EUR-Lex за CELEX; для рішень лише з IUROPA (у CELLAR і EUR-Lex їх немає) — InfoCuria за номером справи."""
    if "zapys" in r.keys() and r["zapys"] == "iuropa":
        return CURIA + r["sprava"]
    return EURLEX + r["celex"]
FAILY = {"meta": "cellar-meta.sqlite", "C": "cellar-punkty-C.sqlite", "T": "cellar-punkty-T.sqlite"}
FAILY_CELLAR = FAILY
FAILY_POVNYI = {"meta": "cjeu-meta.sqlite", "C": "cjeu-punkty-C.sqlite", "T": "cjeu-punkty-T.sqlite"}
REPO_POVNYI = "viacheslavpleskach-cpu/cjeu-indeks"
TEG_POVNYI = "indeks"
REZHYM = None  # 'povnyi' (CELLAR + IUROPA) або 'cellar'; обирає vybraty_rezhym()

PORIADKOVI = {1: "перша", 2: "друга", 3: "третя", 4: "четверта", 5: "п'ята", 6: "шоста", 7: "сьома", 8: "восьма",
              9: "дев'ята", 10: "десята"}
SKLAD_OKREMI = {
    "CHAMB_GD_C": "Велика палата", "CHAMB_GD_T": "Велика палата", "FULL_COURT_C": "повний склад",
    "FULL_COURT_T": "повний склад", "JUDGE_SINGL_T": "суддя одноособово", "JUDGE_SINGL": "суддя одноособово",
    "CHAMB_APPEAL_T": "апеляційна палата", "CHAMB_INTERM_T": "проміжна палата",
    "CHAMB_PREL_RUL_T": "палата з преюдиційних питань",
}
PROVADZHENNIA = {
    "REFER_PREL": "преюдиційне звернення", "REFER_PREL_URG": "термінова преюдиційна процедура",
    "ACTION_ANNU": "позов про скасування", "ACTION_FAIL_OBLIG": "позов про невиконання зобов'язань державою",
    "ACTION_FAIL_ACT": "позов щодо бездіяльності", "ACTION_DAM": "позов про відшкодування шкоди",
    "ACTION_STAFF": "спір публічної служби", "ACTION_SANC": "оскарження штрафних санкцій",
    "APPEAL": "апеляція", "APPL_AID": "заява про правову допомогу", "APPL_COST": "заява щодо витрат",
    "APPL_INTERP": "заява про тлумачення рішення", "APPL_INTV": "заява про вступ у справу",
    "APPL_MEAS_INQ": "заява про заходи розслідування", "APPL_REV": "заява про перегляд рішення",
    "APPL_SUSP_ADP": "заява про зупинення чи тимчасові заходи", "CLAUSE_ARB": "арбітражне застереження",
    "JUDG_REF_BACK": "розгляд після повернення справи", "OPPO": "заперечення проти рішення",
    "RESP_MEMB": "спір щодо членів інституцій", "REVIEW": "перегляд (review)",
}
ALIAS_PROV = [("preiud", "REFER_PREL"), ("преюд", "REFER_PREL"), ("nevykon", "ACTION_FAIL_OBLIG"),
              ("невикон", "ACTION_FAIL_OBLIG"), ("skasuv", "ACTION_ANNU"), ("скасув", "ACTION_ANNU"),
              ("apel", "APPEAL"), ("апел", "APPEAL"), ("shkod", "ACTION_DAM"), ("шкод", "ACTION_DAM"),
              ("sluzhb", "ACTION_STAFF"), ("служб", "ACTION_STAFF"), ("bezdiial", "ACTION_FAIL_ACT"),
              ("бездіял", "ACTION_FAIL_ACT")]
ALIAS_SKLAD = [("velyk", "CHAMB_GD"), ("велик", "CHAMB_GD"), ("gd", "CHAMB_GD"), ("povn", "FULL_COURT"),
               ("повн", "FULL_COURT"), ("rozshyr", "CHAMB_EXTD"), ("розшир", "CHAMB_EXTD"),
               ("odnoos", "JUDGE_SINGL"), ("одноос", "JUDGE_SINGL"), ("apel", "CHAMB_APPEAL"), ("апел", "CHAMB_APPEAL")]
VYD_CELEX = {"CJ": "рішення Суду", "TJ": "рішення Загального суду", "FJ": "рішення Трибуналу публічної служби",
             "CO": "ухвала Суду", "TO": "ухвала Загального суду", "FO": "ухвала Трибуналу публічної служби",
             "CC": "висновок генерального адвоката", "CV": "висновок Суду (opinion)", "CP": "позиція генерального адвоката",
             "CS": "рішення про арешт майна", "CT": "третя особа (заперечення)", "CD": "рішення (decision)",
             "CX": "ухвала (decision)", "TT": "рішення ЗС (третя особа)", "CA": "повідомлення (communication)",
             "TA": "повідомлення ЗС (communication)", "CN": "повідомлення про нову справу", "TN": "повідомлення про нову справу (ЗС)"}
DZHERELO = ("Джерело: Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз; тексти рішень — "
            "Суд Європейського Союзу. Неофіційна копія (тексти розбито на пункти, зміст не змінено); "
            "автентичні тексти — EUR-Lex.")


DZHERELO_POVNYI = ("Джерела: Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз; IUROPA CJEU "
                   "Database (iuropa.org), CC BY-NC-SA 4.0 — лише некомерційне використання; дані IUROPA не переносити "
                   "в публічні репозиторії, на Judex чи в sdi-tools. Неофіційна копія; автентичні тексти — EUR-Lex.")
DANI_POVNYI = "CELLAR + IUROPA (CC BY-NC-SA 4.0; не для публічних виходів)"


def dzherelo(m=None):
    """Рядок джерела для виводу: у повному індексі — з даними IUROPA та їхньою ліцензією (аудит № 31)."""
    if REZHYM == "povnyi" or (m or {}).get("iuropa_rishen"):
        return DZHERELO_POVNYI
    return DZHERELO


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------- індекс ----------
def shliakh(k):
    return os.path.join(KESH, FAILY[k])


def perevir_meta(m):
    """→ m, якщо meta.json випуску має очікувану будову; інакше ValueError. До 1.5.5 рядок, число чи список замість словника
    (або всередині «fajly») давали AttributeError замість роботи з попереднім цілим комплектом."""
    if not isinstance(m, dict) or not m:
        raise ValueError("meta.json випуску — порожній або не словник")
    f = m.get("fajly", {})
    if not isinstance(f, dict) or not all(isinstance(x, dict) for x in f.values()):
        raise ValueError("у meta.json випуску «fajly» — не словник словників")
    if not isinstance(m.get("zibrano", ""), str) or not all(isinstance(x.get("bait", 0), (int, float)) for x in f.values()):
        raise ValueError("у meta.json випуску дата збирання чи розмір — не того типу")
    return m


def lok_meta():
    """meta.json локального комплекту; None — файла немає або він зіпсований (порожній чи обрізаний після втрати живлення):
    тоді комплект завантажується знову, а без мережі — відмова."""
    try:
        with open(os.path.join(KESH, "meta.json"), encoding="utf-8") as f:
            return perevir_meta(json.load(f))
    except (FileNotFoundError, ValueError):
        return None


def zapyt_url(url, headers=None, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def vybraty_rezhym():
    """Повний індекс (приватний cjeu-indeks, потрібен gh з доступом) чи шар CELLAR; рішення кешується на 6 год."""
    global REZHYM, FAILY, KESH
    if REZHYM:
        return REZHYM
    zapyt = os.environ.get("CJEU_DZHERELO", "auto").strip().lower()
    os.makedirs(KESH, exist_ok=True)
    kesh_r = os.path.join(KESH, "rezhym.json")
    r = "cellar"
    if zapyt in ("povnyi", "auto"):
        try:
            k = json.load(open(kesh_r, encoding="utf-8"))
            if zapyt == "auto" and time.time() - k.get("chas", 0) < 6 * 3600:
                r = k["rezhym"]
            else:
                raise ValueError
        except Exception:  # noqa: BLE001
            try:
                if not shutil.which("gh"):
                    raise RuntimeError("немає gh (GitHub CLI)")
                gh("api", f"repos/{REPO_POVNYI}/releases/tags/{TEG_POVNYI}", "--jq", ".id")
                r = "povnyi"
            except Exception as e:  # noqa: BLE001
                if zapyt == "povnyi":
                    raise SystemExit(f"Повний індекс (реліз «{TEG_POVNYI}» репозиторію {REPO_POVNYI}) недоступний: "
                                     f"{str(e)[:200]}. Потрібен gh з доступом до приватного репозиторію (у чаті — "
                                     "add_repo для читання); інакше — CJEU_DZHERELO=cellar.")
                log("Повний індекс із даними IUROPA недоступний (немає доступу до cjeu-indeks) — працюю з шаром CELLAR.")
            json.dump({"rezhym": r, "chas": time.time()}, open(kesh_r, "w", encoding="utf-8"))
    if r == "povnyi":
        FAILY = FAILY_POVNYI
        KESH = os.path.join(KESH, "povnyi")
        os.makedirs(KESH, exist_ok=True)
    REZHYM = r
    return r


def aktyvy_povnyi():
    """Назва файла релізу «indeks» → id (для завантаження через gh api)."""
    t = gh("api", f"repos/{REPO_POVNYI}/releases/tags/{TEG_POVNYI}", "--jq", r'.assets[] | "\(.id) \(.name)"')
    return {n: i for i, n in (x.split(" ", 1) for x in t.split("\n") if " " in x)}


def vidkryty_aktyv(nazva, kintsevyi):
    """Завантажує файл релізу у kintsevyi: шар CELLAR — за публічним посиланням, повний індекс — через gh api."""
    if REZHYM == "povnyi":
        aid = aktyvy_povnyi().get(nazva)
        if not aid:
            raise RuntimeError(f"у релізі «{TEG_POVNYI}» немає файла {nazva}")
        with open(kintsevyi, "wb") as f:
            r = subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"repos/{REPO_POVNYI}/releases/assets/{aid}"], stdout=f, stderr=subprocess.PIPE)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "replace")[:300])
        return
    with zapyt_url(f"{RELIZ}/{nazva}", timeout=1800) as r, open(kintsevyi, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


class KomplektNeAktyvovano(Exception):
    """Новий комплект файлів релізу не перевірено — не активується (лишається попередній)."""


def sha_failu(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def vidbytok(p):
    st = os.stat(p)
    return [st.st_size, st.st_mtime_ns]


def zavantazhyty_gz(nazva, ochikuvanyi_sha, kintsevyi):
    """Завантажує <nazva>.gz із релізу, перевіряє SHA-256 і розпаковує в kintsevyi (тимчасовий файл комплекту —
    активує onovyty). Без очікуваного SHA-256 файл не береться (аудит № 32: раніше перевірка тоді пропускалася)."""
    if not ochikuvanyi_sha:
        raise KomplektNeAktyvovano(f"у meta.json релізу немає SHA-256 для {nazva}.gz")
    gz = kintsevyi + ".gz.tmp"
    try:
        vidkryty_aktyv(f"{nazva}.gz", gz)
        if sha_failu(gz) != ochikuvanyi_sha:
            raise KomplektNeAktyvovano(f"файл {nazva}.gz пошкоджено під час завантаження (SHA-256 не збігається)")
        with gzip.open(gz, "rb") as fi, open(kintsevyi + ".tmp", "wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)
        os.replace(kintsevyi + ".tmp", kintsevyi)
    finally:
        for x in (gz, kintsevyi + ".tmp"):
            if os.path.exists(x):
                os.remove(x)


def lok_stan():
    """Стан файлів, що справді лежать у кеші: {файл.gz: {sha256_gz, sha256 (розпакованого), vidbytok}};
    до 1.5.0 — лише рядок SHA-256 .gz."""
    p = os.path.join(KESH, "lokalni.json")
    try:
        with open(p, encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def zapysaty_stan(st):
    tmp = os.path.join(KESH, f"lokalni.json.{os.getpid()}.tmp")   # спільний замок можуть тримати кілька процесів
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, os.path.join(KESH, "lokalni.json"))


def sha_relizu(m, k):
    return ((m or {}).get("fajly", {}).get(FAILY[k] + ".gz") or {}).get("sha256")


def lok_tsilyi(k, ochikuvanyi_gz=None):
    """Локальний файл k (meta, C, T) цілий і належить комплекту з ochikuvanyi_gz: SHA-256 розпакованого файла збігається
    із записаним під час завантаження (перераховується, коли змінилися розмір чи час зміни). Аудит № 32."""
    p, n = shliakh(k), FAILY[k] + ".gz"
    if not os.path.exists(p):
        return False
    st = lok_stan()
    z = st.get(n)
    # Старий запис зі SHA лише архіву не підтверджує поточних локальних байтів.
    if not isinstance(z, dict) or not z.get("sha256"):
        return False
    if not ochikuvanyi_gz or z.get("sha256_gz") != ochikuvanyi_gz:
        return False
    if z.get("vidbytok") == vidbytok(p):
        return True
    if sha_failu(p) != z["sha256"]:
        log(f"Локальний файл {FAILY[k]} змінено після завантаження (SHA-256 інший) — буде завантажено знову.")
        return False
    z["vidbytok"] = vidbytok(p)
    zapysaty_stan(st)
    return True


def mezha_perevirky():
    """Скільки секунд вважати meta.json релізу свіжим (CJEU_PEREVIRKA_KHV, хвилини; типово 10)."""
    try:
        return max(0.0, float(os.environ.get("CJEU_PEREVIRKA_KHV", "10"))) * 60
    except ValueError:
        return 600.0


_zamok_keshu = None        # (шлях, відкритий файл) — замок кешу цього процесу


def zamknuty(vykliuchnyi=False, strok=900):
    """Замок кешу між процесами (fcntl.flock на {KESH}/.zamok). Спільний тримається до кінця процесу: поки він читає бази,
    інший процес не замінить комплект; виключний — на час завантаження й заміни. Невдала зміна замка звільняє
    попередній (flock), тож два процеси, що чекають виключного, один одного не блокують. Без fcntl (Windows) — без замка."""
    global _zamok_keshu
    try:
        import fcntl
    except ImportError:
        return
    p = os.path.join(KESH, ".zamok")
    if _zamok_keshu is None or _zamok_keshu[0] != p:
        if _zamok_keshu:
            _zamok_keshu[1].close()
        _zamok_keshu = (p, open(p, "a+b"))
    kinets, skazano = time.time() + strok, False
    while True:
        try:
            fcntl.flock(_zamok_keshu[1], (fcntl.LOCK_EX if vykliuchnyi else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            return
        except OSError:
            if time.time() > kinets:
                raise SystemExit(f"Кеш індексу {KESH} понад {strok // 60} хв зайнятий іншим процесом — дію зупинено; дочекайтеся "
                                 "його завершення й повторіть.")
            if not skazano:
                log("Чекаю: індекс оновлює або читає інший процес…")
                skazano = True
            time.sleep(0.1)


def onovyty(prymusovo=False, punkty=(), tykho=False):
    """Метадані — завжди; тексти пунктів — лише для судів із punkty ('C', 'T'). Повертає meta.json релізу. Перевірка й
    оновлення — під замком кешу; після повернення процес тримає спільний замок (1.5.2)."""
    vybraty_rezhym()
    os.makedirs(KESH, exist_ok=True)
    zamknuty()
    perev, m = os.path.join(KESH, ".perevireno"), lok_meta()
    if not prymusovo and m and os.path.exists(perev) and time.time() - os.path.getmtime(perev) < mezha_perevirky() and \
            all(lok_tsilyi(k, sha_relizu(m, k)) for k in ["meta", *punkty]):
        return m
    zamknuty(True)      # інший процес міг щойно оновити індекс — _onovyty перевіряє все спочатку
    try:
        return _onovyty(prymusovo, punkty, tykho)
    finally:
        zamknuty()


def _onovyty(prymusovo=False, punkty=(), tykho=False):
    global REZHYM, FAILY, KESH
    perev = os.path.join(KESH, ".perevireno")
    m = lok_meta()
    svizhe = m and os.path.exists(perev) and time.time() - os.path.getmtime(perev) < mezha_perevirky()
    m_novyi = None
    if prymusovo or not svizhe or not os.path.exists(shliakh("meta")) or not lok_tsilyi("meta", sha_relizu(m, "meta")):
        try:
            tmp = os.path.join(KESH, "meta.json.tmp")
            vidkryty_aktyv("meta.json", tmp)
            with open(tmp, encoding="utf-8") as f:
                m_novyi = perevir_meta(json.load(f))
            os.remove(tmp)
        except Exception as e:  # noqa: BLE001
            if REZHYM == "povnyi" and (not os.path.exists(shliakh("meta")) or not m) and \
                    os.environ.get("CJEU_DZHERELO", "auto").lower() != "povnyi":
                log(f"Повний індекс недоступний ({str(e)[:150]}) — працюю з шаром CELLAR.")
                REZHYM, FAILY, KESH = "cellar", FAILY_CELLAR, os.path.dirname(KESH)
                json.dump({"rezhym": "cellar", "chas": time.time()},
                          open(os.path.join(KESH, "rezhym.json"), "w", encoding="utf-8"))
                return onovyty(prymusovo, punkty, tykho)
            if not os.path.exists(shliakh("meta")) or not m:
                raise SystemExit(f"Реліз індексу недоступний ({e}), локального індексу немає. Назвіть користувачу "
                                 "дію (завантаження релізу shar-cellar з github.com) і причину; обхідних шляхів не шукати.")
            if not tykho:
                log(f"Реліз індексу недоступний ({e}); працюю з локальним індексом.")
    rez = aktyvuvaty(m_novyi or m, m if m_novyi else None, punkty, tykho)
    if m_novyi:         # позначка «перевірено» — лише коли новий комплект активовано (1.5.5): інакше наступні запуски
        if rez is m_novyi:                              # читали б попередній без попередження
            open(perev, "w").close()
        elif os.path.exists(perev):
            os.remove(perev)
    return rez


def aktyvuvaty(m, m_staryi, punkty, tykho=False):
    """Завантажує частини комплекту m, яких бракує чи які змінено, і лише коли всі перевірено — заміняє файли й
    meta.json (аудит № 32: раніше meta.json релізу записувався до завантаження файлів, а пошкоджений чи
    незавантажений файл лишав змішаний комплект). За збою — попередній комплект, якщо він цілий."""
    novi = {}
    try:
        bez_khesha = [FAILY[k] + ".gz" for k in ["meta", *punkty] if not sha_relizu(m, k)]
        if bez_khesha:
            raise KomplektNeAktyvovano(f"у meta.json релізу немає SHA-256 для {', '.join(bez_khesha)}")
        potreba = [k for k in ["meta", *punkty] if not lok_tsilyi(k, sha_relizu(m, k))]
        for k in potreba:
            info = m.get("fajly", {}).get(FAILY[k] + ".gz") or {}
            log(f"Завантажую {FAILY[k]} від {m.get('zibrano', '?')[:10]} ({info.get('bait', 0) / 1e6:.0f} МБ; одноразово)…")
            novi[k] = shliakh(k) + ".novyi"
            zavantazhyty_gz(FAILY[k], info.get("sha256"), novi[k])
    except (KomplektNeAktyvovano, RuntimeError, OSError, urllib.error.URLError, ValueError) as e:
        for x in novi.values():
            if os.path.exists(x):
                os.remove(x)
        stari_tsili = m_staryi and all(lok_tsilyi(k, sha_relizu(m_staryi, k)) for k in ["meta", *punkty])
        if stari_tsili:
            log(f"Новий комплект індексу від {m.get('zibrano', '?')[:10]} не активовано ({e}); працюю з попереднім "
                    f"від {m_staryi.get('zibrano', '?')[:10]}.")
            return m_staryi
        raise SystemExit(f"Індекс не завантажено: {e}. Назвіть користувачу дію (завантаження релізу) і причину; "
                         "обхідних шляхів не шукати.")
    st = lok_stan()
    for k, tmp in novi.items():
        os.replace(tmp, shliakh(k))
        st[FAILY[k] + ".gz"] = {"sha256_gz": sha_relizu(m, k), "sha256": sha_failu(shliakh(k)),
                                "vidbytok": vidbytok(shliakh(k))}
    zapysaty_stan(st)
    tmp = os.path.join(KESH, "meta.json.tmp")
    json.dump(m, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(KESH, "meta.json"))
    return m


def potribni_punkty(sudy):
    """Гарантує локальні тексти пунктів для судів sudy, актуальні щодо meta.json релізу й не змінені локально."""
    m = lok_meta() or {}
    zastari = [s for s in sudy if not lok_tsilyi(s, sha_relizu(m, s))]
    if zastari:
        onovyty(punkty=tuple(zastari))
        if m and (lok_meta() or {}).get("fajly") != m.get("fajly"):   # база метаданих уже відкрита — вона з попереднього
            raise SystemExit("Індекс щойно оновлено (новий випуск) — повторіть команду.")


def vik(m):
    try:
        return (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(m["zibrano"].replace("Z", "+00:00"))).days
    except Exception:  # noqa: BLE001
        return None


def pidpys(m):
    v = vik(m)
    if m.get("iuropa_rishen"):
        s = (f"Повний індекс (CELLAR + IUROPA) від {m.get('zibrano', '?')[:10]} (останнє рішення — "
             f"{data_ua(m.get('ostannia_data_rishennia', ''))}; дані IUROPA — до {data_ua(m.get('iuropa_ostannia_data', ''))})")
    else:
        s = f"Індекс шару CELLAR від {m.get('zibrano', '?')[:10]} (останнє рішення — {data_ua(m.get('ostannia_data_rishennia', ''))})"
    if v is not None and v > 10:
        s += f"; УВАГА: індекс старший за 10 днів ({v} дн.) — найсвіжіших рішень може не бути (zhyvo)"
    s += povnota_tekst(m)
    return s


def povnota_tekst(m):
    """Застереження про повноту (аудит № 29): перелік зі збереженими записами попереднього й стан звірки з EUR-Lex."""
    dod = []
    pr = ((m or {}).get("povnota") or {}).get("perelik") or {}
    if pr and not pr.get("povne", True):
        dod.append(f"перелік неповний — {pr.get('zbereheno_z_poperednoho', '?')} рішень цього разу не повернув SPARQL "
                   "(збережено з попереднього переліку)")
    z = (m or {}).get("zvirka_eurlex")
    if isinstance(z, dict) and z.get("stan") == "ne_perevireno":
        dod.append("повноту за EUR-Lex не перевірено" + (f" ({z['prychyna']})" if z.get("prychyna") else ""))
    elif isinstance(z, dict) and z.get("obirvano"):
        dod.append(f"звірку з EUR-Lex обірвано ({z['obirvano']})")
    elif isinstance(z, dict) and any(isinstance(d, dict) and (d.get("lyshe_eurlex") or d.get("lyshe_cellar"))
                                     for d in z.values()):
        dod.append("звірка з EUR-Lex: є розбіжності (indeks)")
    return ("; УВАГА: " + "; ".join(dod)) if dod else ""


def perevirka_haluzei(con, a):
    if (getattr(a, "haluz", None) or getattr(a, "znachennia", None)) and not ye_kolonka(con, "rishennia", "haluzi"):
        raise SystemExit("--haluz і --znachennia потребують індексу схеми 3 (галузі) — оновіть індекс: indeks --onovyty")


def zjednannia():
    m = onovyty()
    con = sqlite3.connect(shliakh("meta"))
    con.row_factory = sqlite3.Row
    nazvy_haluzei(con)
    return con, m


def ye_kolonka(con, tablytsia, kolonka, schema="main"):
    return any(r[1] == kolonka for r in con.execute(f"PRAGMA {schema}.table_info({tablytsia})"))


def ye_iuropa(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'iuropa'").fetchone() is not None


def rezultat_ua(con, celex):
    return "; ".join(f"{p}: {r}" if r else p for p, r in con.execute(  # у преюдиційних результату немає
        "SELECT protsedura, rezultat FROM rezultaty WHERE celex = ? ORDER BY nomer", (celex,)))


# ---------- допоміжні ----------
def data_ua(d):
    try:
        return dt.date.fromisoformat((d or "")[:10]).strftime("%d.%m.%Y")
    except Exception:  # noqa: BLE001
        return d or ""


def sklad_ua(kody):
    rez = []
    for k in (kody or "").split("|"):
        if not k:
            continue
        if k in SKLAD_OKREMI:
            rez.append(SKLAD_OKREMI[k])
            continue
        m = re.match(r"CHAMB_(EXTD_)?(\d+)_[CT]$", k)
        if m:
            rez.append(f"{PORIADKOVI.get(int(m.group(2)), m.group(2))} {'розширена ' if m.group(1) else ''}палата")
        else:
            rez.append(k)
    return ", ".join(rez)


def prov_ua(kody):
    return ", ".join(PROVADZHENNIA.get(k, k) for k in (kody or "").split("|") if k)


def sprava_z_celex(c):
    m = re.match(r"6(\d{4})([A-Z]{2})(\d{4})", c or "")
    if not m:
        return c
    return f"{m.group(2)[0]}-{int(m.group(3))}/{m.group(1)[2:]}"


def norm_sprava(s):
    s = (s or "").strip().replace("‑", "-").replace("‐", "-").replace("–", "-").replace("‒", "-")
    m = re.match(r"^(?:(?:case|справа)\s+)?([CTcтТСс])?\s*-?\s*(\d{1,4})\s*/\s*(\d{2})(?:\s*P)?$", s, re.I)
    if not m:
        return None
    lit = (m.group(1) or "").upper().replace("С", "C").replace("Т", "T")
    return [f"{l}-{int(m.group(2))}/{m.group(3)}" for l in ([lit] if lit else ["C", "T"])]


def znaity(con, ident):
    """Рядки rishennia за номером справи, ECLI чи CELEX (номер — і серед об'єднаних справ, якщо індекс їх має)."""
    ident = (ident or "").strip()
    if re.match(r"^6\d{4}[A-Z]{2}\d{4}", ident, re.I):
        return con.execute("SELECT * FROM rishennia WHERE celex = ?", (ident.upper(),)).fetchall()
    if ident.upper().startswith("ECLI:"):
        return con.execute("SELECT * FROM rishennia WHERE ecli = ?", (ident.upper(),)).fetchall()
    nomery = norm_sprava(ident)
    if not nomery:
        raise SystemExit(f"Не розпізнано номер справи, ECLI чи CELEX: {ident!r} (приклад: C-791/19, ECLI:EU:C:2021:596, 62019CJ0791)")
    rez = []
    for n in nomery:
        rez += con.execute("SELECT * FROM rishennia WHERE sprava = ? ORDER BY celex", (n,)).fetchall()
        if ye_kolonka(con, "rishennia", "spravy"):
            rez += [r for r in con.execute("SELECT * FROM rishennia WHERE spravy LIKE ? ORDER BY celex", (f"%|{n}|%",))
                    if r["celex"] not in {x["celex"] for x in rez}]
    return rez


def odne(con, ident):
    rr = znaity(con, ident)
    if not rr:
        dod = "" if ye_kolonka(con, "rishennia", "spravy") else (
            " (індекс ще без номерів об'єднаних справ: якщо це не основний номер, шукайте за основним або --storona)")
        raise SystemExit(f"Рішення {ident} в індексі немає{dod}. Якщо воно свіже чи це ухвала або висновок генерального "
                         f"адвоката (поза обсягом індексу) — zhyvo або EUR-Lex.")
    if len(rr) > 1:
        log(f"За {ident} — {len(rr)} рішень; показано перше. Решта: " +
            "; ".join(f"{r['celex']} ({data_ua(r['data'])})" for r in rr[1:]))
    return rr[0]


def stan_tekstu(r):
    s = {"ok": "текст за пунктами", "reziume": "лише резюме (повний текст — мовою провадження)",
         "nema": "тексту англійською чи французькою немає", "pomylka": "текст тимчасово недоступний (помилка сервера)",
         "ne_zavantazheno": "текст ще не завантажено"}.get(r["tekst_stan"], r["tekst_stan"])
    if r["tekst_stan"] == "ok":
        s += f" ({r['k_punktiv']} пп., {'англійською' if r['tekst_mova'] == 'eng' else 'французькою'}"
        s += "; текст — IUROPA)" if "tekst_dzherelo" in r.keys() and r["tekst_dzherelo"] == "iuropa" else ")"
    if r["vytiah"]:
        s += "; опубліковано витягом — частину пунктів пропущено"
    rozbir = r["rozbir"] if "rozbir" in r.keys() else ""
    if rozbir == "propusk":
        s += (f"; УВАГА: у нумерації пропущено пп. {r['propusky'] or '?'} (не витяг) — межі сусідніх пунктів не "
              "підтверджено, перед цитуванням звірити з EUR-Lex")
    elif rozbir == "povtor":
        s += "; УВАГА: номер пункту повторюється — межі пунктів звірити з EUR-Lex перед цитуванням"
    return s


# ---------- перевірка введення (з 19.12.2026; ті самі правила — у hudoc.py і codices.py) ----------
def data_iso(s, nazva="--vid"):
    """Дата РРРР-ММ-ДД, ДД.ММ.РРРР чи РРРР → РРРР-ММ-ДД; неіснуюча дата чи інший формат — помилка (раніше фільтр
    мовчки зникав: дати порівнювалися як рядки, і «01.01.2020» пропускала все)."""
    if not s:
        return s
    t = s.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        r, mi, d = m.groups()
    elif re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", t):
        d, mi, r = t.split(".")
    elif re.fullmatch(r"\d{4}", t):
        r, mi, d = t, "12" if nazva == "--do" else "1", "31" if nazva == "--do" else "1"
    else:
        raise SystemExit(f"{nazva}: «{s}» — дата має бути РРРР-ММ-ДД, ДД.ММ.РРРР або РРРР")
    try:
        return dt.date(int(r), int(mi), int(d)).isoformat()
    except ValueError:
        raise SystemExit(f"{nazva}: «{s}» — такої дати немає")


def teka_dlia(shliakh_f):
    """Створює теку для файла виводу (раніше — FileNotFoundError з traceback)."""
    d = os.path.dirname(os.path.abspath(shliakh_f or "."))
    if shliakh_f and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)


DEFISY = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u00ad": ""})
APOSTROFY = str.maketrans({c: "'" for c in "’ʼ`´‘′"})


def norm_tekst(s):
    """Для пошуку фрази в тексті: нерозривні дефіси (у текстах — «C‑896/19») і варіанти апострофа → звичайні."""
    return (s or "").translate(DEFISY).translate(APOSTROFY).lower()


def fts_zapyt(q):
    """Запит FTS5: слова з дефісом, апострофом чи косою рискою поза лапками беруться в лапки (FTS5 читає «self-government»
    як стовпець «government», а «judge's» — як помилку синтаксису); нерозривні дефіси й варіанти апострофа зводяться."""
    q = (q or "").translate(DEFISY).translate(APOSTROFY)
    chastyny = re.split(r'("[^"]*")', q)
    for i, ch in enumerate(chastyny):
        if i % 2:
            continue
        chastyny[i] = re.sub(r"(?<![\w\"])(\w+(?:[-'/]\w+)+)(\*?)(?![\w\"])",
                             lambda m: f'"{m.group(1)}"' + m.group(2), ch)
    return "".join(chastyny)


ALIAS_SKLAD_ENG = [("grand", "CHAMB_GD"), ("full", "FULL_COURT"), ("plenary", "FULL_COURT"), ("extended", "CHAMB_EXTD"),
                   ("single", "JUDGE_SINGL"), ("appeal", "CHAMB_APPEAL")]
ALIAS_PROV_ENG = [("prelim", "REFER_PREL"), ("reference", "REFER_PREL"), ("infring", "ACTION_FAIL_OBLIG"),
                  ("failure to fulfil", "ACTION_FAIL_OBLIG"), ("annul", "ACTION_ANNU"), ("appeal", "APPEAL"),
                  ("damage", "ACTION_DAM"), ("staff", "ACTION_STAFF"), ("failure to act", "ACTION_FAIL_ACT")]


def pereviryty_argumenty(a):
    """Невідомі значення фільтрів — помилка з переліком, а не «Знайдено рішень: 0»; дати й запити — до канонічної форми."""
    for nazva in ("vid", "do", "z"):
        if getattr(a, nazva, None):
            setattr(a, nazva, data_iso(getattr(a, nazva), "--" + nazva))
    if getattr(a, "vid", None) and getattr(a, "do", None) and a.vid > a.do:
        raise SystemExit(f"--vid {a.vid} пізніше за --do {a.do}")
    for pole in ("tekst", "slova"):
        if getattr(a, pole, None):
            setattr(a, pole, fts_zapyt(getattr(a, pole)))
    if getattr(a, "sklad", None) and not a.sklad.strip().isdigit():
        v = a.sklad.strip().lower()
        kod = next((k for pref, k in ALIAS_SKLAD + ALIAS_SKLAD_ENG if v.startswith(pref)), None)
        if not kod and not any(a.sklad.strip().upper() in k for k in SKLAD_OKREMI):
            raise SystemExit(f"--sklad: «{a.sklad}» — можливі: номер палати (1–10), velyka, povnyi, rozshyrena, "
                             f"odnoosibno, apeliatsiina чи код (команда kody)")
        if kod:
            a.sklad = {"CHAMB_GD": "velyka", "FULL_COURT": "povnyi", "CHAMB_EXTD": "rozshyrena",
                       "JUDGE_SINGL": "odnoosibno", "CHAMB_APPEAL": "apeliatsiina"}[kod]
    if getattr(a, "provadzhennia", None):
        v = a.provadzhennia.strip()
        kod = next((k for pref, k in ALIAS_PROV + ALIAS_PROV_ENG if v.lower().startswith(pref)), v.upper())
        if kod not in PROVADZHENNIA:
            raise SystemExit(f"--provadzhennia: «{v}» — можливі: preiudytsiine, nevykonannia, skasuvannia, apeliatsiia, "
                             f"shkoda, sluzhba, bezdiialnist чи код (команда kody)")
        a.provadzhennia = kod
    if not any(getattr(a, x, None) for x in ("derzhava", "rezultat", "dopovidach", "gen_advokat")):
        return
    con, _ = zjednannia()
    if getattr(a, "derzhava", None):
        vsi = set()
        for (d,) in con.execute("SELECT DISTINCT derzhava FROM rishennia WHERE derzhava IS NOT NULL"):
            vsi |= {x for x in d.split("|") if x}
        d = [x.strip().upper() for x in a.derzhava.split(",") if x.strip()]
        zaivi = [x for x in d if x not in vsi]
        if zaivi:
            raise SystemExit(f"--derzhava: «{', '.join(zaivi)}» — потрібен код ISO-3 (POL, HUN, ROU…); в індексі є: "
                             + ", ".join(sorted(vsi)))
    if getattr(a, "rezultat", None) and ye_iuropa(con):
        vsi = [r[0] for r in con.execute("SELECT DISTINCT rezultat FROM rezultaty WHERE rezultat IS NOT NULL")]
        if not any(a.rezultat.lower() in x.lower() for x in vsi):
            raise SystemExit(f"--rezultat: «{a.rezultat}» — можливі: {', '.join(sorted(vsi))}")
    for pole in ("dopovidach", "gen_advokat"):
        v = getattr(a, pole, None)
        if v and not con.execute(f"SELECT 1 FROM rishennia WHERE {pole} LIKE ? LIMIT 1", (f"%{v}%",)).fetchone():
            raise SystemExit(f"--{pole.replace('_', '-')}: «{v}» — такого прізвища в індексі немає (латиницею, як у CELLAR: Jürimäe, Lenaerts…)")


def umovy(a, al="r"):
    u, p = [], []
    if getattr(a, "sud", None):
        s = a.sud.strip().upper()
        sud = "Суд" if s in ("C", "CJ", "СУД", "COURT") else "Загальний суд" if s in ("T", "TJ", "GC", "ЗАГАЛЬНИЙ", "ЗАГАЛЬНИЙ СУД") else None
        if not sud:
            raise SystemExit("--sud: C (Суд) або T (Загальний суд)")
        u.append(f"{al}.sud = ?"); p.append(sud)
    if getattr(a, "vid", None):
        u.append(f"{al}.data >= ?"); p.append(a.vid)
    if getattr(a, "do", None):
        u.append(f"{al}.data <= ?"); p.append(a.do)   # включно, як у hudoc.py і codices.py (до 19.12.2026 — «<»)
    if getattr(a, "sklad", None):
        v = a.sklad.strip()
        if v.isdigit():
            kod = f"CHAMB_{int(v):02d}_"
        else:
            kod = next((k for pref, k in ALIAS_SKLAD if v.lower().startswith(pref)), v.upper())
        u.append(f"{al}.sklad LIKE ?"); p.append(f"%{kod}%")
    if getattr(a, "provadzhennia", None):
        v = a.provadzhennia.strip()
        kod = next((k for pref, k in ALIAS_PROV if v.lower().startswith(pref)), v.upper())
        u.append(f"('|' || {al}.provadzhennia || '|') LIKE ?"); p.append(f"%|{kod}|%" if kod in PROVADZHENNIA else f"%{kod}%")
    if getattr(a, "derzhava", None):
        d = [x.strip().upper() for x in a.derzhava.split(",") if x.strip()]
        u.append("(" + " OR ".join(f"('|' || {al}.derzhava || '|') LIKE ?" for _ in d) + ")"); p += [f"%|{x}|%" for x in d]
    for pole, kol in (("dopovidach", "dopovidach"), ("gen_advokat", "gen_advokat"), ("rubryka", "rubryky"),
                      ("storona", "storony")):
        v = getattr(a, pole, None)
        if v:
            u.append(f"{al}.{kol} LIKE ?"); p.append(f"%{v}%")
    if getattr(a, "vytiah", False):
        u.append(f"{al}.vytiah = 1")
    if getattr(a, "haluz", None):
        kody = [x.strip() for x in a.haluz.split(",") if x.strip()]
        rozv = []
        for k in kody:
            zbig = [kk for kk, n in NAZVY_HALUZEI.items() if kk == k or k.lower() in n.lower()]
            if not zbig:
                raise SystemExit(f"--haluz: «{k}» — немає такої галузі (перелік — команда haluzi)")
            rozv += zbig
        u.append("(" + " OR ".join(f"{al}.haluzi LIKE ?" for _ in rozv) + ")"); p += [f"%|{k}|%" for k in rozv]
    if getattr(a, "znachennia", None):
        vv = [x.strip() for x in a.znachennia.split(",") if x.strip()]
        if any(v not in ZNACHENNIA for v in vv):
            raise SystemExit("--znachennia: 1, 2, 3 або 4 (через кому); 4 — лише внутрішні справи ЄС")
        u.append("(" + " OR ".join(f"{al}.znachennia_ua LIKE ?" for _ in vv) + ")"); p += [f"%|{v}|%" for v in vv]
    return u, p


ZNACHENNIA = {"1": "міжнародний договір України прямо відсилає до практики Суду ЄС", "2": "наближення законодавства (acquis)",
              "3": "загальні стандарти правовладдя й прав людини", "4": "лише внутрішні справи ЄС"}
NAZVY_HALUZEI = {}


def nazvy_haluzei(con):
    if not NAZVY_HALUZEI and con.execute("SELECT 1 FROM sqlite_master WHERE name = 'haluzi'").fetchone():
        NAZVY_HALUZEI.update({k: n for k, n in con.execute("SELECT kod, nazva FROM haluzi")})
    return NAZVY_HALUZEI


def haluzi_ua(r):
    if "haluzi" not in r.keys() or not r["haluzi"]:
        return ""
    return "; ".join(NAZVY_HALUZEI.get(k, k) for k in r["haluzi"].strip("|").split("|"))


def znachennia_ua(r):
    if "znachennia_ua" not in r.keys() or not r["znachennia_ua"]:
        return ""
    return "; ".join(ZNACHENNIA.get(k, k) for k in r["znachennia_ua"].strip("|").split("|"))


def riadok(r, punkty=None, fragment=""):
    return {"sprava": r["sprava"], "celex": r["celex"], "ecli": r["ecli"], "data": r["data"], "sud": r["sud"],
            "sklad": sklad_ua(r["sklad"]), "provadzhennia": prov_ua(r["provadzhennia"]), "derzhava": r["derzhava"],
            "dopovidach": r["dopovidach"], "gen_advokat": r["gen_advokat"], "storony": r["storony"],
            "kliuchovi_slova": r["kliuchovi_slova"], "rubryky": r["rubryky"].replace("|", "; "),
            "tekst": stan_tekstu(r), "punkty": ", ".join(str(n) for n in (punkty or [])), "fragment": fragment,
            "url": url_rishennia(r), "haluzi": haluzi_ua(r), "znachennia_ua": znachennia_ua(r),
            "dani": DANI_POVNYI if REZHYM == "povnyi" else "CELLAR", "zviazok_iuropa": "", "konflikt": ""}


PRYCHYNY_IU = {"propusk": "пропуск номерів пунктів без позначки витягу", "povtor": "номер пункту повторюється",
               "bez_kintsia": "кінця пунктів (резолютивної частини) не знайдено",
               "korotshyi": "англійський текст IUROPA коротший за французький CELLAR"}


def ye_tablytsia_meta(con, nazva):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (nazva,)).fetchone() is not None


ZVIAZOK = {"ecli": "ECLI", "celex": "CELEX (ECLI не збігся)", "sprava": "номер справи й дата (ECLI не збігся)"}


def iuropa_poznachky(con, celex, dopovidach_cellar=""):
    """(спосіб зшивки з IUROPA, конфлікт) для рядка повного індексу (аудит № 28): зшито не за ECLI, кілька записів
    IUROPA на один CELEX, різний суддя-доповідач — щоб коротка видача й реєстри не губили застереження картки."""
    i = con.execute("SELECT * FROM iuropa WHERE celex = ?", (celex,)).fetchone()
    if not i:
        return "немає в IUROPA (лише CELLAR)", ""
    z = ZVIAZOK.get(i["kliuch"], i["kliuch"] or "")
    if "kandydativ" in i.keys() and (i["kandydativ"] or 1) > 1:
        z += f"; записів IUROPA на цей CELEX: {i['kandydativ']} — узято один"
    k = ""
    if "dopovidach_rozbizhnist" in i.keys() and i["dopovidach_rozbizhnist"]:
        k = (f"суддя-доповідач CELLAR / IUROPA різний: {dopovidach_cellar or '—'} / {i['dopovidach'] or '—'} — "
             "звірити за шапкою рішення перед цитуванням")
    return z, k


KOLONKY = ["sprava", "data", "sud", "sklad", "provadzhennia", "rezultat", "haluzi", "znachennia_ua", "derzhava", "storony",
           "kliuchovi_slova",
           "rubryky", "dopovidach", "gen_advokat", "punkty", "fragment", "tekst", "tsytuiut", "ecli", "celex", "url",
           "konflikt", "zviazok_iuropa", "dani"]


def vyvesty(riadky, shliakh_f, m):
    if shliakh_f.endswith(".xlsx"):
        try:
            import openpyxl
            from openpyxl.styles import Font
        except ImportError:
            raise SystemExit("Для .xlsx потрібен openpyxl: python3 -m pip install -q --break-system-packages openpyxl")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Суд ЄС"
        ws.append(KOLONKY)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in riadky:
            ws.append([r.get(k, "") for k in KOLONKY])
        j = KOLONKY.index("url") + 1
        for i in range(2, ws.max_row + 1):
            c = ws.cell(i, j)
            if c.value:
                c.hyperlink = c.value
        shyryny = {"sprava": 13, "data": 11, "sud": 13, "sklad": 20, "provadzhennia": 26, "derzhava": 9, "storony": 45,
                   "kliuchovi_slova": 80, "rubryky": 40, "rezultat": 40, "haluzi": 40,
                   "znachennia_ua": 30, "punkty": 16, "fragment": 70, "tekst": 30, "ecli": 22,
                   "celex": 15, "url": 30, "konflikt": 50, "zviazok_iuropa": 30, "dani": 22}
        for jj, k in enumerate(KOLONKY, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(jj)].width = shyryny.get(k, 16)
        ws.freeze_panes = "A2"
        dz = wb.create_sheet("Джерело")
        dz.append([dzherelo(m)])
        dz.append([pidpys(m)])
        wb.save(shliakh_f)
    else:
        with open(shliakh_f, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=KOLONKY, delimiter="\t", extrasaction="ignore")
            w.writeheader()
            for r in riadky:
                w.writerow({k: str(r.get(k, "")).replace("\n", " ").replace("\t", " ") for k in KOLONKY})
    log(f"Записано: {shliakh_f} ({len(riadky)} рядків)")
    if REZHYM == "povnyi" or (m or {}).get("iuropa_rishen"):
        log("Реєстр містить дані IUROPA (CC BY-NC-SA 4.0): лише некомерційне службове використання; не публікувати й не "
            "переносити в публічні репозиторії, на Judex чи в sdi-tools (колонка dani).")


def druk_riadka(d):
    st = d["storony"] if len(d["storony"]) <= 110 else d["storony"][:107] + "…"
    print(f"{d['sprava']:<12} {data_ua(d['data'])}  {d['sud']}, {d['sklad'] or 'склад не зазначено'}; "
          f"{d['provadzhennia'] or '—'}{'; ' + d['derzhava'] if d['derzhava'] else ''}")
    print(f"             {st}")
    if d.get("rezultat"):
        print(f"             результат: {d['rezultat']}")
    if d.get("konflikt"):
        print(f"             УВАГА: {d['konflikt']}")
    if d.get("haluzi"):
        print(f"             галузі: {d['haluzi']}")
    if "tsytuiut" in d:
        print(f"             посилаються рішень: {d['tsytuiut']}")
    if d["punkty"]:
        print(f"             пп. {d['punkty']}")
    if d["fragment"]:
        print(textwrap.indent(textwrap.fill(d["fragment"], 110), "             "))


# ---------- команди ----------
def k_indeks(a):
    sudy = [s.strip().upper() for s in (a.punkty or "").split(",") if s.strip()]
    m = onovyty(prymusovo=a.onovyty, punkty=tuple(s for s in sudy if s in ("C", "T")))
    print(pidpys(m))
    if m.get("iuropa_rishen"):
        t = m.get("teksty_iuropa", {})
        print(f"IUROPA: зшито {m.get('zshyto')} з {m.get('rishen')} рішень; тези — {m.get('tezy')}, результати — "
              f"{m.get('rezultaty')}, посилань IUROPA додано — {m.get('posylan_dodano')}; тексти з IUROPA: замість резюме — "
              f"{t.get('zamineno_reziume')}, де тексту не було — {t.get('zamineno_nema')}, англійська замість французької — "
              f"{t.get('zamineno_fra_na_eng')}")
    print(f"Рішень: {m.get('rishen')} ({', '.join(f'{k} {v}' for k, v in m.get('za_sudom', {}).items())}); "
          f"текст за пунктами — {m.get('tekst_stan', {}).get('ok', 0)}, лише резюме — {m.get('tekst_stan', {}).get('reziume', 0)}, "
          f"без тексту — {m.get('tekst_stan', {}).get('nema', 0)}; пунктів — {m.get('punktiv')}; посилань — {m.get('posylan')}")
    z = m.get("zvirka_eurlex") or {}
    if z.get("stan") == "ne_perevireno" and not any(isinstance(d, dict) for d in z.values()):
        print(f"Звірка з EUR-Lex: не перевірено ({z.get('prychyna', 'причину не записано')})")
    elif z:
        print(f"Звірка з EUR-Lex ({str(z.get('chas', ''))[:10]}, роки {z.get('roky')}): " + "; ".join(
            f"{s}: {STAN_ZVIRKY.get(d.get('stan'), d.get('stan') or '')}{', ' if d.get('stan') else ''}"
            f"лише в EUR-Lex {d.get('lyshe_eurlex')}, лише в CELLAR {d.get('lyshe_cellar')}"
            for s, d in z.items() if isinstance(d, dict)) + (f"; ОБІРВАНО: {z['obirvano']}" if z.get("obirvano") else "")
            + "; роки поза цим проміжком — не перевірено цією звіркою")
    else:
        print("Звірка з EUR-Lex: даних про звірку в meta.json немає — не перевірено")
    pr = (m.get("povnota") or {}).get("perelik")
    if pr:
        print("Перелік: " + ("повний" if pr.get("povne") else
                             f"НЕПОВНИЙ — {pr.get('zbereheno_z_poperednoho')} рішень не повернув SPARQL (збережено з попереднього)"))
    if m.get("rozbir"):
        rb = m["rozbir"]
        print(f"Нумерація пунктів: підряд — {rb.get('ok', 0)}, витяг — {rb.get('vytiah', 0)}, пропуск номерів без «…» — "
              f"{rb.get('propusk', 0)}, повтор номера — {rb.get('povtor', 0)} (у двох останніх межі пунктів звіряти з EUR-Lex)")
    for s in ("C", "T"):
        print(f"Тексти пунктів {'Суду' if s == 'C' else 'Загального суду'}: "
              f"{'є локально' if os.path.exists(shliakh(s)) else 'не завантажено (indeks --punkty ' + s + ')'}")
    print(f"Кеш: {KESH} (режим: {'повний індекс' if REZHYM == 'povnyi' else 'шар CELLAR'})")


def poshuk(a, con, m):
    perevirka_haluzei(con, a)
    u, p = umovy(a)
    iu = ye_iuropa(con)
    if getattr(a, "rezultat", None):
        if not iu:
            raise SystemExit("--rezultat працює лише з повним індексом (дані IUROPA); зараз — шар CELLAR.")
        u.append("r.celex IN (SELECT celex FROM rezultaty WHERE rezultat LIKE ?)"); p.append(f"%{a.rezultat}%")
    slova_sql = ("r.celex IN (SELECT celex FROM rishennia_fts WHERE rishennia_fts MATCH ?"
                 + (" UNION SELECT celex FROM iuropa_fts WHERE iuropa_fts MATCH ?)" if iu else ")"))
    slova_p = [a.slova, a.slova] if iu else [a.slova]
    riadky = []
    if a.tekst:
        sudy = ["C", "T"]
        if getattr(a, "sud", None):
            sudy = ["C"] if a.sud.strip().upper() in ("C", "CJ", "СУД", "COURT") else ["T"]
        potribni_punkty(sudy)
        if a.slova:
            u.append(slova_sql); p.extend(slova_p)
        grupy = {}
        for s in sudy:
            con.execute(f"ATTACH DATABASE ? AS p{s}", (shliakh(s),))
            sql = (f"SELECT r.*, pp.n AS pn, f.fr AS fr FROM (SELECT rowid AS rid, snippet(punkty_fts, 0, '«', '»', '…', 24) "
                   f"AS fr FROM p{s}.punkty_fts WHERE punkty_fts MATCH ?) f JOIN p{s}.punkty pp ON pp.rowid = f.rid "
                   f"JOIN rishennia r ON r.celex = pp.celex WHERE 1"
                   + "".join(f" AND {x}" for x in u))
            try:
                for r in con.execute(sql, [a.tekst, *p]):
                    g = grupy.setdefault(r["celex"], {"r": r, "n": [], "fr": r["fr"]})
                    g["n"].append(r["pn"])
            except sqlite3.OperationalError as e:
                raise SystemExit(f"Помилка запиту FTS5 у тексті пунктів: {e}. Синтаксис: \"фраза\", AND, OR, NOT, "
                                 "NEAR(слово1 слово2, 10), префікс*; дефіси й косі риски — у лапках.")
        spysok = list(grupy.values())
        if not spysok:
            diagnostyka_nulia(con, a.tekst, sudy, u, p)
        if a.sort == "data":
            spysok.sort(key=lambda g: g["r"]["data"], reverse=True)
        else:
            spysok.sort(key=lambda g: (len(g["n"]), g["r"]["data"]), reverse=True)
        for g in spysok:
            riadky.append(riadok(g["r"], sorted(g["n"]), g["fr"]))
        poiasnennia = f"текст пунктів: {a.tekst}"
    else:
        if a.slova:
            u.insert(0, slova_sql); p[0:0] = slova_p
        if not u:
            raise SystemExit("Задайте хоча б один фільтр (--tekst, --slova, --sud, --vid, --sklad, --derzhava, …).")
        try:
            rr = con.execute("SELECT r.* FROM rishennia r WHERE " + " AND ".join(u) + " ORDER BY r.data DESC", p).fetchall()
        except sqlite3.OperationalError as e:
            raise SystemExit(f"Помилка запиту FTS5 (--slova): {e}")
        riadky = [riadok(r) for r in rr]
        poiasnennia = "метадані"
    if iu:
        for d in riadky:
            d["rezultat"] = rezultat_ua(con, d["celex"])
            d["zviazok_iuropa"], d["konflikt"] = iuropa_poznachky(con, d["celex"], d["dopovidach"])
    if getattr(a, "sort", None) == "posylannia":
        for d in riadky:
            d["tsytuiut"] = con.execute("SELECT count(*) FROM posylannia WHERE na = ?", (d["celex"],)).fetchone()[0]
        riadky.sort(key=lambda d: (d["tsytuiut"], d["data"]), reverse=True)
    return riadky, poiasnennia


STAN_ZVIRKY = {"zbih": "збіг", "rozbizhnist": "розбіжність", "ne_perevireno": "не перевірено"}


SLUZHBOVI = {"the", "and", "for", "with", "from", "that", "this", "des", "les", "dans", "pour", "par", "une", "aux", "sur", "est"}


def rozshyrennia(q):
    """Ширші варіанти запиту FTS5 на випадок нуля (аудит № 34): слова фрази через AND; основи слів із *."""
    slova = [w for w in re.findall(r"[^\W\d_]+", re.sub(r"\b(?:AND|OR|NOT|NEAR)\b", " ", q or ""))
             if len(w) > 2 and w.lower() not in SLUZHBOVI]
    if not slova:
        return []
    varianty = [("слова запиту через AND", " AND ".join(slova)),
                ("основи слів із *", " AND ".join(w[:max(5, len(w) - 3)] + "*" if len(w) > 5 else w + "*" for w in slova))]
    rez, bachyv = [], {q}
    for opys, z in varianty:
        if z not in bachyv:
            bachyv.add(z)
            rez.append((opys, z))
    return rez


def diagnostyka_nulia(con, zapyt, sudy, u, p):
    """Нуль збігів у тексті пунктів: чи є у вибірці тексти взагалі і що дають ширші варіанти запиту (аудит № 34)."""
    sud_u = "r.sud IN (" + ",".join("?" * len(sudy)) + ")"
    sud_p = ["Суд" if x == "C" else "Загальний суд" for x in sudy]
    sql = "SELECT r.tekst_stan, count(*) FROM rishennia r WHERE " + " AND ".join([sud_u, *u]) + " GROUP BY 1"
    try:
        stany = dict(con.execute(sql, sud_p + p).fetchall())
    except sqlite3.OperationalError:
        stany = {}
    z_tekstom = stany.get("ok", 0)
    if not z_tekstom:
        log(f"Нуль збігів: текстів за пунктами у вибірці немає ({sum(stany.values())} рішень за фільтрами — лише резюме "
            "чи без тексту англійською/французькою). Це не означає, що практики немає: kartka, zhyvo, EUR-Lex.")
        return
    log(f"Нуль збігів: у вибірці тексти за пунктами є ({z_tekstom} рішень), збігів із запитом немає. Перш ніж "
        "стверджувати, що практики немає, — ширші варіанти, інша мова (французькі тексти), --slova, рубрики:")
    for opys, z in rozshyrennia(zapyt):
        k = 0
        for s_ in sudy:
            try:
                k += con.execute(f"SELECT count(DISTINCT pp.celex) FROM (SELECT rowid AS rid FROM p{s_}.punkty_fts WHERE "
                                 f"punkty_fts MATCH ?) f JOIN p{s_}.punkty pp ON pp.rowid = f.rid JOIN rishennia r ON "
                                 "r.celex = pp.celex WHERE 1" + "".join(f" AND {x}" for x in u), [z, *p]).fetchone()[0]
            except sqlite3.OperationalError:
                pass
        log(f"  розширення «{opys}» ({z}): {k} рішень")


def k_poshuk(a):
    con, m = zjednannia()
    riadky, poiasn = poshuk(a, con, m)
    print(f"Знайдено рішень: {len(riadky)} ({poiasn}). {pidpys(m)}")
    if a.vyvid:
        vyvesty(riadky, a.vyvid, m)
    for d in riadky[:a.limit]:
        druk_riadka(d)
    if len(riadky) > a.limit and not a.vyvid:
        print(f"… ще {len(riadky) - a.limit}; усі — --vyvid r.xlsx або --limit")


def k_novi(a):
    a.vid = a.z
    if not a.do:
        a.do = "9999-12-31"
    a.sort = "data"
    k_poshuk(a)


def k_kartka(a):
    con, m = zjednannia()
    r = odne(con, a.ident)
    print(f"{r['sprava']} — {r['sud']}, {sklad_ua(r['sklad']) or 'склад не зазначено'}, рішення від {data_ua(r['data'])}")
    if ye_kolonka(con, "rishennia", "spravy") and r["spravy"] and r["spravy"].count("|") > 2:
        print(f"Об'єднані справи: {', '.join(x for x in r['spravy'].split('|') if x)}")
    print(f"ECLI: {r['ecli']}   CELEX: {r['celex']}   вид документа: {r['vyd']}")
    print(f"Назва: {r['nazva']}")
    print(f"Сторони: {r['storony']}")
    print(f"Провадження: {prov_ua(r['provadzhennia']) or '—'} ({r['provadzhennia'] or '—'})")
    if r["derzhava"]:
        print(f"Держава: {r['derzhava']}; мова провадження: {r['mova_provadzhennia']}")
    print(f"Суддя-доповідач: {r['dopovidach'] or '—'}; генеральний адвокат: {r['gen_advokat'] or '—'}")
    if r["kliuchovi_slova"]:
        print("Ключові слова:\n" + textwrap.indent(textwrap.fill(r["kliuchovi_slova"], 110), "  "))
    if r["rubryky"]:
        print(f"Рубрики довідника практики: {r['rubryky'].replace('|', '; ')}")
    if ye_iuropa(con):
        i = con.execute("SELECT * FROM iuropa WHERE celex = ?", (r["celex"],)).fetchone()
        if i:
            print(f"IUROPA: палата — {i['palata'] or '—'}; суддів — {i['k_suddiv'] or '—'}; суддя-доповідач — "
                  f"{i['dopovidach'] or '—'}; генеральний адвокат — {i['gen_advokat'] or '—'}")
            zv, _ = iuropa_poznachky(con, r["celex"], r["dopovidach"])
            if ye_tablytsia_meta(con, "teksty_vybir"):
                tv = con.execute("SELECT * FROM teksty_vybir WHERE celex = ?", (r["celex"],)).fetchone()
                if tv and tv["rishennia"] == "iuropa" and tv["cellar_stan"] == "ok":
                    print(f"  Текст — IUROPA ({tv['iuropa_rozbir']}); французький текст CELLAR ({tv['cellar_k']} пп.) "
                          "збережено в punkty_alt")
                elif tv and tv["prychyna"]:
                    print(f"  Текст IUROPA не взято: {PRYCHYNY_IU.get(tv['prychyna'], tv['prychyna'])}")
            print(f"  Зшито з IUROPA за: {zv}" + ("" if i["kliuch"] == "ecli" else
                                                 " — реквізити IUROPA (палата, склад, результат) звірити за шапкою рішення"))
            if "dopovidach_rozbizhnist" in i.keys() and i["dopovidach_rozbizhnist"]:
                print("  Увага: суддя-доповідач у CELLAR і IUROPA різний — перевірити за текстом рішення перед цитуванням.")
            if i["suddi"]:
                print(f"  Склад: {i['suddi']}")
            rz = rezultat_ua(con, r["celex"])
            if rz:
                print(f"  Процедури й результати: {rz}")
            for z in con.execute("SELECT * FROM zapyty WHERE celex = ? ORDER BY nomer", (r["celex"],)):
                print(f"  Запит: {z['nats_sud']} ({z['derzhava']}), від {data_ua(z['data_zapytu'] or '')}")
            tz = [t for (t,) in con.execute("SELECT teza FROM tezy WHERE celex = ?", (r["celex"],))]
            if tz:
                print(f"  Тези IUROPA (headnotes, {len(tz)}): " + " | ".join(tz[:12]) + (" | …" if len(tz) > 12 else ""))
            kl = [t for (t,) in con.execute("SELECT slovo FROM kliuchovi_i WHERE celex = ?", (r["celex"],))]
            if kl:
                print(f"  Предметні ключові слова IUROPA: " + "; ".join(kl[:20]) + ("; …" if len(kl) > 20 else ""))
        else:
            print("IUROPA: рішення немає (ухвалене після останнього оновлення IUROPA чи не зшите) — лише дані CELLAR")
    if haluzi_ua(r):
        print(f"Галузі: {haluzi_ua(r)}")
        print(f"Значення для України (оцінка СДІ): {znachennia_ua(r)}")
    print(f"Текст: {stan_tekstu(r)}")
    if r["rezoliutyvna"]:
        print("Резолютивна частина:\n" + textwrap.indent(textwrap.fill(bez_pidpysiv(r["rezoliutyvna"], r["dopovidach"]), 110), "  "))
    vykh = con.execute("SELECT count(*) FROM posylannia WHERE z = ?", (r["celex"],)).fetchone()[0]
    vkh = con.execute("SELECT count(*) FROM posylannia WHERE na = ?", (r["celex"],)).fetchone()[0]
    print(f"Посилання: документів практики, на які посилається це рішення, — {vykh}; рішень, що посилаються на нього, — "
          f"{vkh} (posylannia {r['sprava']})")
    if "zapys" in r.keys() and r["zapys"] == "iuropa":
        print("Запис лише з IUROPA: у CELLAR і EUR-Lex цього рішення немає (переважно рішення палат 2004–2005 рр. у справах "
              "про невиконання зобов'язань); CELEX умовний — за номером справи.")
    print(f"Джерело тексту: {url_rishennia(r)}")
    print(pidpys(m))


# 1.5.6: у текстах CELLAR прізвища суддів (підписи) стоять одразу після резолютивної частини й без розділового знака потрапляли в неї
_CHASTKY = {"de", "da", "do", "dos", "van", "der", "den", "von", "di", "la", "le", "du", "des", "del", "della", "af", "ter", "ten", "y", "e"}
_KINETS_RECHENNIA = re.compile(r"(?<!\s[A-ZÀ-ÖØ-Þ])[.;:)»”\"](?=\s)")
_ZVERTANNIA = re.compile(r"\b(?:M|MM|Mr|Mrs|Ms|Mme|Mmes|Mlle|Dr)\.$")


def bez_pidpysiv(rez, dopovidach=""):
    """Резолютивна частина без прізвищ суддів наприкінці. Відрізається лише перелік власних назв після закінченого речення: щонайменше
    дві (або одна — прізвище судді-доповідача, коли справу вирішив суддя одноособово)."""
    t = (rez or "").rstrip()
    if not t or t[-1] in ".;:)»”\"":
        return t
    poch = max(0, len(t) - 400)
    kintsi = [m.end() + poch for m in _KINETS_RECHENNIA.finditer(t[poch:])]
    if not kintsi or _ZVERTANNIA.search(t[:kintsi[-1]]):
        return t
    slova = t[kintsi[-1]:].split()
    imena = [w for w in slova if w not in _CHASTKY]
    if not imena or any(not w[0].isupper() or re.search(r"[\d,&+/]", w) for w in imena) or all(w.isupper() for w in imena):
        return t
    dop = {w.lower() for w in re.findall(r"[\w'’‑-]+", dopovidach or "") if len(w) > 2}
    if sum(len(w) > 2 for w in imena) < 2 and imena[0].lower() not in dop:
        return t
    return t[:kintsi[-1]].rstrip()


def rozibraty_punkty(spec):
    rez = set()
    for ch in (spec or "").split(","):
        ch = re.sub(r"\s*[‐‑‒–—−]\s*", "-", ch.strip())      # 1.5.6: «134–136» із тире (раніше — ValueError)
        ch = re.sub(r"^(?:пп?|п\.|пункт\w*|paras?|§+)\.?\s*", "", ch, flags=re.I)
        if not ch:
            continue
        m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", ch)
        if not m:
            raise SystemExit(f"--punkty «{spec}»: не розпізнано «{ch}» (приклади: 134, 134-136, 120-140,150)")
        x, y = sorted((int(m[1]), int(m[2] or m[1])))
        rez.update(range(x, y + 1))
    return rez


def k_tekst(a):
    con, m = zjednannia()
    r = odne(con, a.ident)
    s = "C" if r["sud"] == "Суд" else "T"
    zagolovok = f"{r['sprava']} ({data_ua(r['data'])}), {stan_tekstu(r)}"
    if r["tekst_stan"] != "ok":
        print(zagolovok)
        print(f"Пунктів в індексі немає. EUR-Lex: {EURLEX}{r['celex']}" + (
            "; спробуйте zhyvo (можливо, текст уже з'явився)" if r["tekst_stan"] in ("nema", "pomylka", "ne_zavantazheno") else ""))
        return
    potribni_punkty([s])
    db = sqlite3.connect(shliakh(s))
    vsi = db.execute("SELECT n, rozdil, tekst FROM punkty WHERE celex = ? ORDER BY rowid", (r["celex"],)).fetchall()
    vyvid = []
    if a.rezoliutyvna:
        vyvid.append(("резолютивна частина", bez_pidpysiv(r["rezoliutyvna"], r["dopovidach"])))
    elif a.shukaty:
        f = norm_tekst(a.shukaty)
        indeksy = [i for i, (_, _, t) in enumerate(vsi) if f in norm_tekst(t)]
        vybrani = sorted({j for i in indeksy for j in range(max(0, i - a.kontekst), min(len(vsi), i + a.kontekst + 1))})
        vyvid = [(f"п. {vsi[j][0]}" + (" ◄" if j in indeksy else ""), vsi[j][2]) for j in vybrani]
        log(f"Фраза «{a.shukaty}» — у {len(indeksy)} пп.: {', '.join(str(vsi[i][0]) for i in indeksy) or 'немає'}")
    elif a.punkty:
        nn = rozibraty_punkty(a.punkty)
        vyvid = [(f"п. {n}", t) for n, _, t in vsi if n in nn]
        brak = sorted(nn - {n for n, _, _ in vsi})
        if brak:
            log(f"Пунктів {', '.join(map(str, brak))} у тексті немає" + (" (витяг)" if r["vytiah"] else ""))
    else:
        vyvid = [(f"п. {n}", t) for n, _, t in vsi]
        if not a.vyvid and len(vyvid) > 40:
            log(f"Усього {len(vyvid)} пп.; показано перші 40 — решта: --punkty або --vyvid файл.txt")
            vyvid = vyvid[:40]
    tekst = zagolovok + "\n" + EURLEX + r["celex"] + "\n\n" + "\n\n".join(f"{z}. {t}" if z.startswith("п.") else f"{z}: {t}"
                                                                        for z, t in vyvid)
    if a.vyvid:
        open(a.vyvid, "w", encoding="utf-8").write(tekst + "\n\n" + DZHERELO + "\n")
        log(f"Записано: {a.vyvid}")
    else:
        print(tekst)


def opys_celex(con, c):
    r = con.execute("SELECT sprava, data, storony FROM rishennia WHERE celex = ?", (c,)).fetchone()
    if r:
        return f"{r['sprava']:<12} {data_ua(r['data'])}  {r['storony'][:95]}"
    vyd = VYD_CELEX.get(c[5:7], c[5:7])
    return f"{sprava_z_celex(c):<12} {vyd} ({c}; поза індексом рішень)"


def k_posylannia(a):
    con, m = zjednannia()
    r = odne(con, a.ident)
    print(f"{r['sprava']} ({data_ua(r['data'])}) — {r['storony'][:100]}")
    if a.napriam in ("vykhidni", "obydva"):
        na = [x[0] for x in con.execute("SELECT na FROM posylannia WHERE z = ? ORDER BY na", (r["celex"],))]
        print(f"\nПосилається на ({len(na)}):")
        for c in na[:a.limit]:
            print("  " + opys_celex(con, c))
        if len(na) > a.limit:
            print(f"  … ще {len(na) - a.limit} (--limit)")
    if a.napriam in ("vkhidni", "obydva"):
        vkh = con.execute("SELECT r.* FROM posylannia p JOIN rishennia r ON r.celex = p.z WHERE p.na = ? "
                          "ORDER BY r.data DESC", (r["celex"],)).fetchall()
        print(f"\nНа нього посилаються ({len(vkh)}, від новіших):")
        for x in vkh[:a.limit]:
            print(f"  {x['sprava']:<12} {data_ua(x['data'])}  {sklad_ua(x['sklad'])}; {x['storony'][:80]}")
        if len(vkh) > a.limit:
            print(f"  … ще {len(vkh) - a.limit} (--limit)")
        if a.hlybyna >= 2 and vkh:
            pershi = {x["celex"] for x in vkh}
            rakhunok = {}
            for x in pershi:
                for (z,) in con.execute("SELECT z FROM posylannia WHERE na = ?", (x,)):
                    if z not in pershi and z != r["celex"]:
                        rakhunok[z] = rakhunok.get(z, 0) + 1
            top = sorted(rakhunok.items(), key=lambda kv: (-kv[1], kv[0]))[:a.limit]
            print(f"\nДругий рівень — рішення, що посилаються на рішення першого рівня, але не на це рішення "
                  f"({len(rakhunok)}; за кількістю таких посилань):")
            for c, k in top:
                print(f"  {k:>3} × {opys_celex(con, c)}")
    print("\n" + pidpys(m))


def nomery_dlia_tekstu(r):
    """Регулярний вираз на згадку справи в тексті: «C‑585/18», «C-585/18», «Case 26/62» (номер — з усіх об'єднаних справ)."""
    nomery = [x for x in (r["spravy"].split("|") if "spravy" in r.keys() and r["spravy"] else [r["sprava"]]) if x]
    chastyny = []
    for n in nomery:
        m = re.match(r"^([CTF])-(\d+)/(\d+)$", n)
        if m:
            chastyny.append(rf"(?:{m.group(1)}\s?[‐‑–-]\s?)?{m.group(2)}/{m.group(3)}")
    return re.compile(r"(?<![\d/])(?:" + "|".join(chastyny) + r")(?![\d/])") if chastyny else None


def k_liniia(a):
    """Лінія практики: рішення, що посилаються на ключове (і, з --hlybyna 2, на них), хронологічно — з результатом,
    складом і номерами пунктів, де згадано ключову справу."""
    con, m = zjednannia()
    r = odne(con, a.ident)
    iu = ye_iuropa(con)
    pershi = {x for (x,) in con.execute("SELECT z FROM posylannia WHERE na = ?", (r["celex"],))} - {r["celex"]}
    riven = {c: 1 for c in pershi}
    if a.hlybyna >= 2:
        for x in list(pershi):
            for (z,) in con.execute("SELECT z FROM posylannia WHERE na = ?", (x,)):
                if z not in riven and z != r["celex"]:
                    riven[z] = 2
    perevirka_haluzei(con, a)
    u, p = umovy(a)
    if getattr(a, "rezultat", None):
        if not iu:
            raise SystemExit("--rezultat працює лише з повним індексом (дані IUROPA); зараз — шар CELLAR.")
        u.append("r.celex IN (SELECT celex FROM rezultaty WHERE rezultat LIKE ?)"); p.append(f"%{a.rezultat}%")
    rr = []
    spysok = list(riven)
    for i in range(0, len(spysok), 500):
        chunk = spysok[i:i + 500]
        rr += con.execute(f"SELECT r.* FROM rishennia r WHERE r.celex IN ({','.join('?' * len(chunk))})"
                          + "".join(f" AND {x}" for x in u), chunk + p).fetchall()
    # пункти зі згадкою ключової справи і фільтр --tekst — за текстами пунктів
    zgadky, tekst_ok = {}, None
    if rr and not a.bez_punktiv:
        sudy = sorted({"C" if x["sud"] == "Суд" else "T" for x in rr})
        potribni_punkty(sudy)
        rx = nomery_dlia_tekstu(r)
        if a.tekst:
            tekst_ok = set()
        for s in sudy:
            con.execute(f"ATTACH DATABASE ? AS l{s}", (shliakh(s),))
            celexy = [x["celex"] for x in rr if (x["sud"] == "Суд") == (s == "C")]
            for i in range(0, len(celexy), 500):
                chunk = celexy[i:i + 500]
                if rx:
                    for c, n, t in con.execute(f"SELECT celex, n, tekst FROM l{s}.punkty WHERE celex IN "
                                               f"({','.join('?' * len(chunk))})", chunk):
                        if rx.search(t):
                            zgadky.setdefault(c, []).append(n)
                if a.tekst:
                    try:
                        for (c,) in con.execute(f"SELECT DISTINCT pp.celex FROM (SELECT rowid AS rid FROM l{s}.punkty_fts "
                                                f"WHERE punkty_fts MATCH ?) f JOIN l{s}.punkty pp ON pp.rowid = f.rid "
                                                f"WHERE pp.celex IN ({','.join('?' * len(chunk))})", [a.tekst, *chunk]):
                            tekst_ok.add(c)
                    except sqlite3.OperationalError as e:
                        raise SystemExit(f"Помилка запиту FTS5 (--tekst): {e}")
    if tekst_ok is not None:
        rr = [x for x in rr if x["celex"] in tekst_ok]
    rr.sort(key=lambda x: (x["data"], x["sprava"]))
    print(f"Лінія практики від {r['sprava']} ({data_ua(r['data'])}; {r['sud']}, {sklad_ua(r['sklad']) or 'склад не зазначено'}"
          + (f"; результат: {rezultat_ua(con, r['celex'])}" if iu and rezultat_ua(con, r['celex']) else "") + ")")
    print(f"Рішень, що посилаються: {sum(1 for v in riven.values() if v == 1)} безпосередньо"
          + (f", ще {sum(1 for v in riven.values() if v == 2)} — на них (другий рівень)" if a.hlybyna >= 2 else "")
          + (f"; після фільтрів — {len(rr)}" if u or a.tekst or getattr(a, 'rezultat', None) else ""))
    riadky = []
    for x in rr:
        d = riadok(x, sorted(set(zgadky.get(x["celex"], []))))
        d["riven"] = riven[x["celex"]]
        if iu:
            d["rezultat"] = rezultat_ua(con, x["celex"])
            d["zviazok_iuropa"], d["konflikt"] = iuropa_poznachky(con, x["celex"], d["dopovidach"])
        riadky.append(d)
    roky, vp = {}, 0
    for d in riadky:
        roky[d["data"][:4]] = roky.get(d["data"][:4], 0) + 1
        vp += "Велика палата" in (d["sklad"] or "")
    if riadky:
        print("За роками: " + ", ".join(f"{k} — {v}" for k, v in sorted(roky.items())) + f"; Велика палата — {vp}")
    if a.vyvid:
        global KOLONKY
        KOLONKY = ["riven"] + KOLONKY
        vyvesty(riadky, a.vyvid, m)
    for d in riadky[:a.limit]:
        st = d["storony"] if len(d["storony"]) <= 90 else d["storony"][:87] + "…"
        print(f"{'  ' if d['riven'] == 1 else '  ↳ '}{data_ua(d['data'])}  {d['sprava']:<11} {d['sud']}, "
              f"{d['sklad'] or 'склад не зазначено'}; {d['provadzhennia'] or '—'}{'; ' + d['derzhava'] if d['derzhava'] else ''}")
        print(f"      {st}")
        if d.get("rezultat"):
            print(f"      результат: {d['rezultat']}")
        if d["punkty"]:
            print(f"      згадує {r['sprava']} у пп. {d['punkty']}")
        elif d["riven"] == 2:
            print("      другий рівень: посилається на рішення першого рівня")
        elif not a.bez_punktiv and d["tekst"].startswith("текст за пунктами"):
            print(f"      номера {r['sprava']} у тексті не знайдено (посилання — з метаданих)")
    if len(riadky) > a.limit and not a.vyvid:
        print(f"… ще {len(riadky) - a.limit}; усі — --vyvid r.xlsx або --limit")
    print(pidpys(m))


def k_haluzi(a):
    """Галузі права індексу: кількість рішень, вид значення для України, розділи й кластер вступних переговорів."""
    con, m = zjednannia()
    if not ye_kolonka(con, "rishennia", "haluzi"):
        raise SystemExit("У цьому індексі галузей ще немає (потрібна схема 3) — indeks --onovyty")
    u, p = umovy(a)
    k = {kod: 0 for kod in NAZVY_HALUZEI}
    for (h,) in con.execute("SELECT r.haluzi FROM rishennia r WHERE r.haluzi <> ''" + "".join(f" AND {x}" for x in u), p):
        for x in h.strip("|").split("|"):
            k[x] = k.get(x, 0) + 1
    print("Галузі права (код — назва — рішень — вид значення для України — розділи переговорів, кластер):")
    for kod, nazva, zn, rozd, kl, prym in con.execute("SELECT kod, nazva, znachennia, rozdily, klaster, prymitka FROM haluzi"):
        print(f"  {kod:<24} {nazva}\n  {'':<24} {k.get(kod, 0)} рішень; {zn} — {ZNACHENNIA.get(str(zn), '')}"
              + (f"; розділи {rozd.replace('|', ', ')}, кластер {kl.replace('|', ', ')}" if rozd else "")
              + (f"\n  {'':<24} {prym}" if prym else ""))
    bez = con.execute("SELECT count(*) FROM rishennia r WHERE coalesce(r.haluzi, '') = ''" + "".join(f" AND {x}" for x in u), p).fetchone()[0]
    print(f"Без галузі: {bez} (немає ні кодів довідника практики, ні предметної галузі в CELLAR)")
    print("Вид значення для України — оцінка СДІ, а не юридичний статус рішення: 1 — міжнародний договір України (Угода про "
          "асоціацію, Договір про Енергетичне співтовариство) прямо відсилає до практики Суду ЄС; 2 — наближення законодавства; 3 — загальні стандарти правовладдя й прав людини; "
          "4 — лише внутрішні справи ЄС.")
    print(pidpys(m))


def k_kody(a):
    con, m = zjednannia()
    print("Склад суду (--sklad: velyka, povnyi, rozshyrena, номер палати чи код):")
    for k, n in con.execute("SELECT sklad, count(*) FROM rishennia GROUP BY sklad ORDER BY 2 DESC"):
        print(f"  {k or '(не зазначено)':<28} {n:>6}  {sklad_ua(k)}")
    print("\nВиди провадження (--provadzhennia: preiudytsiine, nevykonannia, skasuvannia, apeliatsiia, shkoda, sluzhba чи код):")
    lich = {}
    for (k,) in con.execute("SELECT provadzhennia FROM rishennia"):
        for x in (k or "").split("|"):
            if x:
                lich[x] = lich.get(x, 0) + 1
    for k, n in sorted(lich.items(), key=lambda kv: -kv[1]):
        print(f"  {k:<20} {n:>6}  {PROVADZHENNIA.get(k, '')}")


# ---------- напряму з CELLAR ----------
INTERVAL_DOMENU = 0.5      # с між початками запитів до одного домену (≤ 2 запити на секунду, як у збирача)
MAKS_SPROB = 3             # спроб на запит (повтори — лише 429 і 5xx)
KESH_ZHYVO_GOD = 24        # скільки годин zhyvo відповідає з кешу
_chas = time.monotonic
_spaty = time.sleep


class Zablokovano(Exception):
    """Сервер чи середовище відмовили в доступі (401, 403, 407, 451) — дію зупинити, обхідних шляхів не шукати."""


class Klient:
    """Один клієнт на домен (аудит № 33): пауза INTERVAL_DOMENU перед кожним запитом, включно з файлами після HTTP 300
    і повторами; повтори лише на 429/5xx (Retry-After або 2, 6 с), не більше MAKS_SPROB; блокування — Zablokovano."""

    def __init__(self):
        self.ostanni = {}

    def skynuty(self):
        self.ostanni.clear()

    def zapyt(self, url, headers=None, timeout=120):
        """→ (код, тіло): 200, 300 («кілька варіантів» — тіло з посиланнями) чи 404; решта — виняток."""
        domen = urllib.parse.urlsplit(url).hostname or ""
        for sproba in range(MAKS_SPROB):
            chekaty = self.ostanni.get(domen, -1e12) + INTERVAL_DOMENU - _chas()
            if chekaty > 0:
                _spaty(chekaty)
            self.ostanni[domen] = _chas()
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return 200, r.read()
            except urllib.error.HTTPError as e:
                if e.code in (300, 404):
                    return e.code, e.read()
                if e.code in (401, 403, 407, 451):
                    raise Zablokovano(f"{domen}: HTTP {e.code}")
                if e.code not in (429, 500, 502, 503, 504) or sproba == MAKS_SPROB - 1:
                    raise
                try:
                    pauza = float((e.headers or {}).get("Retry-After") or 0)
                except (TypeError, ValueError):
                    pauza = 0
                pauza = min(max(pauza, 2 * 3 ** sproba), 60)
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if sproba == MAKS_SPROB - 1:
                    raise
                pauza = 2 * 3 ** sproba
            _spaty(pauza)
        raise RuntimeError(f"{url}: вичерпано спроби")


KLIENT = Klient()


def sparql(zapyt):
    url = SPARQL + "?" + urllib.parse.urlencode({"query": zapyt, "format": "application/sparql-results+json"})
    kod, tilo = KLIENT.zapyt(url, timeout=120)
    if kod != 200:
        raise RuntimeError(f"SPARQL: HTTP {kod}")
    return json.loads(tilo.decode("utf-8"))["results"]["bindings"]


def kesh_zhyvo(celex, mova, dani=None):
    """Кеш zhyvo на KESH_ZHYVO_GOD год: без dani — прочитати (None, якщо немає чи застарів), з dani — записати."""
    p = os.path.join(KESH, "zhyvo", f"{celex}.{mova or 'eng-fra'}.json.gz")
    if dani is not None:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.getpid()}.tmp"          # своя назва в кожного процесу (1.5.5)
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(dani, f, ensure_ascii=False)
        os.replace(tmp, p)
        return dani
    try:
        if time.time() - os.path.getmtime(p) < KESH_ZHYVO_GOD * 3600:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                return json.load(f)
    except (OSError, EOFError, ValueError, zlib.error):      # немає, порожній чи обрізаний
        pass
    return None


def html_v_tekst(b):
    t = b.decode("utf-8", "replace") if isinstance(b, bytes) else b
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</tr>|</h\d>|</div>", "\n", t)
    t = re.sub(r"(?i)</td>", " ", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"[ \t ]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def zhyvo_z_cellar(celex, mova_):
    """Метадані (SPARQL) і текст документа з CELLAR через KLIENT. → {b, tekst, dzh, movy}."""
    q = ('PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> SELECT ?d ?e ?t WHERE { '
         f'?w cdm:resource_legal_id_celex "{celex}"^^<http://www.w3.org/2001/XMLSchema#string> . '
         'OPTIONAL { ?w cdm:work_date_document ?d } OPTIONAL { ?w cdm:case-law_ecli ?e } '
         'OPTIONAL { ?x cdm:expression_belongs_to_work ?w ; cdm:expression_uses_language '
         '<http://publications.europa.eu/resource/authority/language/ENG> ; cdm:expression_title ?t } } LIMIT 5')
    b = sparql(q)
    movy = [mova_] if mova_ else ["eng", "fra"]
    tekst, dzh, zbii = "", "", False
    if b:
        for mova in movy:
            for accept in ("application/xhtml+xml", "text/html"):
                try:
                    kod, dani = KLIENT.zapyt(CELEX_URL + celex, {"Accept": accept, "Accept-Language": mova})
                    if kod == 300:
                        posyl = re.findall(r'href="(https?://publications\.europa\.eu/resource/cellar/[^"]+)"',
                                           dani.decode("utf-8", "replace"))
                        dani = b""
                        for u in list(dict.fromkeys(posyl))[:3]:
                            kod2, d2 = KLIENT.zapyt(u, {"Accept": accept})
                            if kod2 == 200 and d2 and len(d2) > 2000:
                                dani = d2
                                break
                    elif kod != 200:
                        dani = b""
                except Zablokovano:
                    raise
                except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, OSError):
                    dani, zbii = b"", True   # 5xx після обмежених повторів чи обрив — наступний варіант
                if dani and len(dani) > 2000:
                    tekst, dzh = html_v_tekst(dani), f"{mova}, {accept}"
                    break
            if tekst:
                break
    return {"b": b, "tekst": tekst, "dzh": dzh, "movy": movy, "zbii": zbii and not tekst}


def v_lokalnomu_indeksi(celex):
    """Чи є документ у вже завантаженому індексі: True / False; None — індексу в кеші немає (нічого не завантажує)."""
    koren = os.path.dirname(KESH) if REZHYM == "povnyi" else KESH
    vidpovid = None
    for p in (os.path.join(koren, "povnyi", FAILY_POVNYI["meta"]), os.path.join(koren, FAILY_CELLAR["meta"])):
        if not os.path.isfile(p):
            continue
        try:
            with contextlib.closing(sqlite3.connect(f"{pathlib.Path(p).resolve().as_uri()}?mode=ro", uri=True)) as con:
                vidpovid = con.execute("SELECT 1 FROM rishennia WHERE celex = ?", (celex,)).fetchone() is not None or bool(vidpovid)
        except sqlite3.Error:
            continue
    return vidpovid


def k_zhyvo(a):
    ident = a.ident.strip()
    if re.match(r"^6\d{4}[A-Z]{2}\d{4}", ident, re.I):
        celex = ident.upper()
    else:
        nn = norm_sprava(ident)
        if not nn:
            raise SystemExit("Номер справи (C-791/19) або CELEX (62019CJ0791)")
        n = nn[0]
        lit, num, rik = n[0], int(n.split("-")[1].split("/")[0]), n.split("/")[1]
        stolittia = "20" if int(rik) < 50 else "19"
        celex = f"6{stolittia}{rik}{lit}J{num:04d}"
    try:
        k = kesh_zhyvo(celex, a.mova)
        if k is None:
            k = zhyvo_z_cellar(celex, a.mova)
            if not k["zbii"]:
                kesh_zhyvo(celex, a.mova, k)   # невдалу спробу (помилки сервера) не кешувати
        else:
            log(f"zhyvo: з кешу (до {KESH_ZHYVO_GOD} год; щоб отримати заново — видаліть {os.path.join(KESH, 'zhyvo')})")
    except Zablokovano as e:
        raise SystemExit(f"Доступ до CELLAR заблоковано ({e}) — дію зупинено. Назвіть користувачу дію (zhyvo {celex}) і "
                         "причину; обхідних шляхів не шукати.")
    except (RuntimeError, OSError, ValueError, urllib.error.URLError) as e:
        raise SystemExit(f"CELLAR недоступний: {e}. Назвіть користувачу дію і причину; обхідних шляхів не шукати.")
    b, tekst, dzh, movy = k["b"], k["tekst"], k["dzh"], k["movy"]
    if not b:
        print(f"{celex}: у CELLAR такого документа немає (перевірте номер; для ухвал — CO, для висновків — CC).")
        return
    x = b[0]
    print(f"{sprava_z_celex(celex)} ({celex}) — {data_ua(x.get('d', {}).get('value', ''))}, "
          f"{x.get('e', {}).get('value', 'ECLI не зазначено')}")
    if x.get("t"):
        print("Назва: " + x["t"]["value"].replace("#", " | ")[:600])
    if not tekst:
        if k.get("zbii"):
            print(f"Текст {'/'.join(movy)} отримати не вдалося: сервер CELLAR відповідав помилкою (після обмежених "
                  f"повторів) — це не означає, що тексту немає; повторіть пізніше або EUR-Lex: {EURLEX}{celex}")
            return
        print(f"Тексту {'/'.join(movy)} у CELLAR немає (можливо, лише мовою провадження). EUR-Lex: {EURLEX}{celex}")
        return
    print(f"Текст: {dzh}; {len(tekst)} символів. EUR-Lex: {EURLEX}{celex}")
    if a.vyvid:
        open(a.vyvid, "w", encoding="utf-8").write(tekst + "\n\n" + DZHERELO + "\n")
        log(f"Записано: {a.vyvid}")
    elif a.shukaty:
        f = norm_tekst(a.shukaty)
        poz = [mm.start() for mm in re.finditer(re.escape(f), norm_tekst(tekst))]
        print(f"Фраза «{a.shukaty}» — {len(poz)} разів")
        for p in poz[:10]:
            print("…" + tekst[max(0, p - 400):p + 400].replace("\n", " ") + "…\n")
    else:
        print(tekst[:3000] + ("…\n(повністю — --vyvid файл.txt)" if len(tekst) > 3000 else ""))
    ye = v_lokalnomu_indeksi(celex)
    print({True: f"Документ є в індексі: пункти й резолютивна частина — tekst {celex}, реквізити — kartka {celex}. Тут — текст із CELLAR без "
                 "розбору нумерації.",
           False: "Документа немає в індексі; реквізити — з CELLAR, нумерація пунктів не розібрана.",
           None: "Реквізити — з CELLAR, нумерація пунктів не розібрана. Чи є документ в індексі, не перевірено: його ще не завантажено (indeks)."}[ye])


# ---------- EUR-Lex ----------
def gh(*arg, vkhid=None):
    r = subprocess.run(["gh", *arg], capture_output=True, text=True, input=vkhid)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500])
    return r.stdout


def k_eurlex(a):
    if not shutil.which("gh"):
        raise SystemExit("Для пошуку в EUR-Lex потрібен gh (GitHub CLI) з доступом до репозиторію cjeu-cellar. "
                         "Назвіть користувачу дію і причину; обхідних шляхів не шукати.")
    try:
        pered = json.loads(gh("api", f"repos/{REPO}/actions/workflows/eurlex.yml/runs?per_page=1"))
        ostannii_id = (pered.get("workflow_runs") or [{}])[0].get("id")
        gh("workflow", "run", "eurlex.yml", "--repo", REPO, "--ref", "main", "-f", "rezhym=poshuk",
           "-f", f"zapyt={a.zapyt}", "-f", f"storinok={a.storinok}", "-f", f"rozmir={a.rozmir}", "-f", f"mova={a.mova}",
           "-f", f"maks_vyklykiv={max(5, a.storinok * 3)}")
    except RuntimeError as e:
        raise SystemExit(f"Запуск «Пошуку EUR-Lex» не вдався: {e}. Імовірно, репозиторій {REPO} не підключено до сесії "
                         "з правом запису (add_repo, access push). Назвіть користувачу дію і причину.")
    log("Запущено «Пошук EUR-Lex»; чекаю результату (≈40–90 с)…")
    run_id, pochatok = None, time.time()
    while time.time() - pochatok < 420:
        time.sleep(10)
        runs = json.loads(gh("api", f"repos/{REPO}/actions/workflows/eurlex.yml/runs?per_page=3")).get("workflow_runs", [])
        novi = [r for r in runs if r["id"] != ostannii_id and (ostannii_id is None or r["id"] > ostannii_id)]
        if novi:
            run_id = novi[-1]["id"] if run_id is None else run_id
            run = next((r for r in runs if r["id"] == run_id), None)
            if run and run["status"] == "completed":
                if run["conclusion"] != "success":
                    raise SystemExit(f"«Пошук EUR-Lex» завершився з помилкою (запуск {run_id}): журнал — "
                                     f"https://github.com/{REPO}/actions/runs/{run_id}")
                break
    else:
        raise SystemExit("Не дочекався результату «Пошуку EUR-Lex» за 7 хв; перевірте пізніше (eurlex-poshuk/ostannii.json).")
    aktyv = gh("api", f"repos/{REPO}/releases/tags/eurlex-poshuk", "--jq",
               '.assets[] | select(.name=="ostannii.json") | .id').strip()
    o = json.loads(gh("api", f"repos/{REPO}/releases/assets/{aktyv}", "-H", "Accept: application/octet-stream"))
    if str(o.get("run_id")) != str(run_id):
        raise SystemExit(f"ostannii.json належить іншому запуску ({o.get('run_id')} ≠ {run_id}) — повторіть пізніше.")
    lok = sqlite3.connect(shliakh("meta")) if os.path.exists(shliakh("meta")) else None
    print(f"EUR-Lex: «{o.get('zapyt')}» — усього {o.get('totalhits')}, отримано {o.get('otrymano')}; викликів {o.get('vyklykiv')} "
          f"(ліміт — 1 000 на добу на всі запуски)")
    for x in o.get("rezultaty", []):
        c = x.get("celex", "")
        v_indeksi = bool(lok and lok.execute("SELECT 1 FROM rishennia WHERE celex = ?", (c,)).fetchone())
        nazva = (x.get("nazva") or "").split("#")
        print(f"  {sprava_z_celex(c):<12} {c:<18} {VYD_CELEX.get(c[5:7], '') if c.startswith('6') else ''}"
              f"{' [є в індексі]' if v_indeksi else ''}")
        print(f"      {' | '.join(n.strip() for n in nazva[:2])[:180]}")
    if a.vyvid:
        json.dump(o, open(a.vyvid, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        log(f"Записано: {a.vyvid}")


# ---------- main ----------
def filtry(sp):
    sp.add_argument("--tekst", help="FTS5 у тексті пунктів")
    sp.add_argument("--slova", help="FTS5 у назві, сторонах, ключових словах і рубриках")
    sp.add_argument("--sud")
    sp.add_argument("--vid")
    sp.add_argument("--do")
    sp.add_argument("--sklad")
    sp.add_argument("--provadzhennia")
    sp.add_argument("--derzhava")
    sp.add_argument("--dopovidach")
    sp.add_argument("--gen-advokat", dest="gen_advokat")
    sp.add_argument("--rubryka")
    sp.add_argument("--storona")
    sp.add_argument("--vytiah", action="store_true")
    sp.add_argument("--rezultat", help="результат процедури (IUROPA): successful, unfounded, inadmissible, …")
    sp.add_argument("--haluz", help="галузь: код або частина назви, через кому (перелік — haluzi)")
    sp.add_argument("--znachennia", help="значення для України: 1, 2, 3, 4 (через кому; 4 — лише внутрішні справи ЄС)")
    sp.add_argument("--sort", choices=["vidpovidnist", "data", "posylannia"], default="vidpovidnist",
                    help="posylannia — за кількістю рішень, що посилаються на це рішення")
    sp.add_argument("--limit", type=int, default=30)
    sp.add_argument("--vyvid")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--versiia", action="version", version=VERSIIA)
    ap.add_argument("--dzherelo", choices=["auto", "povnyi", "cellar"],
                    help="повний індекс (CELLAR + IUROPA, приватний) чи шар CELLAR; типово — CJEU_DZHERELO або auto")
    s = ap.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("indeks"); x.add_argument("--onovyty", action="store_true"); x.add_argument("--punkty")
    x = s.add_parser("poshuk"); filtry(x)
    x = s.add_parser("novi"); filtry(x); x.add_argument("--z", required=True)
    x = s.add_parser("kartka"); x.add_argument("ident")
    x = s.add_parser("tekst"); x.add_argument("ident"); x.add_argument("--punkty"); x.add_argument("--shukaty")
    x.add_argument("--kontekst", type=int, default=0); x.add_argument("--rezoliutyvna", action="store_true")
    x.add_argument("--vyvid")
    x = s.add_parser("liniia"); x.add_argument("ident"); filtry(x)
    x.add_argument("--hlybyna", type=int, default=1, choices=[1, 2])
    x.add_argument("--bez-punktiv", dest="bez_punktiv", action="store_true",
                   help="не завантажувати тексти пунктів (без номерів пунктів зі згадкою і без --tekst)")
    x = s.add_parser("posylannia"); x.add_argument("ident")
    x.add_argument("--napriam", choices=["vykhidni", "vkhidni", "obydva"], default="obydva")
    x.add_argument("--hlybyna", type=int, default=1); x.add_argument("--limit", type=int, default=40)
    s.add_parser("kody")
    x = s.add_parser("haluzi"); filtry(x)
    x = s.add_parser("zhyvo"); x.add_argument("ident"); x.add_argument("--mova", choices=["eng", "fra"])
    x.add_argument("--shukaty"); x.add_argument("--vyvid")
    x = s.add_parser("eurlex"); x.add_argument("zapyt"); x.add_argument("--storinok", type=int, default=1)
    x.add_argument("--rozmir", type=int, default=20); x.add_argument("--mova", default="en"); x.add_argument("--vyvid")
    a = ap.parse_args()
    if a.dzherelo:
        os.environ["CJEU_DZHERELO"] = a.dzherelo
    pereviryty_argumenty(a)
    if getattr(a, "vyvid", None):
        teka_dlia(a.vyvid)
    {"indeks": k_indeks, "poshuk": k_poshuk, "novi": k_novi, "kartka": k_kartka, "tekst": k_tekst,
     "posylannia": k_posylannia, "liniia": k_liniia, "haluzi": k_haluzi, "kody": k_kody, "zhyvo": k_zhyvo, "eurlex": k_eurlex}[a.cmd](a)


if __name__ == "__main__":
    main()
