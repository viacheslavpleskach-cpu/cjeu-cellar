"""Дані вкладки «Практика Суду ЄС» сайту Judex — лише з шару CELLAR (без даних IUROPA).

Читає cellar-meta.sqlite(.gz) щойно зібраного шару і пише judex-cj.json.gz: усі рішення Суду і Загального суду
з реквізитами, галузями права, значенням для України, кількістю рішень, що посилаються, і резолютивною частиною
(англійською чи французькою — мовою тексту; лише для рішень з REZ_Z_ROKU року, щоб файл лишався легким).
Поле «a» — дата, коли рішення вперше потрапило у файл; переноситься з попереднього файла (--poperedni).
Якщо попереднього файла немає (перший випуск), поля «a» немає ні в кого.

  python3 -I cellar/judex.py --teka vydannia [--poperedni старий/judex-cj.json.gz]

Лише стандартна бібліотека Python (і cjeu.py з кореня репозиторію — назви складу суду й видів провадження).
Автор: В'ячеслав Плескач
"""
import argparse
import datetime as dt
import gzip
import json
import os
import shutil
import sqlite3
import sys
import tempfile

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import cjeu  # noqa: E402

VERSIIA = '1.0.0'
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


def spysok(v):
    return [x for x in (v or '').split('|') if x]


def poperedni_a(shliakh):
    """{celex: a} з попереднього файла; None — попереднього файла немає (перший випуск)."""
    if not shliakh or not os.path.exists(shliakh):
        return None
    with gzip.open(shliakh, 'rt', encoding='utf-8') as f:
        d = json.load(f)
    return {r['id']: r.get('a', '') for r in d.get('rishennia', [])}


def zibraty(meta_db, meta_json, poperedni=None):
    with open(meta_json, encoding='utf-8') as f:
        m = json.load(f)
    onovleno = (m.get('zibrano') or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d'))[:10]
    c = sqlite3.connect(meta_db)
    vkhidni = dict(c.execute('SELECT na, COUNT(DISTINCT z) FROM posylannia GROUP BY na'))
    haluzi = [[k, n, z] for k, n, z in c.execute('SELECT kod, nazva, znachennia FROM haluzi ORDER BY znachennia, nazva')]
    rishennia, dz = [], set()
    for (celex, ecli, sprava, data, sklad, prov, dopov, ga, derzh, storony, kl, tmova, tstan, vytiah,
         rez, spravy, hal, zn) in c.execute(
            'SELECT celex, ecli, sprava, data, sklad, provadzhennia, dopovidach, gen_advokat, derzhava, storony, '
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
            r['n'] = storony.rstrip('. ')
        if kl:
            r['w'] = kl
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
            r['r'] = rez
        if poperedni is not None:
            r['a'] = poperedni[celex] if celex in poperedni else onovleno
            if not r['a']:
                del r['a']
        rishennia.append(r)
    c.close()
    novykh = sum(1 for r in rishennia if r.get('a') == onovleno) if poperedni is not None else 0
    return {
        'meta': {'onovleno': onovleno, 'zibrano': m.get('zibrano', ''), 'ostannia_data': m.get('ostannia_data_rishennia', ''),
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
    a = ap.parse_args()
    dzh = next((os.path.join(a.teka, n) for n in ('cellar-meta.sqlite', 'cellar-meta.sqlite.gz')
                if os.path.exists(os.path.join(a.teka, n))), None)
    if not dzh:
        sys.exit(f'У теці {a.teka} немає cellar-meta.sqlite(.gz)')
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
