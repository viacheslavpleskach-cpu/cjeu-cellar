#!/usr/bin/env python3
"""Український переклад даних вкладки «Практика Суду ЄС» (Judex): назви справ, ключові слова, резолютивні частини.

Автор: В'ячеслав Плескач

Пам'ять перекладу прив'язано до самого тексту оригіналу, а не до номера рішення: якщо джерело змінить текст (наприклад,
французький на англійський), старий переклад не підставиться, а рішення покажеться мовою оригіналу, доки не з'явиться новий.
  pamiat_perekladu/slovnyk.tsv  — фрагмент ланцюжка ключових слів <TAB> українською;
  pamiat_perekladu/punkty.jsonl — {"o": пункт резолютивної частини, "u": українською};
  pamiat_perekladu/terminy.tsv  — вираз в оригіналі <TAB> небажаний варіант (регулярні вирази) <TAB> потрібний варіант;
  pamiat_perekladu/perevireno.txt — оригінали, переклад яких додано попри зауваження після ручної перевірки (--popry);
  pamiat_perekladu/nazvy.tsv    — сторони <TAB> українською (лише коли правила нижче дають не те).
Типові пункти (відхилення позову чи апеляції, судові витрати, скасування рішень) і назви сторін перекладають правила
цього файла. Правило: якщо бракує хоча б одного фрагмента чи пункту, поле не перекладається зовсім — без суміші мов.

Команди:
  python3 -I cellar/pereklad.py stan   --meta cellar-meta.sqlite [--z 2020]            скільки перекладено, чого бракує
  python3 -I cellar/pereklad.py cherha --meta cellar-meta.sqlite [--z 2020] [--znachennia 1,3] [--skilky 200] --vyhid ch.jsonl
  python3 -I cellar/pereklad.py portsiia --meta cellar-meta.sqlite --znachennia 1,3 --rishen 45 --vyhid p.jsonl > p.txt
        порція за рішеннями, спершу найцитованіші: рядки «N w|…», «N r|…»; довгі назви актів згорнуто в макроси
        (pamiat_perekladu/makrosy.tsv: @Agdpr тощо), «must be interpreted as meaning that» — MBI
  python3 -I cellar/pereklad.py zlyty p.jsonl p_ua.txt [--popry 164]
        p_ua.txt — рядки «N|переклад» з тими самими макросами і СТТ («слід тлумачити так, що»); перевіряє й додає;
        --popry — номери, які додати попри зауваження (після ручної перевірки)
  python3 -I cellar/pereklad.py dodaty ch_ua.jsonl     перевірити переклади ({"o","u","t": "w"|"r"}) і додати в пам'ять
  python3 -I cellar/pereklad.py perevirka [--riznobii]   уся пам'ять: лапки, пробіли, повтори слів, мішані абетки, залишки макросів
        і небажані варіанти термінів (pamiat_perekladu/terminy.tsv); --riznobii — ще й різні переклади оригіналів, що
        відрізняються лише артиклем чи регістром (довідково). Код 1 — є зауваження; ту саму перевірку виконують тести
"""
import argparse
import collections
import json
import os
import re
import sqlite3
import sys

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import cjeu  # noqa: E402

VERSIIA = '1.2.0'
TEKA = os.path.join(KORIN, 'cellar', 'pamiat_perekladu')

# ---------- поділ на одиниці перекладу ----------
_TYRE = re.compile(r'\s[\u2010\u2012\u2013\u2014-]\s')
_VSTUP = re.compile(r'^((?:On those grounds|Par ces motifs),?\.?\s.{0,160}?(?:hereby(?: rules| orders| declares)?(?: that)?|'
                    r'd[ée]clare et arr[êe]te|dit pour droit|d[ée]clare|ordonne|\))\s*:)\s*', re.S | re.I)


def norm(t):
    t = re.sub(r'\s+', ' ', t or '').strip()
    t = re.sub(r'\bM (mes?|lles?)\b', r'M\1', t)
    t = re.sub(r'\b([CTF])\s*[\u2010\u2011\u2012\u2013-]\s*(\d+)\s*/\s*(\d+)', r'\1-\2/\3', t)
    t = re.sub(r'\b(R \d+/\d+)\s*[\u2010\u2011\u2013-]\s*(\d|G\b)', r'\1-\2', t)
    t = re.sub(r'\s+([,;)])', r'\1', t)
    return re.sub(r'\(\s+', '(', t)


_OHOLOSHENO = re.compile(r"(?:\s+[A-Z\u00c0-\u017d][\w'\u2019\u2010\u2011-]+){0,25}\s+(?:Ainsi prononc[ée]|Delivered in (?:open court|public)|Prononc[ée] en audience).*$", re.S)


def bez_oholoshennia(r):
    """Резолютивна частина без прізвищ суддів і рядка «Ainsi prononcé en audience publique…» наприкінці."""
    m = _OHOLOSHENO.search(r or '')
    return r[:m.start()].rstrip() if m and re.search(r'[.;:]$', r[:m.start()].rstrip()) else (r or '')


def frahmenty(w):
    return [x for x in (f.strip() for f in _TYRE.split(norm(w).rstrip('. '))) if x]


def punkty(r):
    """(вступ, [(номер або 0, текст)]) — пункти «1. … 2. …» чи «1) … 2) …» з послідовними номерами."""
    t = norm(r)
    m = _VSTUP.match(t)
    vstup, t = (m.group(1), t[m.end():]) if m else ('', t)
    mezhi, i = [], 0
    while True:
        n = re.compile(r"(?:(?<=^)|(?<=[.;:,\u2019\u201d\u00bb)\]] )|(?<=and )|(?<=et ))%d[.)] ?(?=\S)" % (len(mezhi) + 1)).search(t, i)
        if not n:
            break
        mezhi.append((n.start(), n.end()))
        i = n.end()
    if not mezhi or (len(mezhi) < 2 and mezhi[0][0] > 0):
        return vstup, [(0, t)] if t else []
    if len(mezhi) < 2:
        return vstup, [(1, t[mezhi[0][1]:].strip())]
    out = [(0, t[:mezhi[0][0]].strip())] if mezhi[0][0] > 0 else []
    for j, (_, b) in enumerate(mezhi):
        out.append((j + 1, t[b:mezhi[j + 1][0] if j + 1 < len(mezhi) else len(t)].strip()))
    return vstup, out


# ---------- сторони: називний і родовий відмінки ----------
def _storony():
    d = {}

    def dod(n, r, *klyuchi):
        for k in klyuchi:
            d[k.lower()] = (n, r)
    dod('Європейська Комісія', 'Європейської Комісії', 'European Commission', 'Commission européenne')
    dod('Комісія', 'Комісії', 'Commission', 'Commission of the European Communities')
    dod('Рада Європейського Союзу', 'Ради Європейського Союзу', 'Council of the European Union', "Conseil de l'Union européenne")
    dod('Рада', 'Ради', 'Council', 'Conseil')
    dod('Європейський Парламент', 'Європейського Парламенту', 'European Parliament', 'Parlement européen')
    dod('Парламент', 'Парламенту', 'Parliament', 'Parlement')
    e = 'Відомство Європейського Союзу з інтелектуальної власності (EUIPO)', 'Відомства Європейського Союзу з інтелектуальної власності (EUIPO)'
    dod(*e, 'European Union Intellectual Property Office', 'European Union Intellectual Property Office (EUIPO)', 'EUIPO',
        "Office de l'Union européenne pour la propriété intellectuelle", "Office de l'Union européenne pour la propriété intellectuelle (EUIPO)")
    dod('Єдина рада з урегулювання (SRB)', 'Єдиної ради з урегулювання (SRB)', 'Single Resolution Board', 'Single Resolution Board (SRB)',
        'Conseil de résolution unique', 'Conseil de résolution unique (CRU)', 'SRB', 'CRU')
    dod('Європейський центральний банк', 'Європейського центрального банку', 'European Central Bank', 'European Central Bank (ECB)', 'ECB',
        'Banque centrale européenne', 'Banque centrale européenne (BCE)', 'BCE')
    dod('Європейський інвестиційний банк', 'Європейського інвестиційного банку', 'European Investment Bank', 'European Investment Bank (EIB)',
        "Banque européenne d'investissement", "Banque européenne d'investissement (BEI)", 'EIB', 'BEI')
    dod('Європейська служба зовнішніх справ (EEAS)', 'Європейської служби зовнішніх справ (EEAS)', 'European External Action Service',
        'European External Action Service (EEAS)', 'EEAS', "Service européen pour l'action extérieure", "Service européen pour l'action extérieure (SEAE)", 'SEAE')
    dod('Європейська прокуратура', 'Європейської прокуратури', "European Public Prosecutor's Office", 'Parquet européen')
    dod('Європейська рада', 'Європейської ради', 'European Council', 'Conseil européen')
    dod('Європейський комітет регіонів', 'Європейського комітету регіонів', 'European Committee of the Regions', 'Comité européen des régions')
    dod('Європейський економічний і соціальний комітет', 'Європейського економічного і соціального комітету', 'European Economic and Social Committee',
        'Comité économique et social européen')
    dod('Європейська рахункова палата', 'Європейської рахункової палати', 'European Court of Auditors', 'Cour des comptes européenne')
    dod('Європейський інспектор із захисту даних', 'Європейського інспектора із захисту даних', 'European Data Protection Supervisor',
        'European Data Protection Supervisor (EDPS)', 'Contrôleur européen de la protection des données')
    dod('Європейський омбудсман', 'Європейського омбудсмана', 'European Ombudsman', 'Médiateur européen')
    dod('Суд Європейського Союзу', 'Суду Європейського Союзу', 'Court of Justice of the European Union', "Cour de justice de l'Union européenne")
    dod('Високий представник Союзу із закордонних справ і політики безпеки', 'Високого представника Союзу із закордонних справ і політики безпеки',
        'High Representative of the Union for Foreign Affairs and Security Policy',
        "haut représentant de l'Union pour les affaires étrangères et la politique de sécurité")
    for ua1, ua2, kl in (
            ('Європейське агентство з прикордонної та берегової охорони (Frontex)', 'Європейського агентства з прикордонної та берегової охорони (Frontex)',
             ('European Border and Coast Guard Agency', 'European Border and Coast Guard Agency (Frontex)', 'Frontex',
              'Agence européenne de garde-frontières et de garde-côtes', 'Agence européenne de garde-frontières et de garde-côtes (Frontex)')),
            ('Європейське агентство з хімічних речовин (ECHA)', 'Європейського агентства з хімічних речовин (ECHA)',
             ('European Chemicals Agency', 'European Chemicals Agency (ECHA)', 'ECHA', 'Agence européenne des produits chimiques', 'Agence européenne des produits chimiques (ECHA)')),
            ('Європейське агентство з лікарських засобів (EMA)', 'Європейського агентства з лікарських засобів (EMA)',
             ('European Medicines Agency', 'European Medicines Agency (EMA)', 'EMA', 'Agence européenne des médicaments', 'Agence européenne des médicaments (EMA)')),
            ('Агентство Європейського Союзу зі співпраці регуляторів енергетики (ACER)', 'Агентства Європейського Союзу зі співпраці регуляторів енергетики (ACER)',
             ('European Union Agency for the Cooperation of Energy Regulators', 'European Union Agency for the Cooperation of Energy Regulators (ACER)', 'ACER',
              "Agence de l'Union européenne pour la coopération des régulateurs de l'énergie", "Agence de l'Union européenne pour la coopération des régulateurs de l'énergie (ACER)")),
            ('Агентство Європейського Союзу з основних прав (FRA)', 'Агентства Європейського Союзу з основних прав (FRA)',
             ('European Union Agency for Fundamental Rights', 'European Union Agency for Fundamental Rights (FRA)', 'FRA',
              "Agence des droits fondamentaux de l'Union européenne", "Agence des droits fondamentaux de l'Union européenne (FRA)")),
            ('Агентство Європейського Союзу з авіаційної безпеки (EASA)', 'Агентства Європейського Союзу з авіаційної безпеки (EASA)',
             ('European Union Aviation Safety Agency', 'European Union Aviation Safety Agency (EASA)', 'EASA',
              "Agence de l'Union européenne pour la sécurité aérienne", "Agence de l'Union européenne pour la sécurité aérienne (AESA)")),
            ('Агентство Європейського Союзу зі співпраці правоохоронних органів (Європол)', 'Агентства Європейського Союзу зі співпраці правоохоронних органів (Європолу)',
             ('European Union Agency for Law Enforcement Cooperation', 'European Union Agency for Law Enforcement Cooperation (Europol)', 'Europol')),
            ('Європейський орган з безпечності харчових продуктів (EFSA)', 'Європейського органу з безпечності харчових продуктів (EFSA)',
             ('European Food Safety Authority', 'European Food Safety Authority (EFSA)', 'EFSA', 'Autorité européenne de sécurité des aliments', 'Autorité européenne de sécurité des aliments (EFSA)')),
            ('Європейський банківський орган (EBA)', 'Європейського банківського органу (EBA)',
             ('European Banking Authority', 'European Banking Authority (EBA)', 'EBA', 'Autorité bancaire européenne', 'Autorité bancaire européenne (ABE)')),
            ('Управління сортів рослин Співтовариства (CPVO)', 'Управління сортів рослин Співтовариства (CPVO)',
             ('Community Plant Variety Office', 'Community Plant Variety Office (CPVO)', 'CPVO', 'Office communautaire des variétés végétales', 'Office communautaire des variétés végétales (OCVV)'))):
        dod(ua1, ua2, *kl)
    kr = (('Belgium', 'de Belgique', 'Belgian', 'Королівств', 'Бельгія'), ('Denmark', 'de Danemark', 'Danish', 'Королівств', 'Данія'),
          ('Spain', "d'Espagne", 'Spanish', 'Королівств', 'Іспанія'), ('Sweden', 'de Suède', 'Swedish', 'Королівств', 'Швеція'),
          ('Norway', 'de Norvège', 'Norwegian', 'Королівств', 'Норвегія'), ('the Netherlands', 'des Pays-Bas', 'Netherlands', 'Королівств', 'Нідерланди'))
    for en, fr, _, _, ua in kr:
        dod('Королівство ' + ua, 'Королівства ' + ua, 'Kingdom of ' + en, 'Royaume ' + fr)
    for en, fr, ua in (('Bulgaria', 'de Bulgarie', 'Болгарія'), ('Estonia', "d'Estonie", 'Естонія'), ('Malta', 'de Malte', 'Мальта'), ('Austria', "d'Autriche", 'Австрія'),
                       ('Slovenia', 'de Slovénie', 'Словенія'), ('Finland', 'de Finlande', 'Фінляндія'), ('Poland', 'de Pologne', 'Польща'), ('Cyprus', 'de Chypre', 'Кіпр'),
                       ('Croatia', 'de Croatie', 'Хорватія'), ('Iceland', "d'Islande", 'Ісландія'), ('Moldova', 'de Moldavie', 'Молдова')):
        dod('Республіка ' + ua, 'Республіки ' + ua, 'Republic of ' + en, 'République ' + fr)
    for ua1, kl in (('Латвійськ', ('Republic of Latvia', 'République de Lettonie')), ('Литовськ', ('Republic of Lithuania', 'République de Lituanie')),
                    ('Грецьк', ('Hellenic Republic', 'République hellénique')), ('Французьк', ('French Republic', 'République française')),
                    ('Італійськ', ('Italian Republic', 'République italienne')), ('Португальськ', ('Portuguese Republic', 'République portugaise')),
                    ('Чеськ', ('Czech Republic', 'République tchèque')), ('Словацьк', ('Slovak Republic', 'République slovaque'))):
        dod(ua1 + 'а Республіка', ua1 + 'ої Республіки', *kl)
    dod('Федеративна Республіка Німеччина', 'Федеративної Республіки Німеччина', 'Federal Republic of Germany', "République fédérale d'Allemagne")
    dod('Велике Герцогство Люксембург', 'Великого Герцогства Люксембург', 'Grand Duchy of Luxembourg', 'Grand-Duché de Luxembourg')
    dod('Сполучене Королівство Великої Британії та Північної Ірландії', 'Сполученого Королівства Великої Британії та Північної Ірландії',
        'United Kingdom of Great Britain and Northern Ireland', "Royaume-Uni de Grande-Bretagne et d'Irlande du Nord")
    dod('Сполучене Королівство', 'Сполученого Королівства', 'United Kingdom', 'Royaume-Uni')
    dod('Сполучені Штати Америки', 'Сполучених Штатів Америки', 'United States of America', "États-Unis d'Amérique")
    dod('Швейцарська Конфедерація', 'Швейцарської Конфедерації', 'Swiss Confederation', 'Confédération suisse')
    for en, fr, a, b in (('Ireland', 'Irlande', 'Ірландія', 'Ірландії'), ('Hungary', 'Hongrie', 'Угорщина', 'Угорщини'), ('Romania', 'Roumanie', 'Румунія', 'Румунії'),
                         ('Poland', 'Pologne', 'Польща', 'Польщі'), ('Germany', 'Allemagne', 'Німеччина', 'Німеччини'), ('Lithuania', 'Lituanie', 'Литва', 'Литви'),
                         ('Bulgaria', 'Bulgarie', 'Болгарія', 'Болгарії'), ('Cyprus', 'Chypre', 'Кіпр', 'Кіпру'), ('Malta', 'Malte', 'Мальта', 'Мальти'), ('France', 'France', 'Франція', 'Франції'),
                         ('Italy', 'Italie', 'Італія', 'Італії'), ('Spain', 'Espagne', 'Іспанія', 'Іспанії'), ('Greece', 'Grèce', 'Греція', 'Греції'), ('Austria', 'Autriche', 'Австрія', 'Австрії'),
                         ('Slovakia', 'Slovaquie', 'Словаччина', 'Словаччини'), ('Latvia', 'Lettonie', 'Латвія', 'Латвії'), ('Estonia', 'Estonie', 'Естонія', 'Естонії'),
                         ('Netherlands', 'Pays-Bas', 'Нідерланди', 'Нідерландів'), ('Belgium', 'Belgique', 'Бельгія', 'Бельгії'), ('Portugal', 'Portugal', 'Португалія', 'Португалії'),
                         ('Sweden', 'Suède', 'Швеція', 'Швеції'), ('Denmark', 'Danemark', 'Данія', 'Данії'), ('Finland', 'Finlande', 'Фінляндія', 'Фінляндії')):
        dod(a, b, en, fr)
    dod('Боліваріанська Республіка Венесуела', 'Боліваріанської Республіки Венесуела', 'Bolivarian Republic of Venezuela', 'République bolivarienne du Venezuela')
    dod('Уряд Литовської Республіки', 'Уряду Литовської Республіки', 'Lietuvos Respublikos Vyriausybė')
    dod('Уряд Італійської Республіки (Governo della Repubblica italiana)', 'Уряду Італійської Республіки (Governo della Repubblica italiana)', 'Governo della Repubblica italiana')
    dod('Національна рада судівництва Польщі (Krajowa Rada Sądownictwa)', 'Національної ради судівництва Польщі (Krajowa Rada Sądownictwa)', 'Krajowa Rada Sądownictwa')
    dod('Орган ЄАВТ з нагляду', 'Органу ЄАВТ з нагляду', 'EFTA Surveillance Authority', 'Autorité de surveillance AELE')
    return d


STORONY = _storony()
MNOZHYNA = {'сполучені штати америки'}
_ZAHALNI = re.compile(r"\b(?:of|the|for|by|in|government|agency|association|union|other|others|applicants?|parties|party|intervener|le|la|les|des|du|autres|gouvernement|"
                      r"agence|annex|annexe|costs|d[ée]pens|who|whose|which|dont|qui|respectively|half|third|quarter|tiers|moiti[ée])\b")
_FORMA = r"(?:SA|S\.A\.|SpA|S\.p\.A\.|GmbH|AG|KG|NV|BV|B\.V\.|N\.V\.|Ltd|Limited|Inc\.?|LLC|Corp\.?|Co\.?|KGaA|SE|SAS|SL|S\.L\.|Srl|S\.r\.l\.|AB|A/S|ApS|Oy|Oyj|sp\. z o\.o\.|plc|UAB|EOOD|OOD|Kft\.|DAC|LP|SARL|Sàrl|d\.o\.o\.|a\.s\.|s\.r\.o\.)"


def _bez_artyklia(x):
    x = x.replace('\u2019', "'").strip()
    return re.sub(r"^(?:(?:the|The|la|La|le|Le|les|Les)\s+|[lL]')(?=\S)", '', x)


def imia(x, v=0, suvoro=True):
    """Сторона в називному (0) чи родовому (1) відмінку; компанії й особи — латиницею; None — невідома загальна назва."""
    y = _bez_artyklia(x)
    z = STORONY.get(y.lower())
    if z:
        return z[v]
    m = re.match(r'(Mr|Ms|Mrs|M\.|Mme|Mlle)\s+(.+)$', x.strip())
    if m and not _ZAHALNI.search(m.group(2)):
        return (('Пан ', 'пана ') if m.group(1) in ('Mr', 'M.') else ('Пані ', 'пані '))[v] + m.group(2)
    if y == '\x03X':
        return y
    if re.match(r'(Mr|Ms|M|MM|Mmes)\b(?!\.?[A-Z]\.|/)', x.strip()):
        return None
    if suvoro and (_ZAHALNI.search(re.sub(r'\([^)]*\)', '', y)) or not re.match(r'[\w\u00ab"\']', y) or (y[:1].islower() and not re.match(r'[a-z]+[A-Z]', y)) or len(y) > 120):
        return None
    return y


def perelik(t):
    """Поділ переліку сторін. Непевне «and» усередині назви компанії — без поділу (повертає None, коли не ясно)."""
    t = t.strip().rstrip(',')
    zakhyst = {}
    for k in sorted((k for k in STORONY if ' and ' in k or ' et ' in k), key=len, reverse=True):
        for m in list(re.finditer(re.escape(k), t.replace('\u2019', "'"), re.I))[::-1]:
            kl = f'\x01{len(zakhyst)}\x02'
            zakhyst[kl] = t[m.start():m.end()]
            t = t[:m.start()] + kl + t[m.end():]
    ch = [x for x in re.split(r',? as well as |,? ainsi que |, and |, et |, (?!(?:' + _FORMA + r'|S\.|SLU|SRL|SAU|Lda|Unipessoal|Aktien|Kommandit|National Association|Magyarország|L\.P|e\.\s?V|a\. ?s|spol|akc|kom)(?=$|[\s,.;)]))| and (?=the |Mr |Ms |Mrs |\x01)| et (?=la |le |les |l[\'\u2019]|M\. |Mme |\x01)', t) if x and x.strip()]
    out = []
    for x in ch:
        if re.search(r' (?:and|et) ', x):
            a = re.split(r' (?:and|et) ', x)
            z = lambda p: _bez_artyklia(p).lower() in STORONY or re.fullmatch(r'[A-Z]{1,3}(?:\.[A-Z]\.)*', p.strip()) or re.search(_FORMA + r'$', p.strip()) or p.strip()[:1] == '\x01' or re.match(r'(?:Mr|Ms|Mrs|M\.|Mme) ', p)
            if not all(z(p) for p in a):
                return None
            out += a
        else:
            out.append(x)
    return [re.sub('\x01\\d+\x02', lambda m: zakhyst[m.group(0)], x).strip() for x in out]


def imena(t, v=0):
    """(рядок українською, кількість) або None."""
    ch = perelik(t)
    if not ch:
        return None
    u = [imia(x, v) for x in ch]
    if None in u:
        return None
    n = 2 if len(u) > 1 or u[0].lower() in MNOZHYNA else 1
    if v == 0:
        u = u[:1] + [x[:1].lower() + x[1:] if x.startswith(('Пан ', 'Пані ')) else x for x in u[1:]]
    return (u[0] if len(u) == 1 else ', '.join(u[:-1]) + ' і ' + u[-1]), n


# ---------- дати й типові пункти ----------
_MIS = 'січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня'.split()
_EN = 'January February March April May June July August September October November December'.split()
_FR = 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre'.split()
DATA = r'(\d{1,2}|1er) (' + '|'.join(_EN + _FR) + r') (\d{4})'


def data_ua(d, m, r):
    return f"{d.replace('1er', '1')} {_MIS[(_EN if m in _EN else _FR).index(m)]} {r} року"


_PORIADK = {k: i for i, k in enumerate('First Second Third Fourth Fifth Sixth Seventh Eighth Ninth Tenth'.split())}
_PORIADK.update({k: i for i, k in enumerate('première deuxième troisième quatrième cinquième sixième septième huitième neuvième dixième'.split())})
_PORIADK['Grand'] = _PORIADK['grande'] = 10
_PALATA_N = "перша друга третя четверта п'ята шоста сьома восьма дев'ята десята Велика".split()
_PALATA_R = "Першої Другої Третьої Четвертої П'ятої Шостої Сьомої Восьмої Дев'ятої Десятої Великої".split()


def vstup_ua(a):
    if not a:
        return ''
    s = 'Загальний суд' if re.search(r'GENERAL COURT|TRIBUNAL|General Court', a) else 'Суд справедливості'
    m = re.search(r'\(([^)]*)\)', a)
    x = ''
    if m:
        p = m.group(1)
        if re.search('Full Court|assemblée plénière', p):
            x = 'повний склад'
        elif re.search('Intermediate|intermédiaire', p):
            x = 'проміжна палата'
        elif re.search('giving preliminary rulings|statuant à titre préjudiciel', p):
            x = 'палата з преюдиційних справ'
        elif re.search('Single Judge|juge unique', p):
            x = 'суддя одноособово'
        else:
            k = next((i for w, i in _PORIADK.items() if re.search(r'\b' + w + r'\b', p)), None)
            if k is None:
                return None
            x = _PALATA_N[k] + ' палата' + (' у розширеному складі' if re.search('Extended|élargie', p) else '')
    return f"На цих підставах {s}{f' ({x})' if x else ''} вирішив:"


_DOD = ((r',? (?:both )?(?:incurred )?(?:in the proceedings )?at first instance and (?:on|in the) appeal(?: proceedings)?', ', пов\'язані з провадженням у першій інстанції та апеляційним провадженням'),
        (r',? tant en première instance que dans le cadre du pourvoi', ', пов\'язані з провадженням у першій інстанції та апеляційним провадженням'),
        (r',? (?:incurred )?(?:in the proceedings )?at first instance', ', пов\'язані з провадженням у першій інстанції'),
        (r' (?:incurred )?on appeal', ', пов\'язані з апеляційним провадженням'),
        (r' (?:incurred )?in the present appeal proceedings', ' у цьому апеляційному провадженні'),
        (r' in the context of the present (?:action|proceedings)', ' у цьому провадженні'), (r' relating to the main appeal', ', пов\'язані з основною апеляцією'),
        (r',? including (?:those|the costs) relating to the (?:proceedings for interim (?:measures|relief)|interim proceedings|interlocutory proceedings)', ", зокрема пов'язані з провадженням щодо тимчасових заходів"),
        (r',? y compris (?:ceux|les dépens) (?:afférents|relatifs|exposés dans le cadre|liés) (?:à la|de la) procédure (?:de|en) référé', ", зокрема пов'язані з провадженням щодо тимчасових заходів"),
        (r' in the present proceedings', ' у цьому провадженні'), (r' dans le cadre de la présente procédure', ' у цьому провадженні'),
        (r' in the appeal proceedings', ' в апеляційному провадженні'), (r' relating to the appeal(?: proceedings)?', ', пов\'язані з апеляційним провадженням'),
        (r' relating to the present appeal(?: proceedings)?', ', пов\'язані з цим апеляційним провадженням'), (r' afférents au(?: présent)? pourvoi', ', пов\'язані з апеляційним провадженням'),
        (r' in the proceedings before the Board of Appeal of (?:EUIPO|the European Union Intellectual Property Office(?: \(EUIPO\))?)', ' у провадженні в апеляційній раді EUIPO'))


def _dodatky(t):
    d = ''
    for rx, ua in _DOD:
        m = re.search(rx + '$', t)
        if m:
            t, d = t[:m.start()], ua + d
    return t, d


def _vytraty(kho, chyi, dod, n=None):
    a = imena(kho)
    if not a:
        return None
    b = imena(chyi, 1) if chyi else None
    if chyi and not b:
        return None
    dies = 'несуть' if (n or a[1]) > 1 or a[1] > 1 else 'несе'
    return f"{a[0]} {dies} власні судові витрати" + (f" та судові витрати {b[0]}" if b else '') + dod


def _skasuvaty_radu(rada, d, sprava, kin=''):
    k = _PORIADK.get(rada)
    if k is None:
        return None
    return f"Скасувати рішення {_PALATA_R[k]} апеляційної ради Відомства Європейського Союзу з інтелектуальної власності (EUIPO) від {d} (справа {sprava})"


def shablon(p):
    """Типовий пункт резолютивної частини українською або None. Кілька речень чи підпунктів «–» — кожен окремо."""
    t = norm(p)
    u = _odyn(t)
    if u:
        return u
    m = re.match(r"(?:In|Dans) (?:Cases?|the case|(?:l['\u2019]affaire|les affaires)) ((?:[CT]-\d+/\d+(?: [A-Z]+)?(?:, | and | et |, and )?)+)(?:, (.+? (?:v|contre) .+?))? ?[:,] ?(?:[\u2013-] )?(.+)$", t)
    if m:
        reshta = [shablon(x) for x in re.split(r'(?<=[;.]) [\u2013-] ', m.group(3))]
        if None not in reshta:
            nm = re.sub(r',? (?:and|et) ', ' і ', m.group(1).strip(', '))
            bahato = len(re.findall(r'[CT]-\d', nm)) > 1
            return f"У справ{'ах' if bahato else 'і'} {nm}{', ' + nazva_ua(m.group(2)) if m.group(2) else ''}: " + ('\u2013 ' if len(reshta) > 1 else '') + ' \u2013 '.join(reshta)
    for rx in (r'(?<=[a-zé)]\.) (?=(?:The|Orders|Dismisses|Declares|Le|La|Les|L[\'\u2019]|M\.|Mme|Each|Chaque)\b)', r'(?<=;) (?:and )?(?=[A-Z])'):
        ch = re.split(rx, t)
        if len(ch) > 1:
            u = [_odyn(x) for x in ch]
            if None not in u:
                return ' '.join(u)
    return None


def _odyn(t):
    k = t[-1] if t[-1:] in '.;' else ''
    u = _shablon(t.rstrip('.; ') + ('.' if re.search(r'(?:' + _FORMA + r')\.?$', t) and re.search(r'\.[;.]?$', t) and re.search(r' [A-Za-z.]*\.[A-Za-z]\.?[;.]?$', t) else ''))
    return u.rstrip('.') + k if u and k == '.' else u + k if u else None


_PROSTI = {
    'Dismisses the action': 'Позов відхилити', 'Dismisses the actions': 'Позови відхилити', 'Dismisses the appeal': 'Апеляцію відхилити',
    'Dismisses the appeals': 'Апеляції відхилити', 'Dismisses the main appeal': 'Основну апеляцію відхилити', 'Dismisses the cross-appeal': 'Зустрічну апеляцію відхилити',
    'Dismisses the cross-appeals': 'Зустрічні апеляції відхилити', 'Dismisses the appeal and the cross-appeal': 'Апеляцію і зустрічну апеляцію відхилити',
    'Dismisses the main appeal and the cross-appeal': 'Основну і зустрічну апеляції відхилити',
    'Dismisses the action as to the remainder': 'У решті позов відхилити', 'Dismisses the remainder of the action': 'У решті позов відхилити',
    'Dismisses the actions as to the remainder': 'У решті позови відхилити', 'Dismisses the appeal as to the remainder': 'У решті апеляцію відхилити',
    'Dismisses the remainder of the appeal': 'У решті апеляцію відхилити', 'Dismisses the appeals as to the remainder': 'У решті апеляції відхилити',
    'Dismisses the action as inadmissible': 'Позов відхилити як неприйнятний', 'Dismisses the action as being inadmissible': 'Позов відхилити як неприйнятний',
    'Dismisses the action as unfounded': 'Позов відхилити як необґрунтований', 'Dismisses the application': 'Заяву відхилити',
    'Reserves the costs': 'Питання про судові витрати вирішити згодом', 'Les dépens sont réservés': 'Питання про судові витрати вирішити згодом',
    'Orders each party to bear its own costs': 'Кожна сторона несе власні судові витрати', 'Orders the parties to bear their own costs': 'Сторони несуть власні судові витрати',
    'Orders the parties to bear their own respective costs': 'Сторони несуть власні судові витрати',
    'Orders each of the parties to bear its own costs': 'Кожна сторона несе власні судові витрати', 'Orders each party to bear their own costs': 'Кожна сторона несе власні судові витрати',
    'Each party is to bear its own costs': 'Кожна сторона несе власні судові витрати', 'Chaque partie supportera ses propres dépens': 'Кожна сторона несе власні судові витрати',
    'Chaque partie supporte ses propres dépens': 'Кожна сторона несе власні судові витрати', 'Les parties supporteront leurs propres dépens': 'Сторони несуть власні судові витрати',
    'Le recours est rejeté': 'Позов відхилити', 'Les recours sont rejetés': 'Позови відхилити', 'Le pourvoi est rejeté': 'Апеляцію відхилити', 'Les pourvois sont rejetés': 'Апеляції відхилити',
    'Le recours est rejeté pour le surplus': 'У решті позов відхилити', 'Les recours sont rejetés pour le surplus': 'У решті позови відхилити',
    'Le pourvoi est rejeté pour le surplus': 'У решті апеляцію відхилити', 'Le recours est rejeté comme irrecevable': 'Позов відхилити як неприйнятний',
    'Le recours est rejeté comme étant irrecevable': 'Позов відхилити як неприйнятний', 'Le recours est rejeté comme non fondé': 'Позов відхилити як необґрунтований',
    'Refers the case back to the General Court of the European Union': 'Повернути справу до Загального суду Європейського Союзу',
    'Refers the case back to the General Court': 'Повернути справу до Загального суду',
    "L'affaire est renvoyée devant le Tribunal de l'Union européenne": 'Повернути справу до Загального суду Європейського Союзу',
}
_ANNEX_EN = r' and the other (?:applicants|appellants) whose names (?:appear|are listed|are set out) in the annex(?: to (?:this|the present) judgment)?'
_OST = {'applicant': 'позивач', 'appellant': 'апелянт'}


_DODATOK = re.compile(r",? (?:and|et) (?:the )?(?:les )?(?:other|autres?) (?:applicants?|appellants?|parties requérantes|requérants?|interveners?)(?: (?:whose names?|dont les noms?))?"
                      r" (?:(?:are |is )?(?:appear|appears|listed|set out|figurent|figure))(?: as applicants)? (?:in the [Aa]nnex|en annexe|in annex)(?: (?:hereto|to (?:this|the present|the) judgment|du présent arrêt|au présent arrêt))?")


def _shablon(t):
    s = t.replace('\u2019', "'")
    d = _DODATOK.search(s)
    if d:                      # «A and the other applicants whose names are listed in the annex»
        u = _shablon(s[:d.start()] + ' and \x03X' + s[d.end():])
        return u.replace(' і \x03X', ' та інші позивачі, зазначені в додатку,') if u and ' і \x03X' in u else None
    s = re.sub(r',? and by (?=the |[A-Z])', ' and ', re.sub(r', by (?=the |[A-Z])', ', ', s))
    if s in _PROSTI:
        return _PROSTI[s]
    s, dod = _dodatky(s)
    if dod and s in _PROSTI:
        return _PROSTI[s] + dod
    # судові витрати — англійською
    m = re.match(r'(?:Orders|Declares that) (.+?),? (?:to|is to|are to) (?:pay|bear) the costs(?: of the proceedings)?$', s)
    if m:
        a = imena(m.group(1))
        return a and f"{a[0]} {'несуть' if a[1] > 1 else 'несе'} судові витрати{dod}"
    m = re.match(r'(?:Orders|Declares that) (.+?),?(?: each)? (?:to|is to|are to|shall) (?:each )?bears? (?:its|his|her|their)(?: own)?(?: respective)? (?:own )?costs(?:,? and,?(?: to)? pay (?:those|the costs)(?: (?:incurred )?(?:by|of) (.+))?)?$', s)
    if m and not (s.endswith('pay the costs') or s.endswith('pay those')):
        return _vytraty(m.group(1), m.group(2), dod)
    m = re.match(r'Orders (.+?),?(?: to (?:bear|pay),?)? in addition to (?:bearing )?(?:its|his|her|their) own costs,? (?:to pay )?(?:those|the costs)(?: incurred)? (?:by|of) (.+)$', s)
    if m:
        return _vytraty(m.group(1), m.group(2), dod)
    m = re.match(r'Orders (.+?) to pay the costs incurred by (.+)$', s)
    if m:
        a, b = imena(m.group(1)), imena(m.group(2), 1)
        return a and b and f"{a[0]} {'відшкодовують' if a[1] > 1 else 'відшкодовує'} судові витрати {b[0]}{dod}"
    m = re.match(r"Orders (.+?) to pay (?:to )?the European Commission a lump sum in the amount of (?:EUR|\u20ac) ?([\d ]+)$", s) or \
        re.match(r"(.+?) est condamnée? à payer à la Commission européenne une somme forfaitaire d'un montant de ([\d ]+) euros$", s)
    if m:
        a = imena(m.group(1))
        return a and f"{a[0]} сплачує Європейській Комісії паушальну суму {int(m.group(2).replace(' ', '')):,} євро".replace(',', ' ')
    # судові витрати — французькою
    m = re.match(r"(.+?) (?:est condamnée?|sont condamnée?s)(?: solidairement)? (?:aux|a) dépens$|^(.+?) (?:supportera|supporteront) les dépens$", s)
    if m and 'solidairement' not in s:
        a = imena(m.group(1) or m.group(2))
        return a and f"{a[0]} {'несуть' if a[1] > 1 else 'несе'} судові витрати{dod}"
    m = re.match(r"(.+?) (?:est condamnée? à supporter|sont condamnée?s à supporter|supportera|supporteront|supporte|supportent)(?: chacune?)?,? "
                 r"(?:outre (?:ses|leurs) propres dépens,? (?:ceux|les dépens) (?:exposés par|de) (.+)|(?:ses|leurs) propres dépens(?: (?:ainsi que|et) ceux (?:exposés par |encourus par |de(?= la| l')|d(?=u |es ))(.+))?)$", s)
    if m:
        b = m.group(2) or m.group(3)
        return _vytraty(m.group(1), re.sub(r'^(?:u |es )', '', re.sub(r', par (?:la |le |les |l\')?| et par (?=la |le |l\'|[A-Z])', lambda q: ', ' if q.group(0)[0] == ',' else ' et ', b)) if b else None, dod)
    # об'єднання справ
    m = re.match(r"(?:Joins|Orders that) (?:Cases|cases) ((?:[CT]-\d+/\d+(?: P)?(?:, | and |, and )?)+) (?:be joined )?for the purposes of the (?:present )?judgment$", s) or \
        re.match(r"Les affaires ((?:[CT]-\d+/\d+(?: P)?(?:, | et )?)+) sont jointes aux fins (?:de l'arrêt|du présent arrêt)$", s)
    if m:
        return f"Об'єднати справи {re.sub(r',? (?:and|et) ', ' і ', m.group(1)).strip()} для ухвалення рішення"
    # скасування
    m = re.match(r'(?:Annuls|Annules) the [Dd]ecision of the (\w+) Board of Appeal of (?:the European Union Intellectual Property Office(?: \(EUIPO\))?|EUIPO) of ' + DATA + r' \([Cc]ases? (R \d+/\d+[-\u2011\u2010]\w+)\)$', s)
    if m:
        return _skasuvaty_radu(m.group(1), data_ua(*m.group(2, 3, 4)), m.group(5))
    m = re.match(r"La décision de la (\w+) chambre de recours de l'(?:Office de l'Union européenne pour la propriété intellectuelle \(EUIPO\)|EUIPO),? du " + DATA + r" \(affaire (R \d+/\d+[-\u2011\u2010]\w+)\),? est annulée$", s)
    if m:
        return _skasuvaty_radu(m.group(1), data_ua(*m.group(2, 3, 4)), m.group(5))
    m = re.match(r'Sets aside the (judgment|order) of the General Court of the European Union of ' + DATA + r',? (.+?) (?:v|and Others v) (.+?) \((T-\d+/\d+(?: \w+)?),( not published,)? (EU:T:\d+:\d+)\)$', s)
    if m and s.count('EU:T:') == 1:
        a = nazva_ua(s[s.index(m.group(4)) + 4:s.index(' (' + m.group(7))].lstrip(', '))
        return f"Скасувати {'рішення' if m.group(1) == 'judgment' else 'ухвалу'} Загального суду Європейського Союзу від {data_ua(*m.group(2, 3, 4))} у справі {a} ({m.group(7)},{' не опубліковано,' if m.group(8) else ''} {m.group(9)})"
    m = re.match(r"(?:Dismisses|Rejects) the (action|appeal|request|application) (?:as to|for) the remainder$", s)
    if m:
        return 'У решті ' + {'action': 'позов', 'appeal': 'апеляцію', 'request': 'вимогу', 'application': 'заяву'}[m.group(1)] + ' відхилити'
    m = re.match(r'(?:The|Declares that the) requests? for a preliminary ruling (?:from|made by|submitted by) (?:the )?(.+?),? (?:made )?by (?:decision|order) of ' + DATA + r',? is inadmissible$', s)
    if m and ' and ' not in m.group(1) and not re.search(r'\([^)]*\([^)]*$', m.group(1)):
        q = re.match(r'(.+?) \(([^()]+), ([^(),]+)\)$', m.group(1))
        if not q:
            return f"Преюдиційне звернення {m.group(1)}, подане рішенням від {data_ua(*m.group(2, 3, 4))}, є неприйнятним"
    return None


# ---------- посилання на акти й статті у ключових словах ----------
_AKT = re.compile(r"(?:(?P<org>Council|Commission) )?(?P<vyd>(?:Implementing |Delegated |Framework )?(?:Regulation|Directive|Decision|Recommendation))s? "
                  r"(?:\((?P<sp>EU|EC|EEC|EU, Euratom|EC, Euratom|EEC, Euratom|ECSC|CFSP|Euratom)\) )?(?P<no>No )?(?P<n>\d+/\d+)(?:/(?P<kin>EC|EU|EEC|CFSP|JHA|Euratom|ECSC))?$")
_VYDY = {'Regulation': ('Регламент', 'Регламенту'), 'Directive': ('Директива', 'Директиви'), 'Decision': ('Рішення', 'Рішення'), 'Recommendation': ('Рекомендація', 'Рекомендації'),
         'Implementing Regulation': ('Імплементаційний регламент', 'Імплементаційного регламенту'), 'Delegated Regulation': ('Делегований регламент', 'Делегованого регламенту'),
         'Implementing Decision': ('Імплементаційне рішення', 'Імплементаційного рішення'), 'Framework Decision': ('Рамкове рішення', 'Рамкового рішення'),
         'Delegated Decision': ('Делеговане рішення', 'Делегованого рішення'), 'Delegated Directive': ('Делегована директива', 'Делегованої директиви'),
         'Implementing Directive': ('Імплементаційна директива', 'Імплементаційної директиви')}
_SPIL = {'EU': 'ЄС', 'EC': 'ЄС', 'EEC': 'ЄЕС', 'EU, Euratom': 'ЄС, Євратом', 'EC, Euratom': 'ЄС, Євратом', 'EEC, Euratom': 'ЄЕС, Євратом', 'CFSP': 'СЗБП', 'JHA': 'ЮВС', 'Euratom': 'Євратом', 'ECSC': 'ЄСВС'}
_INSHI_AKTY = {'TEU': ('ДЄС', 'ДЄС'), 'TFEU': ('ДФЄС', 'ДФЄС'), 'EC': ('Договору про ЄС', 'Договору про ЄС'),
               'the Charter of Fundamental Rights': ('', 'Хартії основних прав'), 'the Charter': ('', 'Хартії'),
               'the Charter of Fundamental Rights of the European Union': ('', 'Хартії основних прав Європейського Союзу'),
               'the Staff Regulations': ('', 'Статуту службовців'), 'the Staff Regulations of Officials of the European Union': ('', 'Статуту службовців Європейського Союзу'),
               'the EEA Agreement': ('', 'Угоди про ЄЕП'), 'the Conditions of Employment of Other Servants': ('', 'Умов зайнятості інших службовців'),
               'the Rules of Procedure': ('', 'Регламенту суду')}


def akt_ua(t, v=0):
    m = _AKT.match(t.strip())
    if not m or m.group('vyd') not in _VYDY:
        return None
    u = _VYDY[m.group('vyd')][v]
    if m.group('org'):
        u += {'Council': ' Ради', 'Commission': ' Комісії'}[m.group('org')]
    return u + (f" ({_SPIL[m.group('sp')]})" if m.group('sp') else '') + (' № ' if m.group('no') else ' ') + m.group('n') + ('/' + _SPIL[m.group('kin')] if m.group('kin') else '')


def _z(ch):
    return ch[0] if len(ch) == 1 else ', '.join(ch[:-1]) + ' і ' + ch[-1]


_GR = r'\((?:\d+[a-z]?|[a-z]|[ivx]+)\)'
_PUNKT_ST = re.compile(r'(\d+[a-z]*)((?:' + _GR + r')*)((?:(?:, | and | to )' + _GR + r'(?!\())*)$')


def _stattia(x):
    """«8(1)(b)», «7(1)(b) and (c)», «47(2) and (3)» → (рядок у називному)."""
    m = _PUNKT_ST.match(x)
    if not m:
        return None
    st, gr, dali = m.group(1), re.findall(r'\((\w+)\)', m.group(2)), m.group(3)
    if any(re.fullmatch('[ivx]{2,}', g) for g in gr) or len(gr) > 2 or (dali and not gr):
        return None
    zn = lambda g: g if g[0].isdigit() else f'\u00ab{g}\u00bb'
    imen = lambda g, n=1: ('пункт' if g[0].isdigit() else 'підпункт') + ('и' if n > 1 else '')
    if not gr:
        return f'стаття {st}', f'статті {st}'
    ost = [zn(gr[-1])]
    if dali:
        d = re.findall(r'(, | and | to )\((\w+)\)', dali)
        if any((g[0].isdigit() != gr[-1][0].isdigit()) for _, g in d):
            return None
        if any(z == ' to ' for z, _ in d):
            if len(d) != 1:
                return None
            ost = [f'{zn(gr[-1])}\u2013{zn(d[0][1])}']
        else:
            ost += [zn(g) for _, g in d]
    kinets = f' пункту {gr[0]} статті {st}' if len(gr) == 2 and gr[0][0].isdigit() and not gr[1][0].isdigit() else (f' статті {st}' if len(gr) == 1 else None)
    if kinets is None:
        return None
    return imen(gr[-1], 2 if dali else 1) + ' ' + _z(ost) + kinets, None


def posylannia_ua(t):
    """«Article 8(1)(b) of Regulation (EU) 2017/1001», «Articles 5 and 6», «Regulation (EC) No 1/2003» → українською або None."""
    t = t.strip()
    u = akt_ua(t)
    if u:
        return u
    m = re.match(r'(.+?) \(now (.+)\)$', t)
    if m:
        a, b = posylannia_ua(m.group(1)), posylannia_ua(m.group(2))
        return f'{a} (нині {b[:1].lower() + b[1:]})' if a and b else None
    m = re.match(r'(Articles? .+?)(?: of (.+)| (TEU|TFEU|EC))?$', t)
    if not m:
        m = re.match(r'(First|Second|Third|Fourth) (sentence|paragraph|subparagraph) of (Article .+)$', t)
        if not m:
            return None
        pr = {'First': ('Перше', 'перший'), 'Second': ('Друге', 'другий'), 'Third': ('Третє', 'третій'), 'Fourth': ('Четверте', 'четвертий')}[m.group(1)]
        b = _rodovyi(posylannia_ua(m.group(3)))
        return b and (f'{pr[0]} речення {b}' if m.group(2) == 'sentence' else f'Абзац {pr[1]} {b}')
    akt = m.group(2) or m.group(3)
    if akt:
        r = _INSHI_AKTY.get(akt, (0, None))[1] or akt_ua(akt, 1)
        if not r:
            return None
    ch, prosti = re.split(r'(?:, | and )(?=Articles? |\d)', re.sub(r'^Articles? ', '', m.group(1))), True
    out = []
    for x in ch:
        y = _stattia(re.sub(r'^Articles? ', '', x))
        if not y:
            return None
        out.append(y[0]); prosti &= y[1] is not None
    if len(out) > 1 and prosti:
        r1 = 'Статті ' + _z([x.split(' ')[1] for x in out])
    else:
        r1 = _z(out)
    r1 = r1[:1].upper() + r1[1:]
    return r1 + (' ' + r if akt else '')


def _rodovyi(u):
    if not u:
        return None
    u = u[:1].lower() + u[1:]
    m = re.match(r'(пункт|підпункт|стаття) ', u)
    if not m or ' і ' in u:
        return None
    return {'пункт': 'пункту', 'підпункт': 'підпункту', 'стаття': 'статті'}[m.group(1)] + u[m.end() - 1:]


# ---------- назви справ ----------
_KRAPKA = re.compile(r"(?:\b[^\W\d_]|\b(?:Kft|Inc|Ltd|Co|Corp|Zrt|Nyrt|Bhd|Cía|etc|Jr|Sr|St))\.$")
_NE_OSOBA = re.compile(r'(?:Sons|Co\b|Company|Partners|Associates|Spencer|Sisters|Brothers|Cie|Fils)')


def bez_krapky(n):
    """Кінцева крапка назви в CELLAR — зайва, крім ініціалів і скорочень («A.J.», «S.A.», «Kft.»)."""
    n = n.rstrip()
    return n if _KRAPKA.search(n) else n.rstrip('. ')


def lapky(t):
    t = re.sub(r"(?:(?<=^)|(?<=[\s(]))['\u2018\u201c\u201e\"]\s?([^'\u2018\u2019\u201c\u201d\u201e\"]+?)\s?['\u2019\u201d\u201c\"](?=$|[\s,.;)\-])", '\u00ab\\1\u00bb', t)
    return re.sub(r'\u00ab\s+([^\u00bb]+?)\s*\u00bb', '\u00ab\\1\u00bb', t)


def _bik(x, v):
    x, inshi = x.strip(), ''
    m = re.search(r',? (?:and|et) (?:Others|others|Autres|autres)\.?$', x)
    if m:
        x, inshi = x[:m.start()], (' та інші', ' та інших')[v]
    if STORONY.get(_bez_artyklia(x).lower()):
        return imia(x, v) + inshi
    zn = lambda y: _bez_artyklia(y).lower() in STORONY
    m = re.match(r'(.+?)( \(.+\)| [\u2013\u2014] .+)$', x)       # «Commission (Condor; restructuring aid)», «EUIPO — інший учасник»
    if m and zn(m.group(1)):
        return imia(m.group(1), v) + m.group(2) + inshi
    out = ''
    chastyny = re.split(r'( and | et |, )', x)
    ch = [chastyny[0]]                       # назви з «and» усередині («Council of … and …») зібрати не потрібно — їх знайдено вище
    zv = []
    for i in range(1, len(chastyny), 2):
        zv.append(chastyny[i]); ch.append(chastyny[i + 1])
    for i, y in enumerate(ch):
        u = imia(y, v) if zn(y) else y
        if i:
            z, a = zv[i - 1], ch[i - 1]
            if z == ', ':
                out += ', '
            else:
                a1, y1 = a.strip(), y.strip()
                korotke = lambda q: re.fullmatch(r"(?:[^\W\d_]\.\s?|[^\W\d_]{1,3}\.?\s?){1,4}", q) and q.upper() == q
                if zn(a1) and zn(y1):
                    out += ' і '
                elif zn(a1) or zn(y1) or korotke(a1) or korotke(y1) or re.search(_FORMA + '$', a1) or (' ' in a1 and not _NE_OSOBA.match(y1)):
                    out += ' та '
                else:
                    out += z
        out += u
    return out + inshi


def nazva_ua(n, nazvy=None):
    n = bez_krapky(norm(n))
    if nazvy and n in nazvy:
        return nazvy[n]
    if not n:
        return ''
    m = re.match(r'(?:Requests?|References?) for a preliminary ruling from (?:the )?(.+)$', n)
    if m:
        return 'Преюдиційне звернення ' + m.group(1)
    for rx, ua in ((r'(?:Criminal (?:proceedings|proccedings) against|Procédures? pénales? contre) ', 'Кримінальне провадження щодо '),
                   (r'(?:Proceedings brought by|Procédures? engagées? par) ', 'Провадження за зверненням ')):
        m = re.match(rx, n)
        if m and not re.search(r' (?:v|contre) ', n[m.end():]):
            return lapky(ua + _bik(n[m.end():], 1))
    ch = re.split(r' (?:v|v\.|contre) ', n)
    if len(ch) == 2:
        return lapky(_bik(ch[0], 0) + ' проти ' + _bik(ch[1], 1))
    if len(ch) == 1:
        return lapky(_bik(n, 0))
    return lapky(' проти '.join(re.sub(r',? and Others\b', ' та інші', c) for c in ch))


# ---------- пам'ять ----------
class Pamiat:
    def __init__(self, teka=TEKA):
        self.teka = teka
        self.slova, self.punkty, self.nazvy = {}, {}, {}
        for nazva, d in (('slovnyk.tsv', self.slova), ('nazvy.tsv', self.nazvy)):
            f = os.path.join(teka, nazva)
            if os.path.exists(f):
                for r in open(f, encoding='utf-8'):
                    a, _, b = r.rstrip('\n').partition('\t')
                    if a and b:
                        d[a] = b
        f = os.path.join(teka, 'punkty.jsonl')
        if os.path.exists(f):
            for r in open(f, encoding='utf-8'):
                if r.strip():
                    x = json.loads(r)
                    self.punkty[x['o']] = x['u']

    def slovo_ua(self, f):
        return self.slova.get(f) or posylannia_ua(f)

    def slova_ua(self, w):
        fr = frahmenty(w)
        u = [self.slovo_ua(f) for f in fr]
        if not fr or None in u:
            return ''
        s = ' \u2013 '.join(u)
        return s[:1].upper() + s[1:] + '.'

    def punkt_ua(self, p):
        return self.punkty.get(p) or shablon(p)

    def rezoliutyvna_ua(self, r):
        a, pp = punkty(r)
        v = vstup_ua(a)
        u = [(n, self.punkt_ua(p)) for n, p in pp]
        if v is None or not u or any(x is None for _, x in u):
            return ''
        return ' '.join(([v] if v else []) + [(f'{n}. ' if n else '') + x for n, x in u])

    def nazva(self, n):
        return nazva_ua(n, self.nazvy)


# ---------- перевірка перекладів ----------
def _chysla(t):
    return collections.Counter(re.findall(r'\d+', re.sub(r'(?<=\d)[ \u00a0\u202f](?=\d{3}\b)', '', re.sub(r'\b1er\b', '1', t))))


def _daty(t, mis):
    return collections.Counter((d.replace('1er', '1'), mis.index(m) % 12, y) for d, m, y in re.findall(r'(\d{1,2}|1er) (' + '|'.join(mis) + r') (\d{4})', t))


def perevirka(o, u, typ):
    """Зауваження до перекладу: числа, дати, номери справ, ECLI, напрям висновку, довжина, російські літери."""
    o = re.sub(r'\b1 er\b', '1er', o)         # «1 er octobre» — верхній індекс, відірваний у джерелі
    z = []
    if _chysla(o) != _chysla(u):
        z.append(f'числа: {dict(_chysla(o) - _chysla(u))} / {dict(_chysla(u) - _chysla(o))}')
    if _daty(o, _EN + _FR) != _daty(u, _MIS):
        z.append('дати')
    akty = lambda t: collections.Counter(re.findall(r'\b(?:[CTF]-\d+/\d+|EU:[CTF]:\d+:\d+|\d+/\d+)', t.replace('\u2011', '-').replace('\u2010', '-')))
    if akty(o) != akty(u):
        z.append('номери актів чи справ')
    if re.search('[ыэъёЫЭЪЁ]', u):
        z.append('російська літера')
    if typ == 'r':
        ne = len(re.findall(r'\bnot (?:be interpreted as )?preclud|\bnot having the effect|(?:does|do) not preclude|ne s.oppos\w+ pas', o))
        pe = len(re.findall(r'(?<!not )\bpreclud(?:ing|es?)\b|s.oppos\w+ à(?! ce)|s.oppos\w+ à ce', o))
        nu, pu = len(re.findall(r'не перешкоджа|не має наслідком', u)), len(re.findall(r'не допуска(?:є|ють)', u))
        if ne != nu or (pe > 0) != (pu > 0):
            z.append(f'не допускає / не перешкоджає: {pe}/{ne} — {pu}/{nu}')
    if len(o) > 120 and not 0.6 < len(u) / len(o) < 1.5:
        z.append(f'довжина {len(u) / len(o):.2f}')
    return z


def rezoliutyvna(r, dopovidach=''):
    return cjeu.bez_pidpysiv(bez_oholoshennia(r), dopovidach)


# ---------- команди ----------
def rishennia(meta, z='2020', znach=None):
    c = sqlite3.connect(meta)
    for celex, data, n, w, r, dp, zn in c.execute('SELECT celex, data, storony, kliuchovi_slova, rezoliutyvna, dopovidach, znachennia_ua FROM rishennia '
                                                  'WHERE data >= ? ORDER BY data DESC, celex', (z,)):
        if znach and not set((zn or '').strip('|').split('|')) & znach:
            continue
        yield celex, data, n or '', w or '', rezoliutyvna(r, dp), zn or ''


def cmd_stan(a):
    p, s = Pamiat(), collections.Counter()
    for _, _, n, w, r, zn in rishennia(a.meta, a.z, a.znachennia):
        s['рішень'] += 1
        s['є ключові слова'] += bool(w)
        s['ключові слова українською'] += bool(w and p.slova_ua(w))
        s['є резолютивна частина'] += bool(r)
        s['резолютивна частина українською'] += bool(r and p.rezoliutyvna_ua(r))
        s['усе українською'] += bool((not w or p.slova_ua(w)) and (not r or p.rezoliutyvna_ua(r)))
    for k, v in s.items():
        print(f'{k}: {v}')


def cmd_cherha(a):
    """Черга: одиниці без перекладу; спершу ті, яких бракує найменше до повного перекладу найбільшої кількості рішень."""
    p, slova, pun = Pamiat(), collections.Counter(), collections.Counter()
    for _, _, n, w, r, zn in rishennia(a.meta, a.z, a.znachennia):
        for f in set(frahmenty(w)):
            if p.slovo_ua(f) is None:
                slova[f] += 1
        for _, x in punkty(r)[1]:
            if p.punkt_ua(x) is None:
                pun[x] += 1
    ch = [{'t': 'w', 'n': n, 'o': f} for f, n in slova.most_common()] + [{'t': 'r', 'n': n, 'o': x} for x, n in pun.most_common()]
    print(f'без перекладу: фрагментів {len(slova)} ({sum(map(len, slova))} знаків), пунктів {len(pun)} ({sum(map(len, pun))} знаків)')
    if a.vyhid:
        ch = [x for x in ch if not a.typ or x['t'] == a.typ][:a.skilky]
        with open(a.vyhid, 'w', encoding='utf-8') as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + '\n' for x in ch)
        print(f'{a.vyhid}: {len(ch)} одиниць')


def cmd_dodaty(a):
    p, zauv, dodano = Pamiat(), 0, 0
    for r in open(a.fajl, encoding='utf-8'):
        x = json.loads(r)
        z = perevirka(x['o'], x['u'], x['t'])
        if z and not a.popry:
            zauv += 1
            print(f"НЕ ДОДАНО [{'; '.join(z)}]: {x['o'][:110]}")
            continue
        (p.slova if x['t'] == 'w' else p.punkty)[x['o']] = x['u']
        dodano += 1
    zapysaty(p)
    print(f'додано {dodano}, із зауваженнями {zauv}; у пам\'яті фрагментів {len(p.slova)}, пунктів {len(p.punkty)}')


def makrosy():
    f = os.path.join(TEKA, 'makrosy.tsv')
    if not os.path.exists(f):
        return []
    with open(f, encoding='utf-8') as h:
        return sorted((x.rstrip('\n').split('\t') for x in h if x.strip()), key=lambda m: -len(m[1]))


def zhornuty(t, mk):
    for k, e, _ in mk:
        t = t.replace(e, k)
    return t.replace('must be interpreted as meaning that', 'MBI').replace('of the European Parliament and of the Council', 'of the EPC')


# назви актів, що закінчуються незакритим зворотом («… зі змінами, внесеними …», «… якою скасовано …»), — після них кома потрібна
VIDKRYTI = set('@Aaml @Aavt @Abzp @Acrp @Adub @Aeaw @Aepr @Apsd1 @Apsd2 @Arem @Aret @Arux @Astrok @Aucp @Avde @U119 @U145 @U208 @U269'.split())


def komy(t, mk):
    """Зайва кома між назвою акта («… про спільну систему податку на додану вартість») і продовженням речення."""
    for k, _, u in mk:
        if k not in VIDKRYTI and u in t:
            t = re.sub(re.escape(u) + r', (?=(?:слід тлумачити|і|й|та|[ув] поєднанні|[ув] світлі|не застосову\w+|зі змінами)\b)', lambda m: u + ' ', t)
    return t


def rozhornuty(t, mk):
    t = t.replace('СТТ', 'слід тлумачити так, що')
    for k, _, u in sorted(mk, key=lambda m: -len(m[0])):
        t = t.replace(k, u)
    if re.search(r'@[A-Z]\w', t):
        raise SystemExit(f"невідомий макрос: {t[t.index('@'):][:30]}")
    return komy(t, mk)


def cmd_portsiia(a):
    """Порція за рішеннями (спершу найцитованіші), щоб кожна порція повністю перекладала свої рішення."""
    p, mk, c = Pamiat(), makrosy(), sqlite3.connect(a.meta)
    cyt = dict(c.execute('SELECT na, COUNT(DISTINCT z) FROM posylannia GROUP BY na'))
    cherha = []
    for celex, _, n, w, r, zn in rishennia(a.meta, a.z, a.znachennia):
        od = [('w', x) for x in dict.fromkeys(frahmenty(w)) if p.slovo_ua(x) is None] + \
             [('r', x) for _, x in punkty(r)[1] if p.punkt_ua(x) is None]
        if od:
            cherha.append((-cyt.get(celex, 0), celex, n, od))
    cherha.sort()
    print(f'# рішень без повного перекладу: {len(cherha)}')
    vzhe, out = set(), []
    for i, celex, n, od in cherha[:a.rishen]:
        print(f'## {celex} ({-i}) {n[:90]}')
        for t, x in od:
            if (t, x) not in vzhe:
                vzhe.add((t, x))
                out.append({'t': t, 'o': x})
                print(f'{len(out)}{t}|{zhornuty(x, mk)}')
    with open(a.vyhid, 'w', encoding='utf-8') as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + '\n' for x in out)


def perevireno(teka=TEKA):
    f = os.path.join(teka, 'perevireno.txt')
    return {x.rstrip('\n') for x in open(f, encoding='utf-8') if x.strip()} if os.path.exists(f) else set()


def cmd_zlyty(a):
    p, mk, zauv, dodano, vruchnu = Pamiat(), makrosy(), 0, 0, perevireno()
    with open(a.portsiia, encoding='utf-8') as f:
        od = [json.loads(x) for x in f]
    ua, popry = {}, {int(x) for x in a.popry.split(',') if x}
    with open(a.pereklad, encoding='utf-8') as f:
        for r in f:
            if r.strip():
                n, _, t = r.rstrip('\n').partition('|')
                ua[int(n)] = rozhornuty(t.strip(), mk)
    for n, u in ua.items():
        x = od[n - 1]
        z = perevirka(x['o'], u, x['t'])
        if z and n not in popry:
            zauv += 1
            print(f"НЕ ДОДАНО {n} [{'; '.join(z)}]: {x['o'][:110]}")
            continue
        if z:
            vruchnu.add(x['o'])
        (p.slova if x['t'] == 'w' else p.punkty)[x['o']] = u
        dodano += 1
    zapysaty(p)
    with open(os.path.join(p.teka, 'perevireno.txt'), 'w', encoding='utf-8') as f:
        f.writelines(x + '\n' for x in sorted(vruchnu))
    print(f'додано {dodano}, із зауваженнями {zauv}; без перекладу: {[i for i in range(1, len(od) + 1) if i not in ua] or "немає"}')


def terminy(teka=TEKA):
    f = os.path.join(teka, 'terminy.tsv')
    if not os.path.exists(f):
        return []
    with open(f, encoding='utf-8') as h:
        r = [x.rstrip('\n').split('\t') for x in h if x.strip() and x[0] != '#']
    return [(re.compile(o), re.compile(ne), tak) for o, ne, tak in r]


# в оригіналі назва в незакритих чи подвійних лапках
_LAPKY_VYNIATKY = re.compile(r'SafePACK|SafePack|один мільйон підписів')


def zauvazhennia(o, u, term):
    """Зауваження до оформлення й термінів перекладу (числа й напрям висновку звіряє perevirka)."""
    z = []
    r, ro = u.count('«') - u.count('»'), o.count('\u2018') - o.count('\u2019')
    if r and r * ro <= 0 and not _LAPKY_VYNIATKY.search(u):     # ланцюжок розрізано посеред назви в лапках — у перекладі так само
        z.append('лапки')
    if re.search(r'  | [,;]|,,', u):
        z.append('пробіли')
    if re.search(r'\b(\w{3,}) \1\b', u):
        z.append('повтор слова')
    if re.search(r'статт[юі] 47 статті|@[A-Z]|СТТ|MBI', u):
        z.append('макрос')
    if re.search(r'[а-яіїєґ][a-z]|[a-z][а-яіїєґ]', u, re.I):
        z.append('мішані абетки')
    z += [f'термін «{m.group(0)}» — потрібно «{tak}»' for ro, ne, tak in term if ro.search(o) for m in [ne.search(u)] if m]
    return z


def riznobii(pary):
    """Різні переклади оригіналів, що відрізняються лише артиклем, регістром чи розділовими знаками."""
    d = {}
    for o, u in pary:
        k = re.sub(r'\W+', ' ', re.sub(r'\b(?:the|a|an)\b', '', o.lower())).strip()
        d.setdefault(k, set()).add(u.rstrip(';.').strip().lower())
    return {k: sorted(v) for k, v in d.items() if len(v) > 1}


def cmd_perevirka(a):
    p, term, n = Pamiat(), terminy(), 0
    pary = list(p.slova.items()) + list(p.punkty.items())
    for o, u in pary:
        z = zauvazhennia(o, u, term)
        if z:
            n += 1
            print(f"[{'; '.join(z)}] {o[:90]} → {u[:140]}")
    r = riznobii(pary)
    if a.riznobii:
        for k, v in r.items():
            print(f'різні переклади: {k[:80]} → ' + ' | '.join(x[:120] for x in v))
    print(f'записів {len(pary)}, термінів {len(term)}, зауважень {n}, різних перекладів {len(r)}')
    return 1 if n else 0


def zapysaty(p):
    os.makedirs(p.teka, exist_ok=True)
    with open(os.path.join(p.teka, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
        f.writelines(f'{k}\t{v}\n' for k, v in sorted(p.slova.items()))
    with open(os.path.join(p.teka, 'punkty.jsonl'), 'w', encoding='utf-8') as f:
        f.writelines(json.dumps({'o': k, 'u': v}, ensure_ascii=False) + '\n' for k, v in sorted(p.punkty.items()))
    with open(os.path.join(p.teka, 'nazvy.tsv'), 'w', encoding='utf-8') as f:
        f.writelines(f'{k}\t{v}\n' for k, v in sorted(p.nazvy.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='k', required=True)
    for k in ('stan', 'cherha', 'portsiia'):
        x = sp.add_parser(k)
        x.add_argument('--meta', required=True)
        x.add_argument('--z', default='2020')
        x.add_argument('--znachennia', type=lambda s: set(s.split(',')))
        if k == 'cherha':
            x.add_argument('--vyhid'); x.add_argument('--skilky', type=int, default=200); x.add_argument('--typ', choices=['w', 'r'])
        if k == 'portsiia':
            x.add_argument('--vyhid', required=True)
            x.add_argument('--rishen', type=int, default=45)
    x = sp.add_parser('zlyty')
    x.add_argument('portsiia'); x.add_argument('pereklad'); x.add_argument('--popry', default='', help='номери через кому')
    x = sp.add_parser('dodaty')
    x.add_argument('fajl'); x.add_argument('--popry', action='store_true', help='додати попри зауваження (після перевірки очима)')
    x = sp.add_parser('perevirka')
    x.add_argument('--riznobii', action='store_true')
    a = ap.parse_args()
    sys.exit({'stan': cmd_stan, 'cherha': cmd_cherha, 'dodaty': cmd_dodaty, 'portsiia': cmd_portsiia, 'zlyty': cmd_zlyty,
              'perevirka': cmd_perevirka}[a.k](a))


if __name__ == '__main__':
    main()
