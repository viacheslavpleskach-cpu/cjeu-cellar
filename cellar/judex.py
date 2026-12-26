"""Дані вкладки «Практика Суду ЄС» сайту Judex — лише з шару CELLAR (без даних IUROPA).

Читає cellar-meta.sqlite(.gz) щойно зібраного шару і пише judex-cj.json.gz: усі рішення Суду і Загального суду
з реквізитами, галузями права, значенням для України, кількістю рішень, що посилаються, і резолютивною частиною
(англійською чи французькою — мовою тексту; лише для рішень з REZ_Z_ROKU року, щоб файл лишався легким).
Поле «a» — дата, коли рішення вперше потрапило у файл; переноситься з попереднього файла (--poperedni).
Якщо попереднього файла немає (перший випуск), поля «a» немає ні в кого.

  python3 -I cellar/judex.py --teka vydannia [--poperedni старий/judex-cj.json.gz]

Лише стандартна бібліотека Python (і cjeu.py з кореня репозиторію — назви складу суду й видів провадження).

Походження (з 1.1.0, 20.12.2026; аудит практики № 31, п. 2 інструкції проєкту): файл для публічного сайту збирається лише
з шару CELLAR. Перед збиранням перевіряються схема (дозволені таблиці й колонки шару; таблиці й поля IUROPA, зокрема
перенесені у звичайну таблицю, — відмова), рядки (текст чи запис походження IUROPA — відмова), meta.json (ознаки
повного індексу — відмова) і SHA-256 вхідного .gz за meta.json. --perevirka-teky перевіряє, що в теці випуску лише
дозволені файли (крок публікації бере лише їх).
Автор: В'ячеслав Плескач
"""
import hashlib
import argparse
import datetime as dt
import gzip
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import cjeu  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pereklad  # noqa: E402  — український переклад (пам'ять pamiat_perekladu/ і шаблони)

VERSIIA = '1.3.0'
NAZVA = 'judex-cj.json.gz'
REZ_Z_ROKU = '2020'   # резолютивна частина — для рішень з цього року (основний файл вкладки)
DERZHAVY = {
    'AUT': 'Австрія', 'BEL': 'Бельгія', 'BGR': 'Болгарія', 'HRV': 'Хорватія', 'CYP': 'Кіпр', 'CZE': 'Чехія',
    'DNK': 'Данія', 'EST': 'Естонія', 'FIN': 'Фінляндія', 'FRA': 'Франція', 'DEU': 'Німеччина', 'GRC': 'Греція',
    'HUN': 'Угорщина', 'IRL': 'Ірландія', 'ITA': 'Італія', 'LVA': 'Латвія', 'LTU': 'Литва', 'LUX': 'Люксембург',
    'MLT': 'Мальта', 'NLD': 'Нідерланди', 'POL': 'Польща', 'PRT': 'Португалія', 'ROU': 'Румунія',
    'SVK': 'Словаччина', 'SVN': 'Словенія', 'ESP': 'Іспанія', 'SWE': 'Швеція', 'GBR': 'Велика Британія',
    'USA': 'США', 'CHE': 'Швейцарія', 'NOR': 'Норвегія', 'ISL': 'Ісландія', 'LIE': 'Ліхтенштейн',
    'JPN': 'Японія', 'CHN': 'Китай', 'ARG': 'Аргентина', 'PHL': 'Філіппіни', 'GIB': 'Гібралтар',
    'BMU': 'Бермудські Острови', 'ANT': 'Нідерландські Антильські острови', 'TUR': 'Туреччина', 'UKR': 'Україна',
}


def vidkryty(shliakh):
    """Шлях до .sqlite; .sqlite.gz розпаковується в тимчасовий файл (повертає шлях і чи видалити його)."""
    if not shliakh.endswith('.gz'):
        return shliakh, False
    fd, tmp = tempfile.mkstemp(suffix='.sqlite')
    with os.fdopen(fd, 'wb') as dst, gzip.open(shliakh, 'rb') as src:
        shutil.copyfileobj(src, dst, 1 << 20)
    return tmp, True


# Дозволена схема шару CELLAR (cellar/zbir.py, схеми 2–4): усе інше — не з CELLAR, у публічний файл не береться
TABLYTSI = {'rishennia', 'haluzi', 'posylannia', 'rishennia_fts', 'sqlite_sequence', 'sqlite_stat1'}
KOLONKY_RISHENNIA = {'celex', 'ecli', 'sprava', 'sud', 'data', 'sklad', 'provadzhennia', 'dopovidach', 'gen_advokat',
                     'derzhava', 'mova_provadzhennia', 'rubryky', 'nazva', 'storony', 'kliuchovi_slova', 'nazva_mova',
                     'tekst_mova', 'tekst_format', 'tekst_stan', 'vytiah', 'k_punktiv', 'rezoliutyvna', 'zmineno', 'vyd',
                     'spravy', 'dovidnyk', 'predmet', 'haluzi', 'znachennia_ua', 'rozbir', 'propusky', 'zbereheno'}
KOLONKY_POSYLANNIA = {'z', 'na'}
OZNAKY_META = ('iuropa_rishen', 'iuropa_onovleno', 'iuropa_ostannia_data', 'zshyto', 'teksty_iuropa', 'lyshe_iuropa',
               'shar_cellar_zibrano')
DOZVOLENI_FAILY = {'cellar-meta.sqlite.gz', 'cellar-punkty-C.sqlite.gz', 'cellar-punkty-T.sqlite.gz', 'perelik.jsonl.gz',
                   'meta.json', 'zvirka-eurlex.json', NAZVA}


def pereviryty_pokhodzhennia(c, m):
    """Відмова (SystemExit), якщо база чи meta.json мають ознаки даних IUROPA або чужі таблиці й колонки."""
    vady = []
    tabl = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    zaivi = sorted(t for t in tabl - TABLYTSI if not t.startswith('rishennia_fts_'))
    if zaivi:
        vady.append(f"таблиці поза схемою CELLAR: {', '.join(zaivi)}")
    kol = {r[1] for r in c.execute('PRAGMA table_info(rishennia)')}
    if kol - KOLONKY_RISHENNIA:
        vady.append(f"колонки rishennia поза схемою CELLAR: {', '.join(sorted(kol - KOLONKY_RISHENNIA))}")
    kol_p = {r[1] for r in c.execute('PRAGMA table_info(posylannia)')}
    if kol_p - KOLONKY_POSYLANNIA:
        vady.append(f"колонки posylannia поза схемою CELLAR: {', '.join(sorted(kol_p - KOLONKY_POSYLANNIA))}")
    n = c.execute("SELECT count(*) FROM rishennia WHERE tekst_format = 'iuropa' OR celex LIKE '%(IU%'").fetchone()[0]
    if n:
        vady.append(f"рядків походження IUROPA: {n}")
    oznaky = [k for k in OZNAKY_META if k in m] + (['dzherelo: IUROPA'] if 'IUROPA' in str(m.get('dzherelo', '')) else [])
    if oznaky:
        vady.append(f"meta.json повного індексу ({', '.join(oznaky)})")
    if vady:
        sys.exit('Відмова: дані для Judex беруться лише з шару CELLAR (п. 2 інструкції проєкту; дані IUROPA — лише в '
                 'приватному cjeu-indeks). Знайдено: ' + '; '.join(vady))


def pereviryty_khesh(gz, meta_json):
    """SHA-256 вхідного .gz має збігатися з meta.json того самого випуску (інакше — підмінений чи чужий файл)."""
    with open(meta_json, encoding='utf-8') as f:
        m = json.load(f)
    ochik = ((m.get('fajly') or {}).get(os.path.basename(gz)) or {}).get('sha256')
    h = hashlib.sha256()
    with open(gz, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    if not ochik or h.hexdigest() != ochik:
        sys.exit(f'Відмова: SHA-256 файла {os.path.basename(gz)} не збігається з meta.json випуску '
                 f'({"хешу в meta.json немає" if not ochik else "інший файл"}).')


def zaivi_faily(teka):
    """Файли теки випуску поза переліком дозволених (у реліз shar-cellar не публікуються)."""
    return sorted(n for n in os.listdir(teka) if n not in DOZVOLENI_FAILY)


def spysok(v):
    return [x for x in (v or '').split('|') if x]


def poperedni_a(shliakh):
    """{celex: a} з попереднього файла; None — попереднього файла немає (перший випуск)."""
    if not shliakh or not os.path.exists(shliakh):
        return None
    with gzip.open(shliakh, 'rt', encoding='utf-8') as f:
        d = json.load(f)
    return {r['id']: r.get('a', '') for r in d.get('rishennia', [])}


# Національний суд, що звернувся: рядок звернення, який zbir.py додає до назви (з 26.12.2026)
_SUD_ZVERNENNIA = re.compile(r"(?:Re?[a-z]{3,8} for (?:a )?prelim\w* ruling(?: from(?: the)?|:)|pr[ée]judicielle,?"
                             r"(?: (?:introduite|pr[ée]sent[ée]e) par| du| de la| de)(?: (?:le|la))?)\s+(.{3,220}?)\.?$", re.I)


def sud_zvernennia(nazva):
    m = _SUD_ZVERNENNIA.search(nazva or '')
    return m.group(1).strip() if m else ''


def zibraty(meta_db, meta_json, poperedni=None):
    with open(meta_json, encoding='utf-8') as f:
        m = json.load(f)
    onovleno = (m.get('zibrano') or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d'))[:10]
    c = sqlite3.connect(meta_db)
    pereviryty_pokhodzhennia(c, m)
    vkhidni = dict(c.execute('SELECT na, COUNT(DISTINCT z) FROM posylannia GROUP BY na'))
    haluzi = [[k, n, z] for k, n, z in c.execute('SELECT kod, nazva, znachennia FROM haluzi ORDER BY znachennia, nazva')]
    rishennia, dz = [], set()
    pam = pereklad.Pamiat()
    for (celex, ecli, sprava, data, sklad, prov, dopov, ga, derzh, nazva, storony, kl, tmova, tstan, vytiah,
         rez, spravy, hal, zn) in c.execute(
            'SELECT celex, ecli, sprava, data, sklad, provadzhennia, dopovidach, gen_advokat, derzhava, nazva, storony, '
            'kliuchovi_slova, tekst_mova, tekst_stan, vytiah, rezoliutyvna, spravy, haluzi, znachennia_ua '
            'FROM rishennia ORDER BY data DESC, celex'):
        r = {'id': celex, 's': sprava, 'd': data, 'u': 'T' if celex[5:7] == 'TJ' else 'C'}
        ss = spysok(spravy)
        if len(ss) > 1:
            r['ss'] = ss
        if sklad:
            r['k'] = cjeu.sklad_ua(sklad)
        p = [cjeu.PROVADZHENNIA.get(x, x) for x in spysok(prov)]
        if p:
            r['p'] = p
        g = [x for x in spysok(derzh) if x in DERZHAVY]
        if g:
            r['g'] = g
            dz.update(g)
        if storony:
            r['n'] = pereklad.bez_krapky(storony)
            nu = pam.nazva(storony)
            if nu and nu != r['n']:
                r['nu'] = nu
        if kl:
            r['w'] = kl
            wu = pam.slova_ua(kl)
            if wu:
                r['wu'] = wu
        zs = sud_zvernennia(nazva)
        if zs:
            r['zs'] = zs           # національний суд, що звернувся з преюдиційним запитом
        h = spysok(hal)
        if h:
            r['h'] = h
        z = spysok(zn)
        if z:
            r['z'] = z
        if dopov:
            r['dp'] = dopov.replace('|', ', ')
        if ga:
            r['ga'] = ga.replace('|', ', ')
        if ecli:
            r['e'] = ecli
        if tstan and tstan != 'ok':
            r['t'] = tstan          # reziume — лише резюме; nema — тексту англійською чи французькою немає
        if tmova and tmova != 'eng' and tstan in ('ok', 'reziume'):
            r['m'] = tmova
        if vytiah:
            r['v'] = 1
        if vkhidni.get(celex):
            r['i'] = vkhidni[celex]
        if rez and (data or '') >= REZ_Z_ROKU:
            r['r'] = pereklad.rezoliutyvna(rez, dopov)     # без прізвищ суддів і «Ainsi prononcé…» наприкінці
            ru = pam.rezoliutyvna_ua(r['r'])
            if ru:
                r['ru'] = ru
        if poperedni is not None:
            r['a'] = poperedni[celex] if celex in poperedni else onovleno
            if not r['a']:
                del r['a']
        rishennia.append(r)
    c.close()
    novykh = sum(1 for r in rishennia if r.get('a') == onovleno) if poperedni is not None else 0
    kn = lambda k: sum(1 for r in rishennia if r.get(k))
    return {
        'meta': {'pereklad': {'w': kn('w'), 'wu': kn('wu'), 'r': kn('r'), 'ru': kn('ru')}, 'onovleno': onovleno, 'zibrano': m.get('zibrano', ''), 'ostannia_data': m.get('ostannia_data_rishennia', ''),
                 'rishen': len(rishennia), 'novykh': novykh, 'rezoliutyvna_z': REZ_Z_ROKU, 'versiia': VERSIIA,
                 'dzherelo': cjeu.DZHERELO.removeprefix('Джерело: ').rstrip('.'),
                 'znachennia': cjeu.ZNACHENNIA},
        'haluzi': haluzi,
        'derzhavy': {k: DERZHAVY[k] for k in sorted(dz)},
        'rishennia': rishennia,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--teka', default='vydannia', help='тека з cellar-meta.sqlite(.gz) і meta.json; сюди ж пишеться результат')
    ap.add_argument('--poperedni', help='попередній judex-cj.json.gz (для дати додавання «a»)')
    ap.add_argument('--perevirka-teky', action='store_true',
                    help='лише перевірити, що в теці випуску немає файлів поза дозволеним переліком (код 1 — є)')
    a = ap.parse_args()
    if a.perevirka_teky:
        zaivi = zaivi_faily(a.teka)
        if zaivi:
            sys.exit(f"У теці {a.teka} файли поза дозволеним переліком (у реліз не публікуються): {', '.join(zaivi)}")
        print(f'Тека {a.teka}: лише дозволені файли ({len(os.listdir(a.teka))})')
        return
    dzh = next((os.path.join(a.teka, n) for n in ('cellar-meta.sqlite', 'cellar-meta.sqlite.gz')
                if os.path.exists(os.path.join(a.teka, n))), None)
    if not dzh:
        sys.exit(f'У теці {a.teka} немає cellar-meta.sqlite(.gz)')
    if dzh.endswith('.gz'):
        pereviryty_khesh(dzh, os.path.join(a.teka, 'meta.json'))
    shliakh, tymch = vidkryty(dzh)
    try:
        d = zibraty(shliakh, os.path.join(a.teka, 'meta.json'), poperedni_a(a.poperedni))
    finally:
        if tymch:
            os.remove(shliakh)
    if not d['rishennia']:
        sys.exit('Порожній перелік рішень — файл не записано')
    vyhid = os.path.join(a.teka, NAZVA)
    tmp = vyhid + '.tmp'
    try:                       # тимчасовий файл не має потрапити в реліз (крок публікує всю теку)
        with gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=9) as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, vyhid)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    mm = d['meta']
    print(f"{NAZVA}: {mm['rishen']} рішень, нових {mm['novykh']}, оновлено {mm['onovleno']}, "
          f"{os.path.getsize(vyhid) / 1e6:.2f} МБ")


if __name__ == '__main__':
    main()
