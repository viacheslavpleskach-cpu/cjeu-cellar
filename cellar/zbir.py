"""Збирач шару CELLAR: рішення Суду і Загального суду ЄС із відкритих даних Бюро публікацій ЄС.

Команди:
  perelik  — перелік рішень і метадані через SPARQL (частинами: рік × суд, кожна частина звіряється з COUNT);
  teksty   — тексти рішень (XHTML/HTML, англійською, французька — коли англійської немає) у кеш, у межах бюджету часу;
  indeks   — індекси SQLite (метадані + тексти за пунктами окремо для Суду і Загального суду), meta.json.

Запуск: python3 -I cellar/zbir.py <команда> [параметри]   (див. --help)
Не більше 2 запитів на секунду, власний User-Agent без даних власника, кеш.

Автор: В'ячеслав Плескач
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import html
import io
import json
import multiprocessing
import os
import re
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from punkty import rozbyty  # noqa: E402

SPARQL = 'https://publications.europa.eu/webapi/rdf/sparql'
CELEX_URL = 'https://publications.europa.eu/resource/celex/'
UA = 'SDI-cjeu/1.0'
INTERVAL = 0.5          # с між початками запитів (≤ 2 запити на секунду)
SKHEMA = 4  # 3 — коди довідника практики, предметна галузь, галузі (haluzi.csv) і значення для України;
            # 4 (20.12.2026, аудит практики № 26, 29) — стан розбору нумерації (rozbir, propusky), повна резолютивна
            # частина, повнота переліку й стан звірки з EUR-Lex у meta.json (povnota, zvirka_eurlex.stan)
# Рішення: JUDG і JUDG_EXTRACT (рішення, опубліковані витягом; 196 рішень Загального суду станом на 14.12.2026)
TYPY = ('<http://publications.europa.eu/resource/authority/resource-type/JUDG>',
        '<http://publications.europa.eu/resource/authority/resource-type/JUDG_EXTRACT>')
VALUES_TYPY = 'VALUES ?typ { ' + ' '.join(TYPY) + ' }'
SUDY = {'CJ': 'Суд', 'TJ': 'Загальний суд'}
DZHERELO = ('Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз; '
            'тексти рішень — Суд Європейського Союзу')
MAKS_POMYLOK_POSPIL = 25  # стільки документів поспіль з помилкою — сервер недоступний, ланку зупинити
POVTORNO_DNIV = 30      # через скільки днів знову пробувати англійський текст, резюме чи відсутній текст
PLAN_VERSIIA = 2        # версія плану запитів (plan): коли план доповнено новими варіантами, записи журналу
                        # старішої версії без англійського тексту пробуються знову, не чекаючи POVTORNO_DNIV
                        # (2 — запасний XHTML для документів fmx4 без xml, 15.12.2026)

MAKS_POVTORIV = 8       # стільки разів щонайбільше запитувати групу рік × суд, поки є застарілі чи порожні записи

_ostannii = [0.0]


# ---------- HTTP ----------

def zapyt(url, data=None, headers=None, timeout=120, sprob=4):
    """GET/POST з обмеженням частоти і повторами. 404 → None."""
    hdr = {'User-Agent': UA}
    hdr.update(headers or {})
    for i in range(sprob):
        chekaty = _ostannii[0] + INTERVAL - time.monotonic()
        if chekaty > 0:
            time.sleep(chekaty)
        _ostannii[0] = time.monotonic()
        req = urllib.request.Request(url, data=data, headers=hdr)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code not in (429, 500, 502, 503, 504) or i == sprob - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if i == sprob - 1:
                raise
        time.sleep(5 * 3 ** i)
    return None


def sparql(query):
    data = urllib.parse.urlencode({'query': query}).encode()
    raw = zapyt(SPARQL, data=data, headers={'Accept': 'text/csv',
                                            'Content-Type': 'application/x-www-form-urlencoded'}, timeout=300)
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8'))))


# ---------- perelik ----------

Q_COUNT = '''PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT ?sud (COUNT(DISTINCT ?celex) AS ?n) WHERE {
 %(typy)s
 ?w cdm:work_has_resource-type ?typ ;
    cdm:resource_legal_id_celex ?c .
 BIND(STR(?c) AS ?celex) BIND(SUBSTR(?celex, 6, 2) AS ?sud)
 FILTER(STRSTARTS(?celex, "6%(rik)d") && !CONTAINS(?celex, "_") && (?sud = "CJ" || ?sud = "TJ"))
} GROUP BY ?sud'''

# MIN/MAX по датах у цьому SPARQL дають хибні значення — дати беремо текстом і рахуємо в Python.
Q_META = '''PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?celex (SAMPLE(?ecli0) AS ?ecli) (GROUP_CONCAT(DISTINCT STR(?d0);separator="|") AS ?data)
 (GROUP_CONCAT(DISTINCT ?formS;separator="|") AS ?sklad) (GROUP_CONCAT(DISTINCT ?procS;separator="|") AS ?provadzhennia)
 (GROUP_CONCAT(DISTINCT ?judgeN;separator="|") AS ?dopovidach) (GROUP_CONCAT(DISTINCT ?agN;separator="|") AS ?gen_advokat)
 (GROUP_CONCAT(DISTINCT ?ctry;separator="|") AS ?derzhava) (GROUP_CONCAT(DISTINCT ?plang;separator="|") AS ?mova_provadzhennia)
 (GROUP_CONCAT(DISTINCT ?rubL;separator="|") AS ?rubryky) (GROUP_CONCAT(DISTINCT ?citedC;separator="|") AS ?tsytuie)
 (SAMPLE(?tEn) AS ?nazva_en) (SAMPLE(?tFr) AS ?nazva_fr) (GROUP_CONCAT(DISTINCT STR(?mod0);separator="|") AS ?zmineno)
 (GROUP_CONCAT(DISTINCT ?mtEn;separator="|") AS ?formaty_en) (GROUP_CONCAT(DISTINCT ?mtFr;separator="|") AS ?formaty_fr)
 (GROUP_CONCAT(DISTINCT STRAFTER(STR(?typ), "resource-type/");separator="|") AS ?vyd)
WHERE {
 %(typy)s
 ?w cdm:work_has_resource-type ?typ ;
    cdm:resource_legal_id_celex ?c ; cdm:work_date_document ?d0 .
 BIND(STR(?c) AS ?celex)
 FILTER(STRSTARTS(?celex, "%(prefix)s") && !CONTAINS(?celex, "_"))
 OPTIONAL { ?w cdm:case-law_ecli ?ecli0 }
 OPTIONAL { ?w <http://publications.europa.eu/ontology/cdm/cmr#lastModificationDate> ?mod0 }
 OPTIONAL { ?w cdm:case-law_delivered_by_court-formation ?f . BIND(STRAFTER(STR(?f), "formjug/") AS ?formS) }
 OPTIONAL { ?w cdm:case-law_has_procjur ?pj . BIND(STRAFTER(STR(?pj), "procjur/") AS ?procS) }
 OPTIONAL { ?w cdm:case-law_delivered_by_judge ?j . ?j cdm:agent_name ?judgeN }
 OPTIONAL { ?w cdm:case-law_delivered_by_advocate-general ?a . ?a cdm:agent_name ?agN }
 OPTIONAL { ?w cdm:case-law_originates_in_country ?co . BIND(STRAFTER(STR(?co), "country/") AS ?ctry) }
 OPTIONAL { ?w cdm:case-law_uses_procedure_language ?l . BIND(STRAFTER(STR(?l), "language/") AS ?plang) }
 OPTIONAL { ?w cdm:case-law_is_about_concept_new_case-law ?r . ?r skos:prefLabel ?rubL FILTER(lang(?rubL) = "en") }
 OPTIONAL { ?w cdm:work_cites_work ?cw . ?cw cdm:resource_legal_id_celex ?cc .
            BIND(STR(?cc) AS ?citedC) FILTER(STRSTARTS(?citedC, "6")) }
 OPTIONAL { ?e cdm:expression_belongs_to_work ?w ;
               cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> ;
               cdm:expression_title ?tEn }
 OPTIONAL { ?e2 cdm:expression_belongs_to_work ?w ;
               cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/FRA> ;
               cdm:expression_title ?tFr }
 OPTIONAL { ?e3 cdm:expression_belongs_to_work ?w ;
               cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> .
            ?m3 cdm:manifestation_manifests_expression ?e3 ; cdm:manifestation_type ?mt3 . BIND(STR(?mt3) AS ?mtEn) }
 OPTIONAL { ?e4 cdm:expression_belongs_to_work ?w ;
               cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/FRA> .
            ?m4 cdm:manifestation_manifests_expression ?e4 ; cdm:manifestation_type ?mt4 . BIND(STR(?mt4) AS ?mtFr) }
} GROUP BY ?celex'''

# Категорії: коди нового довідника практики (fd_578, ієрархічні: 4.08.01…) і предметна галузь (subject matter, усі роки).
# Окремим легким запитом — щоб не множити рядки основного (≈1 с на рік × суд).
Q_KAT = '''PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT ?celex (GROUP_CONCAT(DISTINCT ?dn;separator="|") AS ?dovidnyk) (GROUP_CONCAT(DISTINCT ?sm;separator="|") AS ?predmet)
WHERE {
 %(typy)s
 ?w cdm:work_has_resource-type ?typ ; cdm:resource_legal_id_celex ?c .
 BIND(STR(?c) AS ?celex)
 FILTER(STRSTARTS(?celex, "%(prefix)s") && !CONTAINS(?celex, "_"))
 OPTIONAL { ?w cdm:case-law_is_about_concept_new_case-law ?x . BIND(STRAFTER(STR(?x), "fd_578/") AS ?dn) }
 OPTIONAL { ?w cdm:resource_legal_is_about_subject-matter ?s . BIND(STRAFTER(STR(?s), "subject-matter/") AS ?sm) }
} GROUP BY ?celex'''

SPYSKY = ('sklad', 'provadzhennia', 'dopovidach', 'gen_advokat', 'derzhava', 'mova_provadzhennia',
          'rubryky', 'tsytuie', 'formaty_en', 'formaty_fr', 'vyd')


def _zapys(r):
    z = {'celex': r['celex'], 'ecli': r['ecli']}
    for k in SPYSKY:
        z[k] = sorted(filter(None, r[k].split('|')))
    daty = sorted(filter(None, r['data'].split('|')))
    z['data'] = daty[0][:10] if daty else ''
    zm = sorted(filter(None, r['zmineno'].split('|')))
    z['zmineno'] = zm[-1][:19] if zm else ''
    z['nazva_en'] = r['nazva_en']
    z['nazva_fr'] = r['nazva_fr']
    return z


POLIA_ZAPYSU = SPYSKY + ('ecli', 'data', 'nazva_en', 'nazva_fr')


def novishyi(z1, z2):
    """Повніший із двох записів того самого рішення. SPARQL CELLAR відповідає з кількох копій бази, і частина їх відстає:
    той самий запит то дає повний запис, то старий — без назви, складу, ключових слів (27.12.2026: 62 рішення з 459 у групі
    2024 CJ). Ознака — lastModificationDate: запис з новішою датою жодного разу не був порожнішим. За рівних дат — z1,
    а посилання (tsytuie), які копії віддають неоднаково й за тієї самої дати, об'єднуються."""
    if z2['zmineno'] > z1['zmineno']:
        return dict(z2)
    z1 = dict(z1)
    if z2['zmineno'] == z1['zmineno']:
        z1['tsytuie'] = sorted(set(z1['tsytuie']) | set(z2['tsytuie']))
    return z1


def zlyty_z_poperednim(z, p):
    """Новий запис і запис попереднього переліку: беремо новіший за датою зміни; поле, порожнє в ньому, а в іншому
    заповнене, не затираємо — переносимо й називаємо в pereneseno (індекс рахує такі рішення)."""
    if not p:
        return z
    r = novishyi(z, p)
    inshyi = p if r['zmineno'] == z['zmineno'] else z
    r.pop('zbereheno', None)
    r.pop('pereneseno', None)
    pereneseno = [k for k in POLIA_ZAPYSU if not r.get(k) and inshyi.get(k)]
    for k in pereneseno:
        r[k] = inshyi[k]
    if pereneseno:
        r['pereneseno'] = pereneseno
    for k in ('dovidnyk', 'predmet'):       # коди категорій оновлює dodaty_katehorii; до того — попередні
        if p.get(k):
            r[k] = p[k]
    return r


def sumnivni(zapysy, poperedni, sohodni=None):
    """Рішення, відповідь про які схожа на відповідь копії, що відстає: дата зміни старіша, ніж у попередньому переліку,
    або немає назви жодною мовою (для рішень, старших за 3 роки, — лише коли раніше назва була)."""
    mezha = ((sohodni or dt.date.today()) - dt.timedelta(days=3 * 365)).isoformat()
    r = []
    for c, z in zapysy.items():
        p = poperedni.get(c) or {}
        bez_nazvy = not z['nazva_en'] and not z['nazva_fr']
        if z['zmineno'] < p.get('zmineno', '') or (bez_nazvy and (z['data'] >= mezha or p.get('nazva_en') or p.get('nazva_fr'))):
            r.append(c)
    return r


def hrupa(pref, n, poperedni):
    """Записи групи рік × суд: рівно n рішень (COUNT) і, поки є сумнівні, повторні запити з відбором новішого запису."""
    zap = {}
    nevdach = 0
    for sproba in range(1, MAKS_POVTORIV + 1):
        rows = sparql(Q_META % {'prefix': pref, 'typy': VALUES_TYPY})
        if len(rows) != n:
            nevdach += 1
            print(f'  {pref}: отримано {len(rows)} замість {n}, повтор', flush=True)
            if nevdach >= 3 and not zap:
                sys.exit(f'ПОМИЛКА: {pref} — кількість не збігається з COUNT ({len(rows)} ≠ {n}); перелік не збережено')
            time.sleep(15)
            continue
        for r in rows:
            z = _zapys(r)
            zap[z['celex']] = novishyi(zap[z['celex']], z) if z['celex'] in zap else z
        s = sumnivni(zap, poperedni)
        if not s:
            break
        print(f'  {pref}: запит {sproba} — застарілих чи без назви {len(s)}', flush=True)
        if sproba < MAKS_POVTORIV:
            time.sleep(5)
    return zap


def cmd_perelik(a):
    rik_do = dt.date.today().year
    rik_z = a.z_roku or 1954
    zapysy, poperedni = {}, {}
    if os.path.exists(a.vyhid):
        with gzip.open(a.vyhid, 'rt', encoding='utf-8') as f:
            for line in f:
                z = json.loads(line)
                if a.z_roku and int(z['celex'][1:5]) < rik_z:
                    zapysy[z['celex']] = z
                else:
                    poperedni[z['celex']] = z
        if a.z_roku:
            print(f'попередній перелік: {len(zapysy)} рішень до {rik_z} р. залишено без змін')
    for rik in range(rik_z, rik_do + 1):
        k = {x['sud']: int(x['n']) for x in sparql(Q_COUNT % {'rik': rik, 'typy': VALUES_TYPY})}
        for sud in ('CJ', 'TJ'):
            n = k.get(sud, 0)
            if not n:
                continue
            for c, z in hrupa(f'6{rik}{sud}', n, poperedni).items():
                zapysy[c] = zlyty_z_poperednim(z, poperedni.get(c))
            print(f'{rik} {sud}: {n}', flush=True)
    zbereheno = zberehty_znykli(zapysy, poperedni)
    if zbereheno:
        print(f'УВАГА: {sum(zbereheno.values())} рішень попереднього переліку цього разу не повернуто SPARQL '
              f'(групи: {", ".join(f"{k} — {v}" for k, v in sorted(zbereheno.items()))}); записи збережено з позначкою '
              '«zbereheno», індекс позначить перелік неповним', flush=True)
    per = [z for z in zapysy.values() if z.get('pereneseno')]
    if per:
        print(f'УВАГА: у {len(per)} рішень CELLAR цього разу не віддав полів, заповнених раніше, — їх перенесено з '
              'попереднього переліку (поле «pereneseno»)', flush=True)
    dodaty_katehorii(zapysy)
    os.makedirs(os.path.dirname(os.path.abspath(a.vyhid)), exist_ok=True)
    tmp = a.vyhid + '.tmp'
    with gzip.open(tmp, 'wt', encoding='utf-8') as f:
        for c in sorted(zapysy):
            f.write(json.dumps(zapysy[c], ensure_ascii=False) + '\n')
    os.replace(tmp, a.vyhid)
    print(f'перелік: {len(zapysy)} рішень → {a.vyhid}')


def zberehty_znykli(zapysy, poperedni):
    """Рішення попереднього переліку, яких цього разу SPARQL не повернув (у т. ч. ціла група рік × суд, якої немає
    в COUNT), не зникають: запис зберігається з позначкою zbereheno (дата першого зникнення) — індекс рахує їх і
    позначає перелік неповним (аудит практики № 29, 20.12.2026). Повернуті записи позначку втрачають самі (новий запис).
    Повертає {«рік суд»: кількість збережених}."""
    sohodni = dt.date.today().isoformat()
    hrupy = {}
    for c, z in poperedni.items():
        if c in zapysy:
            continue
        z = dict(z)
        z['zbereheno'] = z.get('zbereheno') or sohodni
        zapysy[c] = z
        k = f'{c[1:5]} {c[5:7]}'
        hrupy[k] = hrupy.get(k, 0) + 1
    return hrupy


def dodaty_katehorii(zapysy):
    """Коди довідника практики й предметної галузі для всіх років переліку (≈150 легких запитів, кілька хвилин).
    Помилка запиту не зупиняє перелік: у записах лишаються попередні коди (якщо були). Порожня відповідь теж не затирає
    їх; рубрики без жодного коду — ознака копії бази, що відстає, тож групу запитуємо ще раз (до 3 запитів)."""
    chastyny = sorted({c[:7] for c in zapysy})
    pomylok = 0
    for pref in chastyny:
        for _ in range(3):
            try:
                rows = sparql(Q_KAT % {'prefix': pref, 'typy': VALUES_TYPY})
            except Exception as e:  # noqa: BLE001
                pomylok += 1
                print(f'  категорії {pref}: {str(e)[:120]}', flush=True)
                break
            bez_kodiv = False
            for r in rows:
                z = zapysy.get(r['celex'])
                if z is None:
                    continue
                for k in ('dovidnyk', 'predmet'):
                    kody = sorted(filter(None, r[k].split('|')))
                    if kody or k not in z:
                        z[k] = kody
                bez_kodiv = bez_kodiv or bool(z.get('rubryky') and not z['dovidnyk'])
            if not bez_kodiv:
                break
    print(f'категорії: {len(chastyny)} частин, помилок {pomylok}', flush=True)


HALUZI_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'haluzi.csv')
# Ознаки змісту (у ланцюжку ключових слів, рубриках чи назві) — галузі, яких довідник практики не виділяє. Стаття 19 — лише
# з «TEU»: «second subparagraph of Article 19(1)» є і в директиві про ПДВ (C-488/07; 26.12.2026)
ZMIST = {
    'sudova_vlada': re.compile(
        r'independence of (?:the )?(?:judges|judiciary|courts|national courts|the judicial)|judicial independence|'
        r'Article 19\(1\)(?:, second subparagraph,)? TEU|irremovab|tribunal previously established by law|'
        r'disciplinary (?:regime|proceedings|liability|chamber)[^#|]{0,60}judge|judges?[^#|]{0,60}disciplinary|'
        r'Article 2 TEU|values of the (?:European )?Union|breaches of the principles of the rule of law', re.I),
    'spravedlyvyi_sud': re.compile(r'effective judicial protection|Article 47 of the Charter|right to a fair trial|'
                                   r'right to an effective remedy', re.I),
}
# Ті самі галузі за текстом пунктів: щонайменше POROH_PUNKTIV пунктів зі згадкою (вибірка 2017–2026: незалежність
# суддів — 90 рішень Суду з порогом 3, зокрема C-64/16, C-585/18, C-216/18, C-487/19; ланцюжок ключових слів
# преюдиційних рішень цього часто не містить)
# Дисциплінарна відповідальність суддів — теж ознака галузі «судова влада» (19.12.2026: C-792/22 мала лише 2 пункти
# про незалежність, а про дисциплінарну відповідальність судді — 6; на індексі 19.12.2026 правило додає C-55/20,
# C-792/22, C-680/25). «Судді» поруч обов'язково — інакше потрапили б дисциплінарні справи службовців ЄС.
ZMIST_PUNKTIV = {
    'sudova_vlada': re.compile(r'independence of (?:the )?(?:judges|judiciary|courts|national courts)|judicial independence|'
                               r'Article 19\(1\) TEU|irremovab|tribunal previously established by law|'
                               r'disciplinary (?:regime|proceedings|liability|offen[cs]es?|sanctions?|penalt(?:y|ies)|chamber|'
                               r'investigation|procedure)[^.;]{0,100}\bjudges?\b|\bjudges?\b[^.;]{0,100}\bdisciplinary\b', re.I),
    'spravedlyvyi_sud': re.compile(r'Article 47 of the Charter|effective judicial protection', re.I),
}
POROH_PUNKTIV = 3
# Назви цитованих рішень («Commission v Poland (Disciplinary regime for judges)») — не зміст рішення: без цього
# рішення з інших галузей, що лише цитують C-791/19 щодо процедури (C-45/21, C-158/21, C-638/19), потрапляли б у галузь
NAZVY_SPRAV = re.compile(r'\((?:Disciplinary regime for judges|Independence of (?:the )?(?:Supreme Court|ordinary courts)|'
                         r'Retirement age of judges|Muzzle law|Independence and private life of judges)[^)]*\)', re.I)


def haluzi_za_punktamy(punkty):
    teksty = [NAZVY_SPRAV.sub('', p['tekst']) for p in punkty]
    return {k for k, rx in ZMIST_PUNKTIV.items() if sum(1 for t in teksty if rx.search(t)) >= POROH_PUNKTIV}


def chytaty_haluzi(shliakh=HALUZI_CSV):
    with open(shliakh, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def haluzi_rishennia(dovidnyk, predmet, tekst, haluzi, dodatkovi=()):
    """Галузі рішення: код довідника — до галузі з найдовшим збіжним префіксом (1.04.03.47 → spravedlyvyi_sud, а не
    osnovni_prava); предметна галузь — точний збіг коду; ознаки змісту — ZMIST.
    Повертає (ключі галузей, види значення для України рядком «|2|3|»: 1 — Угода прямо відсилає до практики Суду ЄС,
    2 — наближення законодавства, 3 — загальні стандарти правовладдя й прав людини, 4 — внутрішні справи ЄС)."""
    pref = [(p, h['kod']) for h in haluzi for p in h['dovidnyk'].split('|') if p]
    sm = {k: h['kod'] for h in haluzi for k in h['predmet'].split('|') if k}
    riven = {h['kod']: int(h['znachennia']) for h in haluzi}
    kody = set()
    for d in dovidnyk:
        kr = [(len(p), k) for p, k in pref if d == p or d.startswith(p + '.')]
        if kr:
            kody.add(max(kr)[1])
    kody |= {sm[x] for x in predmet if x in sm}
    for k, rx in ZMIST.items():
        if tekst and rx.search(tekst):
            kody.add(k)
    kody |= set(dodatkovi)
    poriadok = [h['kod'] for h in haluzi]
    kody = sorted(kody, key=poriadok.index)
    zn = {riven[k] for k in kody}
    if len(zn) > 1:
        zn.discard(4)  # «внутрішні справи ЄС» — лише коли інших видів значення немає (процесуальні коди 3.x є майже скрізь)
    zn = sorted(zn)
    return kody, ('|' + '|'.join(map(str, zn)) + '|') if zn else ''



def chytaty_perelik(shliakh):
    with gzip.open(shliakh, 'rt', encoding='utf-8') as f:
        return [json.loads(line) for line in f]


# ---------- teksty ----------

def koshyk(celex):
    """Група кешу за роком справи (для архівів релізу kesh-tekstiv)."""
    r = int(celex[1:5])
    for mezha, nazva in ((1989, '1954-1989'), (1999, '1990-1999'), (2004, '2000-2004'), (2009, '2005-2009'),
                         (2014, '2010-2014'), (2019, '2015-2019'), (2022, '2020-2022')):
        if r <= mezha:
            return nazva
    return '2023-dali'


def posylannia_300(tilo, maks=4):
    """Посилання на файли зі сторінки HTTP 300 «Multiple-Choice Response» CELLAR (лише publications.europa.eu)."""
    t = tilo.decode('utf-8', 'replace') if isinstance(tilo, bytes) else (tilo or '')
    usi = re.findall(r'href="(https?://publications\.europa\.eu/resource/cellar/[^"]+)"', t)
    return list(dict.fromkeys(usi))[:maks]


def plan(z):
    """Які запити робити: (Accept, мова, розширення). XHTML через узгодження вмісту віддається для документів
    нового конвеєра (є маніфестація xml) — його першим; для решти першим HTML, а XHTML — запасним: старі документи
    (fmx4 без xml) на XHTML часто дають 404, а частина з них на HTML дає 300 («кілька варіантів»), зате XHTML віддає."""
    p = []
    for mova, formaty in (('eng', z['formaty_en']), ('fra', z['formaty_fr'])):
        f = set(formaty)
        varianty = []
        if 'xhtml' in f and 'xml' in f:
            varianty.append(('application/xhtml+xml', mova, 'html'))
        if 'html' in f or ('xhtml' in f and 'xml' not in f):
            varianty.append(('text/html', mova, 'oldhtml'))  # старі документи: HTML віддається і без маніфестації html
        if 'xhtml' in f and 'xml' not in f:
            varianty.append(('application/xhtml+xml', mova, 'html'))  # запасний варіант (HTTP 300 на HTML)
        p += varianty
    return p


def _dniv(iso):
    try:
        return (dt.date.today() - dt.date.fromisoformat(iso[:10])).days
    except (ValueError, TypeError):
        return 10 ** 6


def zminenyi_pislia_tekstu(z, j):
    """Документ змінено в CELLAR (lastModificationDate) після того, як отримано його текст (аудит № 29). Версія тексту —
    tekst_zmineno; записи без неї — за днем спроби. Записи збірки 20.12.2026 13:30 мають zmineno без tekst_zmineno:
    тоді версію записано, а текст не запитано (цикл обривався на «текст цією мовою вже є») — запитати знову."""
    if j.get('stan') not in ('ok', 'reziume') or not z.get('zmineno'):
        return False
    if j.get('tekst_zmineno'):
        return z['zmineno'][:19] > j['tekst_zmineno'][:19]
    if j.get('zmineno'):
        return True
    return bool(j.get('sproba')) and z['zmineno'][:10] > j['sproba'][:10]


def potribno(z, zh):
    """Чи треба (ще раз) завантажувати текст."""
    if not plan(z):
        return False
    j = zh.get(z['celex'])
    if not j:
        return True
    if j['stan'] == 'pomylka':
        return j.get('sproba') != dt.date.today().isoformat()  # помилка сервера — знову в наступному запуску
    ye_eng = bool(z['formaty_en'])
    # документ змінено в CELLAR після завантаження (lastModificationDate) — текст отримати знову (аудит № 29)
    if zminenyi_pislia_tekstu(z, j):
        return True
    if j['stan'] == 'ok' and (j['mova'] == 'eng' or not ye_eng):
        return False
    if j.get('plan', 1) < PLAN_VERSIIA:
        return True  # план запитів доповнено після попередньої спроби
    return _dniv(j.get('sproba', '')) >= POVTORNO_DNIV


def cmd_teksty(a):
    perelik = chytaty_perelik(a.perelik)
    os.makedirs(a.kesh, exist_ok=True)
    zh_path = os.path.join(a.kesh, 'zhurnal.json')
    zh = json.load(open(zh_path, encoding='utf-8')) if os.path.exists(zh_path) else {}
    cherha = sorted((z for z in perelik if potribno(z, zh)), key=lambda z: z['data'], reverse=True)
    print(f'у переліку {len(perelik)}; у черзі {len(cherha)}', flush=True)
    kinets = time.monotonic() + a.hvylyn * 60
    zrobleno, zmineni_koshyky = 0, set()
    sohodni = dt.date.today().isoformat()

    def zberehty():
        tmp = zh_path + '.tmp'
        json.dump(zh, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, sort_keys=True)
        os.replace(tmp, zh_path)

    pomylok, pomylok_pospil, prychyna_zupynky = 0, 0, ''
    try:
        zrobleno, pomylok, pomylok_pospil, prychyna_zupynky = _teksty_tsykl(
            a, cherha, zh, kinets, sohodni, zmineni_koshyky, zberehty)
    finally:
        zberehty()
        zalyshok = sum(1 for z in perelik if potribno(z, zh) and not zh.get(z['celex'], {}).get('sproba') == sohodni)
        print(f'опрацьовано {zrobleno}; з помилкою сервера {pomylok}; залишилося {zalyshok}; '
              f'змінені групи кешу: {", ".join(sorted(zmineni_koshyky)) or "—"}'
              + (f'; ланку зупинено: {prychyna_zupynky}' if prychyna_zupynky else ''))
        if a.stan:
            json.dump({'oprats': zrobleno, 'pomylok': pomylok, 'zalyshok': zalyshok,
                       'koshyky': sorted(zmineni_koshyky), 'zupynka': prychyna_zupynky},
                      open(a.stan, 'w', encoding='utf-8'), ensure_ascii=False)


def _teksty_tsykl(a, cherha, zh, kinets, sohodni, zmineni_koshyky, zberehty):
    zrobleno, pomylok, pomylok_pospil = 0, 0, 0
    for z in cherha:
        if time.monotonic() > kinets:
            break
        if pomylok_pospil >= MAKS_POMYLOK_POSPIL:
            return zrobleno, pomylok, pomylok_pospil, f'{pomylok_pospil} документів поспіль з помилкою сервера'
        c = z['celex']
        stare = zh.get(c)
        zminenyi = bool(stare) and zminenyi_pislia_tekstu(z, stare)
        kraschyi = None   # (дані, мова, розширення, результат розбиття)
        pomylka = ''
        for accept, mova, ext in plan(z):
            if stare and stare['stan'] == 'ok' and stare['mova'] == mova and not zminenyi:
                break  # далі в плані — те, що вже є (документ не змінювався після отримання тексту)
            if zminenyi and stare['stan'] == 'ok' and mova != stare['mova']:
                continue  # змінений документ — лише та сама мова, що вже є в кеші
            try:
                varianty = [zapyt(CELEX_URL + c, headers={'Accept': accept, 'Accept-Language': mova})]
            except urllib.error.HTTPError as e:
                if e.code != 300:
                    pomylka = f'{type(e).__name__}: {str(e)[:80]}'
                    continue
                # «кілька варіантів»: маніфестація має кілька файлів (напр. ECR_… і 2014_texte_…) — брати їх напряму
                try:
                    varianty = [zapyt(u, headers={'Accept': accept}) for u in posylannia_300(e.read())]
                except Exception as e2:
                    pomylka = f'{type(e2).__name__}: {str(e2)[:80]}'
                    continue
                if not varianty:
                    pomylka = 'HTTP 300 без посилань на файли'
                    continue
            except Exception as e:  # 5xx після повторів, обрив з'єднання — пробувати наступний варіант
                pomylka = f'{type(e).__name__}: {str(e)[:80]}'
                continue
            for dani in varianty:
                if not dani or len(dani) < 2000:
                    continue
                r = rozbyty(dani)
                if r['punkty'] and not (kraschyi and kraschyi[3]['punkty']):
                    kraschyi = (dani, mova, ext, r)
                    break
                if kraschyi is None:
                    kraschyi = (dani, mova, ext, r)  # лише резюме — запам'ятати як запасне
            if kraschyi and kraschyi[3]['punkty']:
                break
        zapys = dict(stare or {})
        zapys['sproba'] = sohodni
        zapys['plan'] = PLAN_VERSIIA
        zapys.pop('zmineno', None)   # ключ збірки 20.12.2026 13:30 (версію записано без запиту тексту)
        if z.get('zmineno') and kraschyi:
            zapys['tekst_zmineno'] = z['zmineno']  # версія CELLAR, з якою отримано текст (повторне отримання — № 29)
        elif zminenyi:
            zapys['zmineno'] = z['zmineno']   # змінений документ не отримано (помилка) — спробувати в наступній збірці
        if kraschyi and (kraschyi[3]['punkty'] or not (stare and stare['stan'] == 'ok')) and not (
                zminenyi and stare and stare['stan'] == 'ok' and not kraschyi[3]['punkty']):
            dani, mova, ext, r = kraschyi
            k = koshyk(c)
            os.makedirs(os.path.join(a.kesh, k), exist_ok=True)
            for f in (stare or {}).get('f', '').split('|'):
                if f and os.path.exists(os.path.join(a.kesh, f)):
                    os.remove(os.path.join(a.kesh, f))
            f = f'{k}/{c}.{mova}.{ext}.gz'
            with gzip.open(os.path.join(a.kesh, f), 'wb', compresslevel=6) as g:
                g.write(dani)
            zapys.update({'f': f, 'mova': mova, 'format': r['format'], 'k': len(r['punkty']),
                          'stan': 'ok' if r['punkty'] else 'reziume'})
            zmineni_koshyky.add(k)
        elif pomylka and not (stare and stare['stan'] in ('ok', 'reziume')):
            zapys.update({'f': '', 'mova': '', 'format': '', 'k': 0, 'stan': 'pomylka', 'pomylka': pomylka})
        elif not stare:
            zapys.update({'f': '', 'mova': '', 'format': '', 'k': 0, 'stan': 'nema'})
        if pomylka and not kraschyi:
            pomylok += 1
            pomylok_pospil += 1
            print(f'  {c}: {pomylka}', flush=True)
        else:
            pomylok_pospil = 0
            zapys.pop('pomylka', None)
        zh[c] = zapys
        zrobleno += 1
        if zrobleno % 200 == 0:
            zberehty()
            print(f'  {zrobleno}/{len(cherha)}', flush=True)
    return zrobleno, pomylok, pomylok_pospil, ''


# ---------- indeks ----------

def sprava(celex):
    # 62019CJ0791 -> C-791/19; 62013TJ0088 -> T-88/13
    sud = {'C': 'C', 'T': 'T'}.get(celex[5], celex[5])
    try:
        return f'{sud}-{int(celex[7:11])}/{celex[3:5]}'
    except ValueError:
        return celex


_NOMER = re.compile(r'\b([CT])\s*[-\u2010\u2011\u2013]\s*(\d{1,4})\s*/\s*(\d{2})\b')


def spravy_z_nazvy(t, celex):
    """Усі номери справ з частини назви «Case …» / «Joined cases …» / «Affaire(s) …»: «|C-585/18|C-624/18|C-625/18|».
    Старі номери без літери суду («Joined cases 28 to 30-62», «73 and 74-63») — як C-28/62 … C-30/62."""
    usi = [sprava(celex)]
    ch = [x.strip() for x in (t or '').split('#')]
    chastyna = next((x for x in reversed(ch) if x.lower().startswith(('case', 'joined', 'affaire', 'jointes'))), '')
    for sud, n, rik in _NOMER.findall(chastyna):
        usi.append(f'{sud}-{int(n)}/{rik}')
    rik = re.search(r'[-/](\d{2})\.?$', chastyna)
    if len(usi) == 1 and rik:  # старий запис: «28 to 30-62», «73 and 74-63»
        chysla = [int(x) for x in re.findall(r'\d{1,4}', chastyna[:rik.start()])]
        if re.search(r'\b(to|à)\b', chastyna) and len(chysla) == 2 and 0 < chysla[1] - chysla[0] < 50:
            chysla = list(range(chysla[0], chysla[1] + 1))
        usi += [f'{celex[5] if celex[5] in "CT" else "C"}-{x}/{rik.group(1)}' for x in chysla]
    return '|' + '|'.join(dict.fromkeys(usi)) + '|'


# Частина назви з номером справи: «Case C-…», «Joined Cases …», «Affaire …», зрідка — лише «C-384/19.»
_CHASTYNA_SPRAVA = re.compile(r'^(?:cases?|joined|affaires?|jointes)\b|^[CT]\s*[-\u2010\u2011\u2013]\s*\d+\s*/\s*\d', re.I)
# Рядок про звернення національного суду — не ключові слова. У джерелі трапляються описки: «Reuqet», «Rquests», «prelimary».
_CHASTYNA_ZAPYT = re.compile(r'^(?:Re?[a-z]{3,8}|Demandes?)\b.{0,12}\b(?:prelim\w*\s+ruling|d[ée]cision\s+pr[ée]judicielle)', re.I)
_TYRE_LANTSIUZHKA = re.compile(r'\s[\u2013\u2014-]\s')


def _nazva(z):
    """Назва CELLAR: «рішення#сторони#[звернення національного суду#]ланцюжок ключових слів#справа» → назва, сторони, ключові
    слова, мова. Звернення («Request for a preliminary ruling from the …») додається до назви, щоб суд лишався в пошуку
    (до 26.12.2026 його помилково брали як ключові слова, а самі слова губилися — ≈9 тис. преюдиційних справ)."""
    t = html.unescape(z['nazva_en'] or z['nazva_fr'] or '')     # «&#xd;» у сторонах містить «#» і ламав поділ
    ch = [' '.join(x.split()) for x in t.split('#')]
    nazva = ch[0]
    storony = ch[1] if len(ch) > 1 and not _CHASTYNA_SPRAVA.match(ch[1]) else ''
    zapyty, slova = [], []
    for x in ch[2:]:
        if not x or _CHASTYNA_SPRAVA.match(x):
            continue
        (zapyty if _CHASTYNA_ZAPYT.match(x) and not _TYRE_LANTSIUZHKA.search(x) else slova).append(x)
    # звернення з тире в назві суду чи держави («…: Finanzgericht Hamburg - Germany.»): за ним — справжній ланцюжок
    if not zapyty and slova and _CHASTYNA_ZAPYT.match(slova[0]) and (len(slova) > 1 or ' ruling from ' in slova[0]):
        zapyty.append(slova.pop(0))
    # англійська назва без ланцюжка («…#Case T-49/23.»), а у французькій він є (27.12.2026: 1 862 рішення, з 2020 р. — 220)
    if not slova and z['nazva_en'] and z['nazva_fr']:
        slova = [x for x in (_nazva({'nazva_en': '', 'nazva_fr': z['nazva_fr']})[2],) if x]
    zapyty = [x for x in zapyty if not x.endswith(' null.')]     # «from null» — у джерелі не зазначено суд
    if zapyty:
        nazva = ' '.join([nazva] + zapyty)
    return nazva, storony, ' \u2013 '.join(slova), 'eng' if z['nazva_en'] else ('fra' if z['nazva_fr'] else '')


def stan_rozboru(r, vyd):
    """Стан розбору нумерації для індексу: документ, опублікований витягом (JUDG_EXTRACT), — витяг (і з пропуском без
    «…», і з номерами підряд); інакше — як у punkty.rozbyty (ok, vytiah, propusk, povtor, nema)."""
    rozbir = r.get('rozbir') or ('nema' if not r.get('punkty') else 'ok')
    if rozbir in ('ok', 'propusk') and 'JUDG_EXTRACT' in (vyd or []):
        return 'vytiah'   # опубліковано витягом за метаданими (9 з 166 таких мають номери підряд — теж витяг)
    return rozbir


def _rozibraty(args):
    c, shliakh = args
    with gzip.open(shliakh, 'rb') as g:
        return c, rozbyty(g.read())


def cmd_indeks(a):
    perelik = chytaty_perelik(a.perelik)
    zh = json.load(open(os.path.join(a.kesh, 'zhurnal.json'), encoding='utf-8'))
    os.makedirs(a.vyhid, exist_ok=True)
    shliakhy = {s: os.path.join(a.vyhid, n) for s, n in
                (('meta', 'cellar-meta.sqlite'), ('C', 'cellar-punkty-C.sqlite'), ('T', 'cellar-punkty-T.sqlite'))}
    for p in shliakhy.values():
        if os.path.exists(p):
            os.remove(p)
    meta = sqlite3.connect(shliakhy['meta'])
    meta.executescript('''
    CREATE TABLE rishennia(celex TEXT PRIMARY KEY, ecli TEXT, sprava TEXT, sud TEXT, data TEXT, sklad TEXT,
      provadzhennia TEXT, dopovidach TEXT, gen_advokat TEXT, derzhava TEXT, mova_provadzhennia TEXT, rubryky TEXT,
      nazva TEXT, storony TEXT, kliuchovi_slova TEXT, nazva_mova TEXT, tekst_mova TEXT, tekst_format TEXT,
      tekst_stan TEXT, vytiah INTEGER, k_punktiv INTEGER, rezoliutyvna TEXT, zmineno TEXT, vyd TEXT, spravy TEXT,
      dovidnyk TEXT, predmet TEXT, haluzi TEXT, znachennia_ua TEXT, rozbir TEXT, propusky TEXT, zbereheno TEXT);
    CREATE TABLE haluzi(kod TEXT PRIMARY KEY, nazva TEXT, znachennia INTEGER, rozdily TEXT, klaster TEXT, prymitka TEXT);
    CREATE TABLE posylannia(z TEXT, na TEXT);
    CREATE VIRTUAL TABLE rishennia_fts USING fts5(celex UNINDEXED, nazva, storony, kliuchovi_slova, rubryky,
      tokenize='unicode61 remove_diacritics 2');
    ''')
    punkty_db = {}
    for s in ('C', 'T'):
        db = sqlite3.connect(shliakhy[s])
        db.executescript('''
        CREATE TABLE punkty(celex TEXT, n INTEGER, rozdil TEXT, tekst TEXT);
        CREATE VIRTUAL TABLE punkty_fts USING fts5(tekst, content='punkty', content_rowid='rowid',
          tokenize='unicode61 remove_diacritics 2');
        ''')
        punkty_db[s] = db
    zavdannia = [(z['celex'], os.path.join(a.kesh, zh[z['celex']]['f'])) for z in perelik
                 if zh.get(z['celex'], {}).get('f') and os.path.exists(os.path.join(a.kesh, zh[z['celex']]['f']))]
    rozbyto = {}
    with multiprocessing.Pool(max(1, os.cpu_count() or 1)) as pool:
        for i, (c, r) in enumerate(pool.imap_unordered(_rozibraty, zavdannia, chunksize=16), 1):
            rozbyto[c] = r
            if i % 2000 == 0:
                print(f'  розбито {i}/{len(zavdannia)}', flush=True)
    stat = {'rishen': 0, 'za_sudom': {}, 'tekst_stan': {}, 'tekst_mova': {}, 'tekst_format': {}, 'punktiv': 0,
            'vytiahiv': 0, 'posylan': 0, 'nema_z_variantom': 0, 'haluzi': {}, 'znachennia_ua': {}, 'bez_haluzi': 0,
            'rozbir': {}, 'zbereheno_z_poperednoho': 0, 'pereneseno': 0, 'bez_nazvy_z_2020': 0}
    haluzi = chytaty_haluzi()
    meta.executemany('INSERT INTO haluzi VALUES (?,?,?,?,?,?)', [(h['kod'], h['nazva'], int(h['znachennia']), h['rozdily'],
                                                                 h['klaster'], h['prymitka']) for h in haluzi])

    def dodaty(d, k):
        d[k] = d.get(k, 0) + 1

    for z in perelik:
        c = z['celex']
        j = zh.get(c, {})
        r = rozbyto.get(c, {'format': '', 'punkty': [], 'rezoliutyvna': '', 'vytiah': False, 'rozbir': 'nema',
                            'propusky': []})
        rozbir = stan_rozboru(r, z.get('vyd') or [])
        nazva, storony, kl, nm = _nazva(z)
        stan = j.get('stan') or ('nema' if not plan(z) else 'ne_zavantazheno')
        if stan == 'ok' and not r['punkty']:
            stan = 'reziume'
        sud = c[5:7]
        hk, zn = haluzi_rishennia(z.get('dovidnyk', []), z.get('predmet', []), ' # '.join((kl, nazva, ' | '.join(z['rubryky']))),
                                  haluzi, haluzi_za_punktamy(r['punkty']))
        for k in hk:
            dodaty(stat['haluzi'], k)
        for x in (zn.strip('|').split('|') if zn else ['—']):
            dodaty(stat['znachennia_ua'], x)
        stat['bez_haluzi'] += not hk
        meta.execute('INSERT INTO rishennia VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
            c, z['ecli'], sprava(c), SUDY.get(sud, sud), z['data'], '|'.join(z['sklad']), '|'.join(z['provadzhennia']),
            '|'.join(z['dopovidach']), '|'.join(z['gen_advokat']), '|'.join(z['derzhava']),
            '|'.join(z['mova_provadzhennia']), '|'.join(z['rubryky']), nazva, storony, kl, nm, j.get('mova', ''),
            r['format'], stan, int(rozbir == 'vytiah'), len(r['punkty']), r['rezoliutyvna'], z['zmineno'],
            '|'.join(z.get('vyd') or ['JUDG']), spravy_z_nazvy(z['nazva_en'] or z['nazva_fr'], c),
            '|'.join(z.get('dovidnyk', [])), '|'.join(z.get('predmet', [])), ('|' + '|'.join(hk) + '|') if hk else '', zn,
            rozbir, ','.join(map(str, r.get('propusky') or [])), z.get('zbereheno', '')))
        dodaty(stat['rozbir'], rozbir)
        stat['zbereheno_z_poperednoho'] += bool(z.get('zbereheno'))
        stat['pereneseno'] += bool(z.get('pereneseno'))
        stat['bez_nazvy_z_2020'] += not nazva and z['data'] >= '2020'
        meta.execute('INSERT INTO rishennia_fts VALUES (?,?,?,?,?)', (c, nazva, storony, kl, ' | '.join(z['rubryky'])))
        for na in z['tsytuie']:
            meta.execute('INSERT INTO posylannia VALUES (?,?)', (c, na))
        stat['posylan'] += len(z['tsytuie'])
        db = punkty_db['C' if sud == 'CJ' else 'T']
        db.executemany('INSERT INTO punkty VALUES (?,?,?,?)', [(c, p['n'], p['rozdil'], p['tekst']) for p in r['punkty']])
        stat['rishen'] += 1
        stat['punktiv'] += len(r['punkty'])
        stat['vytiahiv'] += int(rozbir == 'vytiah')
        dodaty(stat['za_sudom'], SUDY.get(sud, sud))
        dodaty(stat['tekst_stan'], stan)
        if stan == 'nema' and plan(z):
            stat['nema_z_variantom'] += 1  # англійська чи французька версія є в метаданих, а текст не отримано
        if j.get('mova'):
            dodaty(stat['tekst_mova'], j['mova'])
        if r['format']:
            dodaty(stat['tekst_format'], r['format'])
    meta.executescript('CREATE INDEX i_pos_na ON posylannia(na); CREATE INDEX i_pos_z ON posylannia(z);'
                       'CREATE INDEX i_r_data ON rishennia(data); CREATE INDEX i_r_ecli ON rishennia(ecli);'
                       'CREATE INDEX i_r_zn ON rishennia(znachennia_ua);')
    meta.commit()
    meta.execute('VACUUM')
    meta.close()
    for db in punkty_db.values():
        db.execute("INSERT INTO punkty_fts(punkty_fts) VALUES('rebuild')")
        db.execute('CREATE INDEX i_p ON punkty(celex, n)')
        db.commit()
        db.execute('VACUUM')
        db.close()
    fajly = {}
    for p in shliakhy.values():
        gz = p + '.gz'
        with open(p, 'rb') as src, gzip.open(gz, 'wb', compresslevel=6) as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        h = hashlib.sha256(open(gz, 'rb').read()).hexdigest()
        fajly[os.path.basename(gz)] = {'bait': os.path.getsize(gz), 'bait_rozpakovano': os.path.getsize(p), 'sha256': h}
        os.remove(p)
    shutil.copy(a.perelik, os.path.join(a.vyhid, 'perelik.jsonl.gz'))
    zbereheno = stat.pop('zbereheno_z_poperednoho')
    metadani = {k: stat.pop(k) for k in ('pereneseno', 'bez_nazvy_z_2020')}
    m = {'dzherelo': DZHERELO, 'zminy': 'тексти розбито на пункти, пробіли нормалізовано; зміст не змінено',
         'skhema': SKHEMA, 'zibrano': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
         'ostannia_data_rishennia': max((z['data'] for z in perelik), default=''), **stat,
         # повнота переліку: рішення, яких SPARQL цього разу не повернув, збережено з попереднього переліку (№ 29)
         'povnota': {'perelik': {'povne': not zbereheno, 'zbereheno_z_poperednoho': zbereheno},
                     # рішення з полями, перенесеними з попереднього переліку, бо CELLAR віддав їх порожніми, і без назви (27.12.2026)
                     'metadani': metadani},
         # стан звірки з EUR-Lex; крок «Звірка з EUR-Lex» перезаписує його (cellar/eurlex.py zvirka)
         'zvirka_eurlex': {'stan': 'ne_perevireno', 'prychyna': 'звірку не запускали (немає секретів EUR-Lex чи збій кроку)'},
         'fajly': fajly}
    json.dump(m, open(os.path.join(a.vyhid, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in m.items() if k != 'fajly'}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('perelik', help='перелік рішень і метадані')
    p.add_argument('--vyhid', default='robocha/perelik.jsonl.gz')
    p.add_argument('--z-roku', type=int, help='оновити лише роки справ від цього (решта — з попереднього переліку)')
    p = sp.add_parser('teksty', help='тексти рішень у кеш')
    p.add_argument('--perelik', default='robocha/perelik.jsonl.gz')
    p.add_argument('--kesh', default='kesh')
    p.add_argument('--hvylyn', type=float, default=240, help='бюджет часу, хв')
    p.add_argument('--stan', help='куди записати підсумок (JSON)')
    p = sp.add_parser('indeks', help='індекси SQLite і meta.json')
    p.add_argument('--perelik', default='robocha/perelik.jsonl.gz')
    p.add_argument('--kesh', default='kesh')
    p.add_argument('--vyhid', default='vydannia')
    a = ap.parse_args()
    {'perelik': cmd_perelik, 'teksty': cmd_teksty, 'indeks': cmd_indeks}[a.cmd](a)


if __name__ == '__main__':
    main()
