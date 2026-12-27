#!/usr/bin/env python3
"""Український переклад даних вкладки «Практика Суду ЄС» (Judex): назви справ, ключові слова, резолютивні частини.

Автор: В'ячеслав Плескач

Пам'ять перекладу прив'язано до самого тексту оригіналу, а не до номера рішення: якщо джерело змінить текст (наприклад,
французький на англійський), старий переклад не підставиться, а рішення покажеться мовою оригіналу, доки не з'явиться новий.
  pamiat_perekladu/slovnyk.tsv  — фрагмент ланцюжка ключових слів <TAB> українською; багатозначний фрагмент — парою із
        сусіднім («Article 52(1) – Limitation» — «Обмеження», окремо «Limitation» — «Строк давності»; з 1.4.5);
  pamiat_perekladu/punkty.jsonl — {"o": пункт резолютивної частини, "u": українською};
  pamiat_perekladu/terminy.tsv  — вираз в оригіналі <TAB> небажаний варіант (регулярні вирази) <TAB> потрібний варіант;
  pamiat_perekladu/perevireno.txt — оригінали, переклад яких додано попри зауваження після ручної перевірки (--popry);
  pamiat_perekladu/latynka.txt  — латинські вислови перекладу, яких в оригіналі дослівно немає (перевірено очима; 1.6.0);
  pamiat_perekladu/nazvy.tsv    — сторони <TAB> українською (лише коли правила нижче дають не те).
Типові пункти (відхилення позову чи апеляції, судові витрати, скасування рішень), назви сторін і торговельні марки
(«Application for the EU word mark X») перекладають правила
цього файла. Правило: якщо бракує хоча б одного фрагмента чи пункту, поле не перекладається зовсім — без суміші мов.

Команди:
  python3 -I cellar/pereklad.py stan   --meta cellar-meta.sqlite [--z 2020]            скільки перекладено, чого бракує
  python3 -I cellar/pereklad.py cherha --meta cellar-meta.sqlite [--z 2020] [--znachennia 1,3] [--skilky 200] --vyhid ch.jsonl
  python3 -I cellar/pereklad.py portsiia --meta cellar-meta.sqlite --znachennia 1,3 --rishen 45 --vyhid p.jsonl > p.txt
        порція за рішеннями, спершу найцитованіші: рядки «N w|…», «N r|…»; довгі назви актів згорнуто в макроси
        (pamiat_perekladu/makrosy.tsv: @Agdpr тощо), «must be interpreted as meaning that» — MBI
  python3 -I cellar/pereklad.py zlyty p.jsonl p_ua.txt [--popry 164]
        p_ua.txt — рядки «N|переклад» з тими самими макросами і СТТ («слід тлумачити так, що»); перевіряє й додає;
        повторювані звороти: рядок «=RU|Рамкової угоди про строкову роботу…» — далі в порції $RU; постійні ($EUR, $GC,
        $EPR, $NZ, $KC…) — pamiat_perekladu/skorochennia.tsv; невідоме скорочення зупиняє команду, нічого не записавши;
        --popry — номери, які додати попри зауваження (після ручної перевірки)
  python3 -I cellar/pereklad.py dodaty ch_ua.jsonl     перевірити переклади ({"o","u","t": "w"|"r"}) і додати в пам'ять
  python3 -I cellar/pereklad.py perevirka [--riznobii]   уся пам'ять: лапки, пробіли, повтори слів, мішані абетки, залишки макросів
        і небажані варіанти термінів (pamiat_perekladu/terminy.tsv); --riznobii — ще й різні переклади оригіналів, що
        відрізняються лише артиклем чи регістром (довідково). Код 1 — є зауваження; ту саму перевірку виконують тести.
        З 1.8.0 — ще й узгодження сусідніх слів («цього довідки»; потрібен pymorphy3), винятки — uzhodzhennia --pryiniaty
"""
import argparse
import collections
import functools
import json
import os
import re
import sqlite3
import sys

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
import cjeu  # noqa: E402

VERSIIA = '1.8.2'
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
    """(вступ, [(номер або 0, текст)]) — пункти «1. … 2. …» чи «1) … 2) …» з послідовними номерами; «1.2», «No. 2)» — не номер пункту (1.4.1), «lots nos 1 et 2)» — теж (1.8.1);
    «… est rejeté 2) …» без крапки — поділ, а «1) … et 2) …» усередині пункту, коли далі є «. 2)», — ні (1.8.2)."""
    t = norm(r)
    m = _VSTUP.match(t)
    vstup, t = (m.group(1), t[m.end():]) if m else ('', t)
    mezhi, i = [], 0
    while True:
        n = re.compile(r"(?:(?<=^)|(?<=[.;:,\u2019\u201d\u00bb)\]] )|(?<=rejeté )|(?<=and )|(?<=et ))(?<!\d et )(?<!\d and )(?<!No\. )(?<!n° )%d[.)](?!\d) ?(?=\S)" % (len(mezhi) + 1)).search(t, i)
        if not n:
            break
        if re.search(r'\b(?:and|et) $', t[:n.start()]):
            dali = re.compile(r'[.;] (%d[.)] ?)(?=\S)' % (len(mezhi) + 1)).search(t, n.end())
            if dali:
                mezhi.append(dali.span(1))
                i = dali.end()
                continue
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
    dod(*e, 'European Union Intellectual Property Office', 'European Intellectual Property Office (EUIPO)', 'European Union Intellectual Property Office (EUIPO)', 'EUIPO',
        "Office de l'Union européenne pour la propriété intellectuelle", "Office de l'Union européenne pour la propriété intellectuelle (EUIPO)")
    dod('Єдина рада з урегулювання (SRB)', 'Єдиної ради з урегулювання (SRB)', 'Single Resolution Board', 'Single Resolution Board (SRB)',
        'Conseil de résolution unique', 'Conseil de résolution unique (CRU)', 'SRB', 'CRU')
    dod('Європейський центральний банк', 'Європейського центрального банку', 'European Central Bank', 'European Central Bank (ECB)', 'ECB',
        'Banque centrale européenne', 'Banque centrale européenne (BCE)', 'BCE')
    dod('Європейський інвестиційний банк', 'Європейського інвестиційного банку', 'European Investment Bank', 'European Investment Bank (EIB)',
        "Banque européenne d'investissement", "Banque européenne d'investissement (BEI)", 'EIB', 'BEI')
    dod('Європейська служба зовнішньої діяльності (EEAS)', 'Європейської служби зовнішньої діяльності (EEAS)', 'European External Action Service',
        'European External Action Service (EEAS)', 'EEAS', "Service européen pour l'action extérieure", "Service européen pour l'action extérieure (SEAE)", 'SEAE')
    dod('Європейська прокуратура', 'Європейської прокуратури', "European Public Prosecutor's Office", 'Parquet européen')
    dod('Європейська рада', 'Європейської ради', 'European Council', 'Conseil européen')
    dod('Комітет регіонів', 'Комітету регіонів', 'Committee of the Regions', 'Comittee of the Regions', 'Committee of the Regions of the European Union', 'Comité des régions')
    dod('Орган із питань європейських політичних партій і європейських політичних фондів', 'Органу з питань європейських політичних партій і європейських політичних фондів',
        'Authority for European Political Parties and European Political Foundations', 'Autorité pour les partis politiques européens et les fondations politiques européennes')
    dod('Центр перекладів для органів Європейського Союзу (CdT)', 'Центру перекладів для органів Європейського Союзу (CdT)', 'Translation Centre for the Bodies of the European Union',
        'Translation Centre for the Bodies of the European Union (CdT)', "Centre de traduction des organes de l'Union européenne", "Centre de traduction des organes de l'Union européenne (CdT)")
    dod('Місія Європейського Союзу з надання допомоги в інтегрованому управлінні кордонами в Лівії (EUBAM Libya)', 'Місії Європейського Союзу з надання допомоги в інтегрованому управлінні кордонами в Лівії (EUBAM Libya)',
        "Mission d'assistance de l'Union européenne pour une gestion intégrée des frontières en Libye (EUBAM Libya)", 'European Union Integrated Border Management Assistance Mission in Libya (EUBAM Libya)')
    dod('Спеціальний представник Європейського Союзу в Боснії і Герцеговині', 'Спеціального представника Європейського Союзу в Боснії і Герцеговині',
        "Représentant spécial de l'Union européenne en Bosnie-Herzégovine", 'European Union Special Representative in Bosnia and Herzegovina')
    dod('Європейське спільне підприємство з реалізації проєкту ITER та розвитку термоядерної енергетики (Fusion for Energy)', 'Європейського спільного підприємства з реалізації проєкту ITER та розвитку термоядерної енергетики (Fusion for Energy)',
        'European Joint Undertaking for ITER and the Development of Fusion Energy')
    dod('Європейський Союз в особі Європейської Комісії', 'Європейського Союзу в особі Європейської Комісії', 'European Union, represented by the European Commission',
        "Union européenne, représentée par la Commission européenne")
    dod('Сирійська Арабська Республіка', 'Сирійської Арабської Республіки', 'Syrian Arab Republic', 'République arabe syrienne')
    dod('Королівство Камбоджа', 'Королівства Камбоджа', 'Kingdom of Cambodia', 'Royaume du Cambodge')
    dod('Європейський комітет регіонів', 'Європейського комітету регіонів', 'European Committee of the Regions', 'Comité européen des régions')
    dod('Європейський економічний і соціальний комітет', 'Європейського економічного і соціального комітету', 'European Economic and Social Committee',
        'Comité économique et social européen', 'Comité économique et social européen (CESE)', 'European Economic and Social Committee (EESC)', 'CESE', 'EESC')
    dod('Європейська рада із захисту даних (EDPB)', 'Європейської ради із захисту даних (EDPB)', 'European Data Protection Board', 'European Data Protection Board (EDPB)',
        'Comité européen de la protection des données')
    dod('Європейський фонд миру (EPF)', 'Європейського фонду миру (EPF)', 'European Peace Facility', 'European Peace Facility (EPF)')
    dod('Європейське бюро з підтримки притулку (EASO)', 'Європейського бюро з підтримки притулку (EASO)', 'European Asylum Support Office',
        'European Asylum Support Office (EASO)', "Bureau européen d'appui en matière d'asile (EASO)")
    dod('Центр перекладів для органів Європейського Союзу (CdT)', 'Центру перекладів для органів Європейського Союзу (CdT)', 'CdT',
        "Centre de traduction des organes de l'Union européenne", "Centre de traduction des organes de l'Union européenne (CdT)")
    dod('Європейська рахункова палата', 'Європейської рахункової палати', 'European Court of Auditors', 'Cour des comptes européenne', 'Cour des comptes', 'Court of Auditors')
    dod('Європейський інспектор із захисту даних', 'Європейського інспектора із захисту даних', 'European Data Protection Supervisor',
        'European Data Protection Supervisor (EDPS)', 'EDPS', 'Contrôleur européen de la protection des données', 'CEPD')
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
            ('Агентство Європейського Союзу зі співпраці енергетичних регуляторів (ACER)', 'Агентства Європейського Союзу зі співпраці енергетичних регуляторів (ACER)',
             ('European Union Agency for the Cooperation of Energy Regulators', 'European Union Agency for the Cooperation of Energy Regulators (ACER)', 'ACER',
              "Agence de l'Union européenne pour la coopération des régulateurs de l'énergie", "Agence de l'Union européenne pour la coopération des régulateurs de l'énergie (ACER)")),
            ('Агентство Європейського Союзу з основних прав (FRA)', 'Агентства Європейського Союзу з основних прав (FRA)',
             ('European Union Agency for Fundamental Rights', 'European Union Agency for Fundamental Rights (FRA)', 'FRA',
              "Agence des droits fondamentaux de l'Union européenne", "Agence des droits fondamentaux de l'Union européenne (FRA)")),
            ('Агентство Європейського Союзу з авіаційної безпеки (EASA)', 'Агентства Європейського Союзу з авіаційної безпеки (EASA)',
             ('European Union Aviation Safety Agency', 'European Union Aviation Safety Agency (EASA)', 'EASA',
              "Agence de l'Union européenne pour la sécurité aérienne", "Agence de l'Union européenne pour la sécurité aérienne (AESA)")),
            ('Агентство Європейського Союзу зі співпраці правоохоронних органів (Європол)', 'Агентства Європейського Союзу зі співпраці правоохоронних органів (Європолу)',
             ('European Union Agency for Law Enforcement Cooperation', 'European Union Agency for Law Enforcement Cooperation (Europol)', 'Europol', "Agence de l'Union européenne pour la coopération des services répressifs", "Agence de l'Union européenne pour la coopération des services répressifs (Europol)")),
            ('Європейський орган з безпечності харчових продуктів (EFSA)', 'Європейського органу з безпечності харчових продуктів (EFSA)',
             ('European Food Safety Authority', 'European Food Safety Authority (EFSA)', 'EFSA', 'Autorité européenne de sécurité des aliments', 'Autorité européenne de sécurité des aliments (EFSA)')),
            ('Європейський банківський орган (EBA)', 'Європейського банківського органу (EBA)',
             ('European Banking Authority', 'European Banking Authority (EBA)', 'EBA', 'Autorité bancaire européenne', 'Autorité bancaire européenne (ABE)')),
            ('Європейське виконавче агентство з питань освіти та культури (EACEA)', 'Європейського виконавчого агентства з питань освіти та культури (EACEA)',
             ('European Education and Culture Executive Agency', 'European Education and Culture Executive Agency (EACEA)', 'EACEA', "Agence exécutive européenne pour l'éducation et la culture", "Agence exécutive européenne pour l'éducation et la culture (EACEA)")),
            ('Виконавче агентство Європейської дослідницької ради (ERCEA)', 'Виконавчого агентства Європейської дослідницької ради (ERCEA)',
             ('European Research Council Executive Agency', 'European Research Council Executive Agency (ERCEA)', 'ERCEA', 'Agence exécutive du Conseil européen de la recherche', 'Agence exécutive du Conseil européen de la recherche (ERCEA)')),
            ('Європейське виконавче агентство з досліджень (REA)', 'Європейського виконавчого агентства з досліджень (REA)',
             ('European Research Executive Agency', 'Research Executive Agency', 'European Research Executive Agency (REA)', 'REA', 'Agence exécutive européenne pour la recherche', 'Agence exécutive européenne pour la recherche (REA)')),
            ('Агентство Європейського Союзу з оперативного управління великомасштабними ІТ-системами у просторі свободи, безпеки і правосуддя (eu-LISA)', 'Агентства Європейського Союзу з оперативного управління великомасштабними ІТ-системами у просторі свободи, безпеки і правосуддя (eu-LISA)',
             ('European Union Agency for the Operational Management of Large-Scale IT Systems in the Area of Freedom, Security and Justice', 'European Union Agency for the Operational Management of Large-Scale IT Systems in the Area of Freedom, Security and Justice (eu-LISA)', 'eu-LISA')),
            ('Європейський центр профілактики та контролю захворювань (ECDC)', 'Європейського центру профілактики та контролю захворювань (ECDC)',
             ('European Centre for Disease Prevention and Control', 'European Centre for Disease Prevention and Control (ECDC)', 'Centre européen de prévention et de contrôle des maladies', 'Centre européen de prévention et de contrôle des maladies (ECDC)', 'ECDC')),
            ('Європейське оборонне агентство (EDA)', 'Європейського оборонного агентства (EDA)',
             ('European Defence Agency', 'European Defence Agency (EDA)', 'Agence européenne de défense', 'Agence européenne de défense (EDA)', 'EDA')),
            ('Агентство Європейського Союзу з кібербезпеки (ENISA)', 'Агентства Європейського Союзу з кібербезпеки (ENISA)',
             ('European Union Agency for Cybersecurity', 'European Union Agency for Cybersecurity (ENISA)', "Agence de l'Union européenne pour la cybersécurité", "Agence de l'Union européenne pour la cybersécurité (ENISA)", 'ENISA')),
            ('Виконавче агентство Європейської ради з інновацій та МСП (Eismea)', 'Виконавчого агентства Європейської ради з інновацій та МСП (Eismea)',
             ('European Innovation Council and SMEs Executive Agency', 'European Innovation Council and SMEs Executive Agency (Eismea)', "Agence exécutive pour le Conseil européen de l'innovation et les PME", "Agence exécutive pour le Conseil européen de l'innovation et les PME (Eismea)", 'Eismea')),
            ("Європейське виконавче агентство з питань охорони здоров'я та цифрових технологій (HaDEA)", "Європейського виконавчого агентства з питань охорони здоров'я та цифрових технологій (HaDEA)",
             ('European Health and Digital Executive Agency', 'European Health and Digital Executive Agency (HaDEA)', 'HaDEA')),
            ('Агентство Європейського Союзу з питань наркотиків (EUDA)', 'Агентства Європейського Союзу з питань наркотиків (EUDA)',
             ('European Union Drugs Agency', 'European Union Drugs Agency (EUDA)', 'EUDA')),
            ("Європейське агентство з безпеки та здоров'я на роботі (EU-OSHA)", "Європейського агентства з безпеки та здоров'я на роботі (EU-OSHA)",
             ('European Agency for Safety and Health at Work', 'European Agency for Safety and Health at Work (EU-OSHA)', 'EU-OSHA')),
            ('Європейське агентство з контролю за рибальством (EFCA)', 'Європейського агентства з контролю за рибальством (EFCA)',
             ('European Fisheries Control Agency', 'European Fisheries Control Agency (EFCA)', 'Agence européenne de contrôle des pêches', 'Agence européenne de contrôle des pêches (EFCA)', 'EFCA')),
            ('Супутниковий центр Європейського Союзу (SatCen)', 'Супутникового центру Європейського Союзу (SatCen)',
             ('European Union Satellite Centre', 'European Union Satellite Centre (SatCen)', "Centre satellitaire de l'Union européenne", "Centre satellitaire de l'Union européenne (SatCen)", 'SatCen')),
            ('Виконавче агентство з питань інновацій і мереж (INEA)', 'Виконавчого агентства з питань інновацій і мереж (INEA)',
             ('Innovation and Networks Executive Agency', 'Innovation and Networks Executive Agency (INEA)', 'INEA')),
            ('Європейське агентство з авіаційної безпеки (EASA)', 'Європейського агентства з авіаційної безпеки (EASA)',
             ('European Aviation Safety Agency', 'European Aviation Safety Agency (EASA)', 'EASA')),
            ('Виконавче агентство з питань освіти, аудіовізуальних засобів і культури (EACEA)', 'Виконавчого агентства з питань освіти, аудіовізуальних засобів і культури (EACEA)',
             ('Education, Audiovisual and Culture Executive Agency', 'Education, Audiovisual and Culture Executive Agency (EACEA)')),
            ('Європейське виконавче агентство з клімату, інфраструктури та довкілля (CINEA)', 'Європейського виконавчого агентства з клімату, інфраструктури та довкілля (CINEA)',
             ('European Climate, Infrastructure and Environment Executive Agency', 'European Climate, Infrastructure and Environment Executive Agency (CINEA)', 'CINEA')),
            ('Європейський центр розвитку професійної підготовки (Cedefop)', 'Європейського центру розвитку професійної підготовки (Cedefop)',
             ('European Centre for the Development of Vocational Training', 'European Centre for the Development of Vocational Training (Cedefop)', 'Cedefop')),
            ('Агентство Європейського Союзу з космічної програми (EUSPA)', 'Агентства Європейського Союзу з космічної програми (EUSPA)',
             ('European Union Agency for the Space Programme', 'European Union Agency for the Space Programme (EUSPA)', 'EUSPA', "Agence de l'Union européenne pour le programme spatial", "Agence de l'Union européenne pour le programme spatial (EUSPA)")),
            ('Агентство Європейського Союзу з питань притулку (EUAA)', 'Агентства Європейського Союзу з питань притулку (EUAA)',
             ('European Union Agency for Asylum', 'European Union Agency for Asylum (EUAA)', 'EUAA', "Agence de l'Union européenne pour l'asile", "Agence de l'Union européenne pour l'asile (AUEA)")),
            ('Європейський офіс підтримки у сфері притулку (EASO)', 'Європейського офісу підтримки у сфері притулку (EASO)',
             ('European Asylum Support Office', 'European Asylum Support Office (EASO)', 'EASO')),
            ('Європейський орган з цінних паперів і ринків (ESMA)', 'Європейського органу з цінних паперів і ринків (ESMA)',
             ('European Securities and Markets Authority', 'European Securities and Markets Authority (ESMA)', 'ESMA')),
            ('Європейський орган зі страхування та професійного пенсійного забезпечення (EIOPA)', 'Європейського органу зі страхування та професійного пенсійного забезпечення (EIOPA)',
             ('European Insurance and Occupational Pensions Authority', 'European Insurance and Occupational Pensions Authority (EIOPA)', 'EIOPA')),
            ('Агентство Європейського Союзу зі співпраці у сфері кримінального правосуддя (Євроюст)', 'Агентства Європейського Союзу зі співпраці у сфері кримінального правосуддя (Євроюсту)',
             ('European Union Agency for Criminal Justice Cooperation', 'European Union Agency for Criminal Justice Cooperation (Eurojust)', 'Eurojust')),
            ('Європейське агентство з морської безпеки (EMSA)', 'Європейського агентства з морської безпеки (EMSA)',
             ('European Maritime Safety Agency', 'European Maritime Safety Agency (EMSA)', 'EMSA')),
            ('Європейське агентство з довкілля (EEA)', 'Європейського агентства з довкілля (EEA)', ('European Environment Agency', 'European Environment Agency (EEA)')),
            ('Європейський інвестиційний фонд (EIF)', 'Європейського інвестиційного фонду (EIF)', ('European Investment Fund', 'European Investment Fund (EIF)', 'EIF', "Fonds européen d'investissement", "Fonds européen d'investissement (FEI)")),
            ('Європейський фонд з поліпшення умов життя і праці (Eurofound)', 'Європейського фонду з поліпшення умов життя і праці (Eurofound)',
             ('European Foundation for the Improvement of Living and Working Conditions', 'European Foundation for the Improvement of Living and Working Conditions (Eurofound)', 'Eurofound')),
            ('Європейське агентство з контролю за рибальством (EFCA)', 'Європейського агентства з контролю за рибальством (EFCA)',
             ('European Fisheries Control Agency', 'European Fisheries Control Agency (EFCA)', 'EFCA')),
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
                    ('Грецьк', ('Hellenic Republic', 'République hellénique')), ('Французьк', ('French Republic', 'République française', 'Republic of France')),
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
    for en, fr, a, b in (('Ireland', 'Irlande', 'Ірландія', 'Ірландії'), ('Iceland', 'Islande', 'Ісландія', 'Ісландії'), ('Hungary', 'Hongrie', 'Угорщина', 'Угорщини'), ('Romania', 'Roumanie', 'Румунія', 'Румунії'),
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


_MOVA = {'en': False}           # мова пункту, який розбирає _odyn: в англійському тексті «La», «Les», «L'» — частина назви


def imia(x, v=0, suvoro=True):
    """Сторона в називному (0) чи родовому (1) відмінку; компанії й особи — латиницею; None — невідома загальна назва."""
    x = re.sub(r'^\s*the (?=(?:Mr|Ms|Mrs) )', '', x)          # «the Mr Sebastian Veit» (1.5.1)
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
    if re.match(r"(?:The|La|Le|Les)\s+[A-Z\u00c0-\u00dd]|L'[A-Z\u00c0-\u00dd]" if _MOVA['en'] else r"L'Or\u00e9al\b|La Banque postale\b", x.replace('\u2019', "'").strip()):    # артикль — частина назви («L'Oréal», «La Banque postale»; 1.4.5)
        return x.strip()
    return y


def perelik(t):
    """Поділ переліку сторін. Непевне «and» усередині назви компанії — без поділу (повертає None, коли не ясно)."""
    t = t.strip().rstrip(',')
    zakhyst = {}
    for m in list(re.finditer(r'\([^()]*(?:,| and | et )[^()]*\)', t))[::-1]:       # кома, «and» чи «et» у дужках не ділять перелік
        zakhyst[f'\x01{len(zakhyst)}\x02'] = m.group(0)
        t = t[:m.start()] + f'\x01{len(zakhyst) - 1}\x02' + t[m.end():]
    for k in sorted((k for k in STORONY if ' and ' in k or ' et ' in k), key=len, reverse=True):
        for m in list(re.finditer(re.escape(k), t.replace('\u2019', "'"), re.I))[::-1]:
            kl = f'\x01{len(zakhyst)}\x02'
            zakhyst[kl] = t[m.start():m.end()]
            t = t[:m.start()] + kl + t[m.end():]
    ch = [x for x in re.split(r',? as well as |,? ainsi que |, and |, et |, (?!(?:' + _FORMA + r'|S\.|SLU|SRL|SAU|Lda|Unipessoal|Aktien|Kommandit|National Association|Magyarország|L\.P|e\.\s?V|a\. ?s|spol|akc|kom)(?=$|[\s,.;)]))| and (?=the |Mr |Ms |Mrs |\x01)| et (?=la |le |les |l[\'\u2019]|M\. |Mme |\x01)', t) if x and x.strip()]
    zlyti = []                 # «Medis, farmacevtska družba, d.o.o.» — одна назва
    for x in ch:
        if zlyti and re.match(r"(?!the |la |le |les |l['\u2019]|e\.)[a-z\u00df-\u00ff][^\W\d_A-Z]+(?: [^\W\d_A-Z]+)*(?=$|,|\.)", x.strip()):
            zlyti[-1] += ', ' + x.strip()
        else:
            zlyti.append(x)
    if len(zlyti) > 1 and not re.search(r'\b(?:and|et|as well as|ainsi que)\b', t):
        zlyti = [', '.join(x.strip() for x in zlyti)]            # без «and» — одна назва з комами («Vallegre, Vinhos do Porto, SA»; 1.5.1)
    ch, out = zlyti, []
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


def _i(x):
    """Сполучник перед останньою стороною: перед «І» — «та» («Королівство Бельгія та Італійська Республіка»; 1.8.1)."""
    return ' та ' if re.match(r'[ІЇ][а-яіїєґ]', x) else ' і '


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
    return (u[0] if len(u) == 1 else ', '.join(u[:-1]) + _i(u[-1]) + u[-1]), n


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


_ODNYNA = re.compile(r"^(?!.*(?:\beach\b|\bchacune?\b))(?:Orders (?P<a>[^;]+?),? to (?:bear|pay) (?:its|his|her) own costs|(?P<b>[^;]+?),? (?:est condamnée?|supportera|supporte)[ ,])")


def _odna_storona(x):
    """Одна сторона, у назві якої є кома («Penguin Random House Grupo Editorial, S.A.U., est condamnée»): однина дієслова — не перелік (1.4.5)."""
    m = _ODNYNA.match(x)
    a = m and (m.group('a') or m.group('b'))
    if not a or ',' not in a or re.search(r'\b(?:and|et) (?:the|la|le) ', a) or (imena(a) or ('', 1))[1] < 2:
        return None
    u = _shablon(x.replace(a, '\x03X', 1))
    return u.replace('\x03X', a) if u else None


def _odyn(t):
    k = t[-1] if t[-1:] in '.;' else ''
    x = t.rstrip('.; ') + ('.' if re.search(r'(?:\b(?:Inc|Corp|Co|Ltd|ltd)|& C)\.;$', t) or re.search(r'(?:' + _FORMA + r')\.?[;.]?$', t) and re.search(r'\.[;.]?$', t) and re.search(r' [A-Za-z.]*\.[A-Za-z]\.?[;.]?$', t) else '')
    _MOVA['en'] = bool(re.match(r'(?:Orders|Declares|Dismisses|Annuls|Sets aside|Joins|Refers)\b', x))
    u = _odna_storona(x) or _shablon(x) or vytraty_ua(x)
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
        if b and re.search(r"\bdans (?:l'affaire|les affaires)\b", b):      # номер справи після назви сторони — у vytraty_ua (1.6.1)
            return None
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
        a = nazva_ua(s[s.index(m.group(4)) + 4:s.index(' (' + m.group(7))].lstrip(', ').replace(' — ', ' – '))
        return f"Скасувати {'рішення' if m.group(1) == 'judgment' else 'ухвалу'} Загального суду Європейського Союзу від {data_ua(*m.group(2, 3, 4))} у справі {a} ({m.group(7)},{' не опубліковано,' if m.group(8) else ''} {m.group(9)})"
    m = re.match(r"(?:Dismisses|Rejects) the (action|appeal|request|application) (?:as to|for) the remainder$", s)
    if m:
        return 'У решті ' + {'action': 'позов', 'appeal': 'апеляцію', 'request': 'вимогу', 'application': 'заяву'}[m.group(1)] + ' відхилити'
    m = re.match(r'(?:The|Declares that the) requests? for a preliminary ruling (?:from|made by|submitted by) (?:the )?(.+?),? (?:made )?by (?:decision|order) of ' + DATA + r',? is inadmissible$', s)
    if m and not re.search(r' and |\bdesignated\b|, Czech Republic\)|[a-z] (?:in|for|of) [a-z]', m.group(1)) and not re.search(r'\([^)]*\([^)]*$', m.group(1)):
        q = re.match(r'(.+?) \(([^()]+), ([^(),]+)\)$', m.group(1))
        if not q:
            return f"Преюдиційний запит {m.group(1)}, поданий рішенням від {data_ua(*m.group(2, 3, 4))}, є неприйнятним"
    return None

# ---------- судові витрати з частками, застереженнями і назвами установ (коли правила вище не спрацювали) ----------
_CHASTKY = {'half': ('половину', 1), 'one half': ('половину', 1), 'a half': ('половину', 1), 'one-half': ('половину', 1), 'la moitié': ('половину', 1), 'a third': ('третину', 1), 'one third': ('третину', 1),
            'one-third': ('третину', 1), 'un tiers': ('третину', 1), 'le tiers': ('третину', 1), 'two thirds': ('дві третини', 1), 'two-thirds': ('дві третини', 1), 'deux tiers': ('дві третини', 1),
            'les deux tiers': ('дві третини', 1), 'one quarter': ('чверть', 1), 'a quarter': ('чверть', 1), 'one-quarter': ('чверть', 1), 'un quart': ('чверть', 1), 'le quart': ('чверть', 1),
            'three quarters': ('три чверті', 1), 'three-quarters': ('три чверті', 1), 'trois quarts': ('три чверті', 1), 'les trois quarts': ('три чверті', 1), 'one fifth': ("п'яту частину", 1),
            'one-fifth': ("п'яту частину", 1), 'un cinquième': ("п'яту частину", 1), 'two fifths': ("дві п'ятих", 1), 'two-fifths': ("дві п'ятих", 1), 'deux cinquièmes': ("дві п'ятих", 1), 'three fifths': ("три п'ятих", 1), 'three-fifths': ("три п'ятих", 1),
            'trois cinquièmes': ("три п'ятих", 1), 'four fifths': ("чотири п'ятих", 1), 'four-fifths': ("чотири п'ятих", 1), 'quatre cinquièmes': ("чотири п'ятих", 1), 'one tenth': ('десяту частину', 1),
            'one-tenth': ('десяту частину', 1), 'un dixième': ('десяту частину', 1), 'nine tenths': ("дев'ять десятих", 1), 'neuf dixièmes': ("дев'ять десятих", 1), 'all': ('усі', 0)}
_CH = r"(?:(?P<%s>" + '|'.join(sorted(_CHASTKY, key=len, reverse=True)) + r") (?:of |de |des )?)?"
_KHVOSTY = (
    (r"(?:both )?(?:incurred )?(?:relating )?(?:both )?(?:in|to|at|for) (?:the )?(?:proceedings at )?first instance and (?:on|in|to) (?:the )?(?:present )?appeal(?: proceedings)?", "у провадженні в першій інстанції та апеляційному провадженні"),
    (r"both (?:in the proceedings )?at first instance and (?:on|in the|in the present) appeal(?: proceedings)?", "у провадженні в першій інстанції та апеляційному провадженні"),
    (r"in the present appeal and in the proceedings at first instance", "у цьому апеляційному провадженні та у провадженні в першій інстанції"),
    (r"in relation to the proceedings at first instance and to the appeal proceedings|relating both to the proceedings at first instance and (?:to|on) (?:the )?appeal(?: proceedings)?|relating to the proceedings at first instance and (?:to|on) (?:the )?appeal(?: proceedings)?", "у провадженні в першій інстанції та апеляційному провадженні"),
    (r"(?:incurred )?(?:in|for the purposes of|relating to|in relation to|in connection with|in the course of|during|before|in the context of) (?:the )?(?:present )?(?:proceedings |main action |action )?(?:before |at )?(?:the )?(?:proceedings )?(?:before )?the (?:General )?Court", None),
    (r"dans le cadre de la procédure devant le Tribunal|(?:aux fins|au cours|dans le cadre) de la procédure devant le Tribunal|afférents à la procédure devant le Tribunal|devant le Tribunal", "у провадженні в Загальному суді"),
    (r"(?:(?:incurred )?(?:in (?:relation to|connection with|the context of|respect of)|relating to|for the purposes of|in|on) (?:the )?(?:present |main )?(?:appeal proceedings|appeal|proceedings on appeal)|aux fins (?:du|du présent) pourvoi|dans le cadre du (?:présent )?pourvoi|afférents au (?:présent )?pourvoi)", "в апеляційному провадженні"),
    (r"(?:in|relating to|in relation to|in respect of|of) the cross-appeals?|afférents au pourvoi incident", "у зв'язку із зустрічною апеляцією"),
    (r"(?:incurred )?(?:relating to|in relation to|in|in connection with) (?:the )?proceedings at first instance|(?:incurred )?at first instance|afférents à la procédure de première instance", "у провадженні в першій інстанції"),
    (r"(?:in|relating to|in relation to|for the purposes of|in connection with|of|in the context of) (?:the )?(?:present|these) proceedings|de la présente procédure|afférents à la présente (?:procédure|instance)|dans le cadre de la présente (?:procédure|instance)|de la présente instance", "у цьому провадженні"),
    (r"in the main action|(?:in|in the context of|relating to) the main proceedings", "в основному провадженні"), (r"(?:in|in relation to|relating to) the cross-claim", "у зв'язку із зустрічним позовом"),
    (r"(?:in|relating to) the present action", "у цьому провадженні"),
    (r"(?:incurred )?(?:in|relating to|in relation to|in connection with|in respect of) Cases? (?P<spr>[CTF]-\d+/\d+(?: [A-Z]+)*(?:(?:, | and |, and )[CTF]-\d+/\d+(?: [A-Z]+)*)*)", 'SPR'),
    (r"(?:afférents à|dans) (?:l'affaire|les affaires) (?P<spr>[CTF]-\d+/\d+(?: [A-Z]+)*(?:(?:, | et )[CTF]-\d+/\d+(?: [A-Z]+)*)*)", 'SPR'))
_ZOKREMA = (
    (r",? including (?:those|the costs|the necessary costs|those necessarily|the costs necessarily|the expenses necessarily)(?: which (?:it|he|she|they|the latter party))? ?(?:necessarily )?(?:incurred )?(?:by \w+ )?(?:relating to|in relation to|of|in connection with|in|for the purposes of|in respect of|concerning) (?:the )?(?:proceedings for interim (?:measures|relief)|interim proceedings|interlocutory proceedings|application for interim measures|interim measures proceedings)(?: before the (?:General )?Court)?",
     "зокрема пов'язані з провадженням щодо тимчасових заходів"),
    (r",? (?:y compris|en ce compris) (?:ceux|les dépens|aux dépens)(?: exposés)? (?:afférents à|relatifs à|exposés dans le cadre de|dans le cadre de|liés à|de) la procédure (?:de|en) référé(?: dans l'affaire (?P<spr>T-\d+/\d+ R))?",
     "зокрема пов'язані з провадженням щодо тимчасових заходів"),
    (r",? including (?:those|the costs|the necessary costs|the costs necessarily|the expenses necessarily|the indispensable costs)(?: which (?:it|he|she|they|the latter party))?,? ?(?:necessarily )?(?:incurred )?(?:by \w+ )?(?:for the purposes of the proceedings before|in the proceedings before|before|in respect of the proceedings before|for the purposes of the appeal proceedings before|for the purposes of proceedings before) the (?:\w+ )?Boards? of Appeal(?: of (?:EUIPO|the European Union Intellectual Property Office(?: \(EUIPO\))?))?",
     "зокрема понесені в провадженні в апеляційній раді EUIPO"),
    (r",? (?:y compris|en ce compris) (?:ceux|aux dépens|les dépens|les frais|aux frais)(?: indispensables)?(?: exposés)?(?: par (?:celle-ci|celui-ci|cette dernière))? (?:aux fins de la|au cours de la|dans la|dans le cadre de la) procédure devant (?:la|une) (?:\w+ )?chambre de recours(?: de l'EUIPO)?",
     "зокрема понесені в провадженні в апеляційній раді EUIPO"))
_NE_NAZVA = re.compile(r"\b(?:in|before|including|relating|relation|incurred|proceedings|costs|appeals?|Cases?|which|respect|purposes?|connection|context|that|respectively|each|half|third|thirds|quarters?|"
                       r"bear|pay|to|on|as|well|own|by|with|dépens|procédure|affaires?|frais|exposés|chacune?|ainsi|que|outre|dans|afférents|supporter|incident|principal|moitié|tiers|dont|whose|annex|annexe|"
                       r"jointly|severally|solidairement|solidarité|tandis|while|are|is|sont|est|\w+aient|parties|requérante?s?|applicants?|interveners?)\b")


def _nazvy_vilno(t, odna, v, fr=False):
    """Перелік сторін без суворої перевірки на загальні слова; odna=True — точно одна сторона («its own costs»)."""
    a = imena(t, v)
    if a and (not odna or a[1] == 1) and (fr or not re.search(r"(?:^|, |and )(?:La |Le |Les |L')", t)):
        return a
    if _NE_NAZVA.search(re.sub(r'\([^)]*\)', '', t)) or not re.match(r"(?:the |la |le |les |l')?[\w'\"\u201c\u201e\u00ab\u2018]", t.strip()) or len(t) > 900:
        return None
    if odna is None and re.search(r' (?:and|et) ', t):
        return None
    ch = [t] if odna else perelik(t)
    if ch is None:
        m = re.match(r'([^,]+?) (?:and|et) ([^,]+? (?:and|et) [^,]+)$', t)       # «the Italian Republic and Airbus Defence and Space GmbH» (1.6.0)
        if m and _bez_artyklia(m.group(1)).lower() in STORONY and re.search(r' ' + _FORMA + r'$', m.group(2)) and len(re.findall(_FORMA, m.group(2))) == 1:
            ch = [m.group(1), m.group(2)]
        else:
            ch = perelik(re.sub(r' (?:and|et) (?=(?:[^,()]|\([^()]*\))*$)', ' and the ', t))
        if ch is None:
            return None
    u = []
    for x in ch:
        y = _bez_artyklia(x)
        z = STORONY.get(y.lower())
        if z:
            u.append(z[v]); continue
        if not fr and re.match(r"(?:La|Le|Les) |L'", x):     # в англійському тексті французький артикль — частина назви
            u.append(x); continue
        if re.search(r"\b(?:Authority|Agency|Agence|Ministry|Ministère|Supreme|Executive|Undertaking|Entreprise commune|Autorité|Office|Union|Committee|Comité|Court|Mission)\b|, (?:Spain|Italy|Germany|France|Poland|Portugal|Ireland)\)|^(?:Au|En|Dans|Aux|\u00c0|S'agissant) |^(?:Assembl[\u00e9e]e|Conseil) ", y):
            return None
        z = imia(x, v)
        if z is None:
            if not (re.match(r"[^\W\d_a-z\u00df-\u00ff]|[0-9\"\u201c\u201e\u00ab]|[a-z]+[A-Z]", y) or re.search(r'\s' + _FORMA + r'(?=$|[\s,.])', y)) or re.match(r'(?:M|MM|Mmes|Mr|Ms)\b\.? ', x.strip()):
                return None
            z = y
        u.append(z)
    return (u[0] if len(u) == 1 else ', '.join(u[:-1]) + _i(u[-1]) + u[-1]), 2 if len(u) > 1 else 1


def _khvist(t):
    """Відрізає від кінця речення застереження й уточнення: (решта, українською)."""
    zok = khv = ''
    for rx, ua in _ZOKREMA:
        m = re.search(rx + '$', t)
        if m:
            t = t[:m.start()]
            zok = ', ' + ua + (f" у справі {m.group('spr')}" if 'spr' in m.groupdict() and m.group('spr') else '')
            break
    for rx, ua in _KHVOSTY:
        m = re.search(r',? (?:' + rx + ')$', t)
        if m:
            if ua is None:
                ua = 'у провадженні в Загальному суді'      # «before the Court» без «of Justice» — лише в рішеннях Загального суду (1.6.1)
            elif ua == 'SPR':
                nm = re.sub(r',? (?:and|et) ', ' і ', m.group('spr'))
                ua = f"у справ{'ах' if len(re.findall(r'[CTF]-', nm)) > 1 else 'і'} {nm}"
            t, khv = t[:m.start()], ' ' + ua
            break
    return t, khv, zok


_VL = r"(?:its|his|her|their|ses|leurs)(?: own)?(?: respective)?(?: propres)? (?:costs|dépens)"
_INSHI = r"(?:the costs|those|costs|les dépens|ceux|dépens)"


def vytraty_ua(t):
    s = re.sub(r'\s+', ' ', t.replace('\u2019', "'")).rstrip('; ')
    fr = not s.startswith(('Orders', 'Declares'))
    if s.count(' to bear') > 1 or re.search(r';|\btandis\b|\bwhile\b|\bwhich shall\b|respectively', s):
        return None
    s, khv, zok = _khvist(s)
    m = re.match(r"(?:Orders|Declares that) (?P<a>.+?),? ?(?P<k>each |respectively |are each )?(?:to|shall|is to|are to|must) (?P<k2>each )?(?P<d>bear|pay)s?,? (?P<p>.+)$", s) or \
        re.match(r"(?P<a>.+?),? (?:est condamnée?|sont condamnée?s|supportera|supporteront|supporte|supportent)(?P<k>,? chacune?)?,?(?: (?:à (?P<d>supporter)|aux dépens (?=exposés)))?,? ?(?P<p>.+)$", s)
    m2 = re.match(r"Orders (?P<a>.+?), in addition to (?:bearing |paying )?(?:its|his|her|their) own costs, to pay (?P<p>.+)$", s)
    if m2:
        a, p, k, svoi = m2.group('a'), m2.group('p'), '', True
    elif m:
        a, p, k, svoi = m.group('a'), m.group('p').strip(), (m.group('k') or '') + (m.groupdict().get('k2') or ''), None
        if 'aux dépens' in s and p.startswith('exposés'):
            p = 'les dépens ' + p
        if 'aux dépens' in s and p == 'aux dépens':
            p = 'les dépens'
    else:
        return None
    a, khv_a = re.sub(r',$', '', a), ''
    odna = None if re.search(r'\b(?:leurs|their)\b', s) is None and not re.search(r'\b(?:its|his|her|ses)\b', s) else not re.search(r'\b(?:leurs|their)\b', s)
    # форми присудка
    q = re.sub(r"^(?:,? ?outre |in addition to (?:bearing |paying )?)(" + _VL + r"),? (?:to pay )?", r"\1 and ", p)
    q = re.sub(r",? in addition to (?:bearing |paying )?(" + _VL + r")$", r" and \1", q)
    q = re.sub(r"^" + _CH % 'z' + r"(?P<i>" + _INSHI + r")(?P<r>.*?),? (?:and|et)(?: to)?(?: (?:bear|pay))? (?P<v>" + _VL + r")$",
               lambda x: x.group('v') + ' and ' + (x.group('z') + ' of ' if x.group('z') else '') + x.group('i') + x.group('r'), q)
    r = re.match(r"(?P<v>" + _CH % 'v1' + _VL + r")?(?:(?P<sp>,? (?:and|et|ainsi que|as well as)(?:,? (?:each )?(?:to |that they )?(?:pay|bear|reimburse))?,?(?: chacune?,?)? )?(?P<i>" + _CH % 'i1' + _INSHI +
                 r")(?: (?:of|(?:necessarily )?incurred by|exposés par|encourus par|de la|de l'|d'|du|des|de|borne by) ?(?P<o>.+))?)?$", q)
    if not r or not (r.group('v') or r.group('i')) or (r.group('v') and r.group('i') and not r.group('sp')) or (not r.group('v') and r.group('sp')):
        return None
    a = re.sub(r'^MM\. ([^,]+?) et ', r'M. \1 et M. ', a)
    A = {'each party': ('Кожна сторона', 1), 'the parties': ('Сторони', 2), 'chaque partie': ('Кожна сторона', 1), 'les parties': ('Сторони', 2)}.get(a.lower()) or _nazvy_vilno(a, odna, 0, fr)
    if not A:
        return None
    ch, bag = [], A[1] > 1
    if svoi:
        if r.group('v'):
            return None
        ch.append('власні судові витрати')
    if r.group('v'):
        z = _CHASTKY.get(r.group('v1'))
        ch.append(f'{z[0]} власних судових витрат' if z and z[1] else 'власні судові витрати')
    if r.group('i'):
        z = _CHASTKY.get(r.group('i1'))
        x = f'{z[0]} судових витрат' if z and z[1] else 'всі судові витрати' if z else 'судові витрати'
        if r.group('o'):
            o = re.sub(r",? (?:and|et) (?:by |par |of |de |d')(?=the |la |le |les |l'|[A-Z])", ' and ', re.sub(r", (?:by|par|of) (?=the |la |le |les |l'|[A-Z])", ', ', r.group('o')))
            B = _nazvy_vilno(o, None, 1, fr)
            if not B:
                return None
            x += ' ' + B[0]
        elif r.group('v') or r.group('i').endswith(('those', 'ceux')):
            return None
        ch.append(x)
    kozh = bag and (k.strip(' ,') or re.search(r'\beach\b|\bchacune?\b', q)) and len(ch) > 1 and re.match(r'половин|трет|дв[іа]|чверт|три|чотири|дес|дев|п\'ят', ch[1])
    dies = 'несуть' if bag else 'несе'
    if not r.group('v') and not svoi and r.group('o'):
        dies = 'відшкодовують' if bag else 'відшкодовує'
    u = f"{A[0]} {dies} {ch[0]}" + (f" та{' кожна сторона \u2013' if kozh else ''} {ch[1]}" if len(ch) > 1 else '') + khv + zok
    return u


# ---------- посилання на акти й статті у ключових словах ----------
_AKT = re.compile(r"(?:(?P<org>Council|Commission) )?(?P<vyd>(?:Implementing |Delegated |Framework )?(?:Regulation|Directive|Decision|Recommendation))s? "
                  r"(?:\((?P<sp>EU|EC|EEC|EU, Euratom|EC, Euratom|EEC, Euratom|ECSC|CFSP|Euratom)\) )?(?P<no>No )?(?P<n>\d+/\d+)(?:/(?P<kin>EC|EU|EEC|CFSP|JHA|Euratom|ECSC))?$")
_VYDY = {'Regulation': ('Регламент', 'Регламенту'), 'Directive': ('Директива', 'Директиви'), 'Decision': ('Рішення', 'Рішення'), 'Recommendation': ('Рекомендація', 'Рекомендації'),
         'Implementing Regulation': ('Імплементаційний регламент', 'Імплементаційного регламенту'), 'Delegated Regulation': ('Делегований регламент', 'Делегованого регламенту'),
         'Implementing Decision': ('Імплементаційне рішення', 'Імплементаційного рішення'), 'Framework Decision': ('Рамкове рішення', 'Рамкового рішення'),
         'Delegated Decision': ('Делеговане рішення', 'Делегованого рішення'), 'Delegated Directive': ('Делегована директива', 'Делегованої директиви'),
         'Implementing Directive': ('Імплементаційна директива', 'Імплементаційної директиви')}
_SPIL = {'EU': 'ЄС', 'EC': 'ЄС', 'EEC': 'ЄЕС', 'EU, Euratom': 'ЄС, Євратом', 'EC, Euratom': 'ЄС, Євратом', 'EEC, Euratom': 'ЄЕС, Євратом', 'CFSP': 'СЗБП', 'JHA': 'ЮВС', 'Euratom': 'Євратом', 'ECSC': 'ЄСВС'}
_INSHI_AKTY = {'TEU': ('ДЄС', 'ДЄС'), 'TFEU': ('ДФЄС', 'ДФЄС'), 'EC': ('Договору про заснування Європейського Співтовариства',) * 2,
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
    # літера одразу після статті — «пункт «c» статті 2» (Article 2(c)); «підпункт» — лише всередині нумерованого пункту
    imen = lambda g, n=1: ('пункт' if g[0].isdigit() or len(gr) == 1 else 'підпункт') + ('и' if n > 1 else '')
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

# ---------- торговельні марки у ключових словах ----------
_KRAINY_PR = {'Austrian': 'австрійськ', 'Benelux': 'Бенілюксу', 'British': 'британськ', 'Bulgarian': 'болгарськ', 'Croatian': 'хорватськ', 'Cypriot': 'кіпрськ', 'Czech': 'чеськ',
              'Danish': 'данськ', 'Dutch': 'нідерландськ', 'Estonian': 'естонськ', 'Finnish': 'фінськ', 'French': 'французьк', 'German': 'німецьк', 'Greek': 'грецьк',
              'Hungarian': 'угорськ', 'Irish': 'ірландськ', 'Italian': 'італійськ', 'Latvian': 'латвійськ', 'Lithuanian': 'литовськ', 'Polish': 'польськ',
              'Portuguese': 'португальськ', 'Romanian': 'румунськ', 'Slovak': 'словацьк', 'Slovenian': 'словенськ', 'Spanish': 'іспанськ', 'Swedish': 'шведськ',
              'national': 'національн', 'international': 'міжнародн', 'collective': 'колективн', 'certification': 'сертифікаційн'}
_VYDY_M = {'word': 'словесн', 'figurative': 'зображувальн', 'three-dimensional': 'тривимірн', '3D': 'тривимірн', 'position': 'позиційн', 'verbale': 'словесн', 'figurative_fr': 'зображувальн',
           'tridimensionnelle': 'тривимірн', 'nationale': 'національн', 'internationale': 'міжнародн'}
_ZAK = {'n': ('а', 'і'), 'r': ('ої', 'их'), 'z': ('у', 'і')}
_MARKA = {'n': ('торговельна марка', 'торговельні марки'), 'r': ('торговельної марки', 'торговельних марок'), 'z': ('торговельну марку', 'торговельні марки')}
_NE_IMIA = re.compile(r"(?:representing|consisting|composed|contain\w+|compris\w+|on|of|in|for|by|to|with|without|which|that|belonging|and|or|not|registered|applied|relied|proprietor\w*|applications?|"
                      r"having|as|law|marks?|claim\w*|filed|at|is|being|status|use|shape|cover\w+|cited|before|after|against|has|from|the|a|an|including|depicting|allegedly|showing|registrations?|infringement|protection|system|"
                      r"identical|invoked|whose|made|du|de|des|représentant|constituée?|consistant|enregistrée|en|dans|par|à|et|ayant|contenant|non|composée|as an?|also)(?=\s|$)")


def _marka(krai, vyd, mn, vidm, ranisha=False):
    """«EU», «word», множина?, відмінок → «словесна торговельна марка ЄС»."""
    k = _ZAK[vidm][mn]
    pr, chyia = [], ''
    if ranisha:
        pr.append('раніш' + k)
    ch = re.split(r' and |, ', krai) if krai else []
    ost = []
    for x in ch:
        if x in ('EU', 'European Union'):
            ost.append('ЄС')
        elif x in ('Community',):
            ost.append('Співтовариства')
        elif x == 'Benelux':
            ost.append('Бенілюксу')
        elif x in _KRAINY_PR:
            ost.append(_KRAINY_PR[x] + k)
        else:
            return None
    if len(ost) > 1:
        chyia = f" ({' і '.join(ost)})"
    elif ost and ost[0][0].isupper():
        chyia = ' ' + ost[0]
    elif ost:
        pr.append(ost[0])
    if vyd:
        v = [_VYDY_M[x] + k for x in re.split(r' and ', vyd)]
        pr.append(' та '.join(v))
    return ' '.join(pr + [_MARKA[vidm][mn]]) + chyia


_KR = r"(?:(?:EU|European Union|Community|" + '|'.join(sorted(_KRAINY_PR)) + r")(?:(?:, | and )(?:EU|European Union|Community|" + '|'.join(sorted(_KRAINY_PR)) + r"))*)"
_VD = r"(?:(?:word|figurative|three-dimensional|3D|position)(?: and (?:word|figurative|three-dimensional))?)"
_MARKA_EN = re.compile(r"(?P<z>[Aa]pplications? for (?P<reie>registration of )?(?:the |an? )?|(?P<mizh>[Ii]nternational registrations? of )(?:the |an? )?)?(?P<ran>[Ee]arlier )?"
                       r"(?:(?P<kr>" + _KR + r") )?(?:(?P<vd>" + _VD + r") )?(?:(?P<kr2>" + _KR + r") )?(?P<tr>trade )?mark(?P<mn>s)? (?P<im>\S.*)$")
_MARKA_FR = re.compile(r"(?P<z>Demande (?:d'enregistrement (?:de la |d'une )|de ))?(?P<m>[Mm]arque)(?P<mn>s)? (?P<ch>(?:(?:de l'Union européenne|de l'Union|communautaire|nationale|internationale|verbale|figurative|tridimensionnelle|antérieure|Benelux)s? )+)(?P<im>\S.*)$")


def marka_ua(t):
    """«Application for the EU word mark X», «Earlier national figurative mark Y» → українською; описи («representing …») — None."""
    t = t.strip()
    m = re.match(r'(.+?) and (earlier .+ marks? .+)$', t)
    if m:
        a, b = marka_ua(m.group(1)), marka_ua('E' + m.group(2)[1:])
        return f'{a} і {b[:1].lower() + b[1:]}' if a and b else None
    m = _MARKA_EN.match(t[:1].lower() + t[1:] if re.match(r'(?:Word|Figurative|National|International(?! registration)|Three|Position|Collective|Trade)', t) else t)
    if m:
        im, mn, typ, kr = m.group('im'), 1 if m.group('mn') else 0, m.group('vd'), m.group('kr') or m.group('kr2')
        if (m.group('kr') and m.group('kr2')) or _NE_IMIA.match(im) or len(im) > 80 or re.search(r'\bmarks?\b| – ', im):
            return None
        if not typ and not re.match(r'[A-Z0-9\u00c0-\u00de]', im) or not (typ or kr or m.group('ran')):
            return None
        vidm = 'r' if m.group('reie') or m.group('mizh') else 'z' if m.group('z') else 'n'
        u = _marka(kr, typ, mn, vidm, bool(m.group('ran')))
        if not u:
            return None
        poch = 'Міжнародна реєстрація ' if m.group('mizh') else 'Заявка на ' + ('реєстрацію ' if m.group('reie') else '') if m.group('z') else ''
        if mn:
            im = re.sub(r',? and ', ' і ', im)
        u = poch + u + ' ' + im
        return u[:1].upper() + u[1:]
    m = _MARKA_FR.match(t.replace('\u2019', "'"))
    if m:
        im, mn, ch = m.group('im'), 1 if m.group('mn') else 0, m.group('ch')
        vyd = [x for x in ('word', 'figurative', 'three-dimensional') if {'word': 'verbale', 'figurative': 'figurative', 'three-dimensional': 'tridimensionnelle'}[x] in ch]
        if not vyd or _NE_IMIA.match(im) or len(im) > 80 or re.search(r'\bmarques?\b| – ', im):
            return None
        kr = 'EU' if "l'Union" in ch else 'Community' if 'communautaire' in ch else 'national' if 'nationale' in ch.replace('internationale', '') else 'international' if 'internationale' in ch else 'Benelux' if 'Benelux' in ch else None
        z = m.group('z')
        u = _marka(kr, ' and '.join(vyd), mn, 'r' if z and 'enreg' in z else 'z' if z else 'n', 'antérieure' in ch)
        if mn:
            im = im.replace(' et ', ' і ')
        u = ('Заявка на ' + ('реєстрацію ' if 'enreg' in z else '') if z else '') + u + ' ' + im
        return u[:1].upper() + u[1:]
    return None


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


_SKLADENI = sorted((k for k in STORONY if ' and ' in k or ' et ' in k), key=len, reverse=True)


def _bik(x, v, en=False):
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
    out, zakhyst = '', {}
    for k in _SKLADENI if ' and ' in x or ' et ' in x else ():          # установа з «and», «et» чи комою в назві — одна сторона (1.4.5)
        for m in list(re.finditer(r'(?<!\w)' + re.escape(k) + r'(?!\w)', x.replace('\u2019', "'"), re.I))[::-1]:
            zakhyst[f'\x01{len(zakhyst)}\x02'] = k
            x = x[:m.start()] + f'\x01{len(zakhyst) - 1}\x02' + x[m.end():]
    chastyny = re.split(r'( and | et |, )', x)
    ch = [chastyny[0]]                       # назви з «and» усередині («Council of … and …») зібрати не потрібно — їх знайдено вище
    zv = []
    for i in range(1, len(chastyny), 2):
        zv.append(chastyny[i]); ch.append(chastyny[i + 1])
    ch = [zakhyst.get(_bez_artyklia(y), y) for y in ch]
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
                elif z == ' et ' and not zn(a1) and not zn(y1) and (en or re.match(r"(?:d['\u2019]|(?:de|des|du|la|le|les) )", y1)):
                    out += z                # «et» усередині французької назви («Ministre de l'Économie et des Finances»; 1.4.5)
                elif zn(a1) or zn(y1) or korotke(a1) or korotke(y1) or re.search(_FORMA + '$', a1) or (' ' in a1 and not _NE_OSOBA.match(y1)):
                    out += ' та '
                else:
                    out += z
        out += u
    return out + inshi


# «and» усередині однієї назви і «v» — прийменник чи скорочення «v. o. s.» — не ділять сторін (1.5.1)
_NEDILYMI = re.compile(r"(?<=Her Majesty's Revenue) and (?=Customs)|(?<=His Majesty's Revenue) and (?=Customs)|(?<=Minister for Justice) and (?=Equality)|(?<=Agriculture Food) and (?=the Marine)|"
                       r"(?<=for Foreign) and (?=Commonwealth)|(?<=for Refugees) and (?=Stateless)|(?<=Commerce for Import) and (?=Export of)|(?<=Export of Machinery) and (?=Electronic Products)|"
                       r"(?<=Alliance of Conservatives) and (?=Reformists)|(?<=Bank for Development) and (?=Foreign Economic)|(?<=Security Services) and (?=Occupational Safety)|(?<=European Lotto) and (?=Betting Ltd)")
_V_SEREDYNI = re.compile(r' v (?=(?:stečaju|Praze|rastezh|grad )|Ministerstvo na transporta \(RUO\))|(?<= Sofia) v (?=Glavna direktsia)|(?<=/MRR/) v (?=TD\b)|(?<=Inspektor) v (?=Inspektorata)')


def _zakhystyty(n):
    n = re.sub(r"\b(H(?:er|is) Majesty)\u2019s", r"\1's", n)
    n = _V_SEREDYNI.sub(' v\x04', _NEDILYMI.sub(' and\x04', n))
    return re.sub(r'\bv\. ?o\. ?s\.', lambda m: m.group(0).replace(' ', '\x04'), n)


def _rozkryty(t):
    """Повернути захищені пробіли; «formerly», «anciennement», «en liquidation» — українською."""
    t = t.replace('\x04', ' ')
    t = re.sub(r', initially ', ', спочатку ', re.sub(r', (?:formerly|anciennement) ', ', раніше ', t))
    return re.sub(r',? (?:en|in) liquidation\b', ' у стані ліквідації', t)


def nazva_ua(n, nazvy=None):
    return _rozkryty(_nazva(n, nazvy))


def _nazva(n, nazvy=None):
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
    n = _zakhystyty(n)
    ch = re.split(r' (?:v|v\.|contre) ', n)
    en = not re.search(r' contre ', n)       # в англійській назві сторони ділить «and», а «et» — частина французької назви
    if len(ch) == 2:
        return lapky(_bik(ch[0], 0, en) + ' проти ' + _bik(ch[1], 1, en))
    if len(ch) == 1:
        return lapky(_bik(n, 0))
    out = [ch[0]]                            # об'єднані справи «A v B and C v D»: «A проти B та C проти D», якщо місце поділу однозначне (1.4.5)
    for c in ch[1:-1]:
        y = re.split(r' and (?!Others\b)', c)
        if len(y) != 2:
            break
        out += y
    else:
        out.append(ch[-1])
        return lapky(' та '.join(_bik(out[i], 0, en) + ' проти ' + _bik(out[i + 1], 1, en) for i in range(0, len(out), 2)))
    return lapky(' проти '.join(re.sub(r',? and Others\b', ' та інші', c) for c in ch))


# ---------- суми ----------
_VALIUTA = r'(?:євро|(?:польськ|чеськ|датськ|шведськ|норвезьк|угорськ|болгарськ|румунськ|хорватськ|швейцарськ|американськ|естонськ)\w+|фунт\w*|долар\w*|крон\w*|злот\w*|форинт\w*|франк\w*|марок)\b'
_SUMA = re.compile(r'(?<![\d.,/])(?<!\d[ \u00a0])(\d{4,})(,\d+)?(?=[ \u00a0]' + _VALIUTA + ')')


def sumy(t):
    """Один запис сум: «2165000 євро» → «2 165 000 євро», «79 653, 89 євро» → «79 653,89 євро» (1.5.0)."""
    if not t:
        return t
    t = re.sub(r'(\d), (\d{2})(?=[ \u00a0]' + _VALIUTA + ')', r'\1,\2', t)
    return _SUMA.sub(lambda m: f'{int(m.group(1)):,}'.replace(',', ' ') + (m.group(2) or ''), t)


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
        return self.slova.get(f) or posylannia_ua(f) or marka_ua(f)

    def slova_odynytsi(self, w):
        """[(фрагмент або пара сусідніх, що є в словнику, переклад або None)…] — пара уточнює багатозначний фрагмент."""
        fr, out = frahmenty(w), []
        while fr:
            para = ' \u2013 '.join(fr[:2]) if len(fr) > 1 else None
            n = 2 if para in self.slova else 1
            out.append((para, self.slova[para]) if n == 2 else (fr[0], self.slovo_ua(fr[0])))
            fr = fr[n:]
        return out

    def slova_ua(self, w):
        u = [x for _, x in self.slova_odynytsi(w)]
        if not u or None in u:
            return ''
        s = ' \u2013 '.join(u)
        return s[:1].upper() + s[1:] + '.'

    def punkt_ua(self, p):
        u = self.punkty.get(p)
        if not u:
            u = shablon(p)
            if u and re.search(r', (?:including|y compris)\b', u):      # правило не розібрало застереження — потрібен переклад у пам'яті (1.8.2)
                u = None
        u = sumy(u)
        u = u and re.sub(r', (?:formerly|anciennement) ([^,]+?) (?=нес(?:е|уть)\b)', r', раніше \1, ', u)       # (1.5.1)
        u = u and re.sub(r'\((?:formerly|anciennement) ([^()]*)\)', lambda m: '(раніше ' + re.sub(r' (?:and|et) ', ' і ', m[1]) + ')', u)
        u = u and re.sub(r'(?<=[^\W\d_]) \u2011 (?=[^\W\d_])', '-', u)       # «Baden ‑ Württemberg» — розірваний дефіс CELLAR (1.8.1)
        u = u and re.sub(r'(?<=\d )(км|м|см|мм) 2(?![\d]|[.,]\d)', '\\1\u00b2', u)       # «0,5 км 2» — верхній індекс, утрачений у CELLAR (1.8.1)
        if u and '\u00ab' not in u:
            u = re.sub('\u201c([^\u201c\u201d\u00ab\u00bb]+)\u201d(?!\\w)', '\u00ab\\1\u00bb', u)       # “VEB.RF” → «VEB.RF»; усередині «…» лапки “…” лишаються (1.5.1)
        u = u and re.sub('\u00ab[ \u00a0\u202f]+|[ \u00a0\u202f]+\u00bb', lambda m: m[0].strip(' \u00a0\u202f'), u)       # « Lukoil » → «Lukoil» (1.7.1)
        return u and re.sub(r"\u2018([^\u2018\u2019'\u00bb]+)['\u2019](?!\w)", '\u00ab\\1\u00bb', u)       # лапки в назвах компаній: ‘Azot’ → «Azot»

    def rezoliutyvna_ua(self, r):
        a, pp = punkty(r)
        v = vstup_ua(a)
        u = [(n, self.punkt_ua(p)) for n, p in pp]
        if v is None or not u or any(x is None for _, x in u):
            return ''
        # «Le recours est rejeté 2) …» — в оригіналі без крапки (1.8.2)
        u = [(n, x + '.' if i + 1 < len(u) and x.endswith('відхилити') else x) for i, (n, x) in enumerate(u)]
        return ' '.join(([v] if v else []) + [(f'{n}. ' if n else '') + x for n, x in u])

    def nazva(self, n):
        return nazva_ua(n, self.nazvy)


# ---------- перевірка перекладів ----------
def _chysla(t):
    return collections.Counter(re.findall(r'\d+', re.sub(r'(?<=\d)[ \u00a0\u202f](?=\d{3}\b)', '', re.sub(r'\b1er\b', '1', t))))


def _daty(t, mis):
    return collections.Counter((d.replace('1er', '1'), mis.index(m) % 12, y) for d, m, y in re.findall(r'(\d{1,2}|1er) (' + '|'.join(mis) + r') (\d{4})', t))


_NOMER = r'\d+[a-z]*'
_TA = r'(?:, | і | та | або |, а також |–)'
_DALI = rf'(?:{_TA}(?:підпункт\w* (?:«[a-z]»(?:, | і | та |–)?)+ )?(?:пункт\w* )?{_NOMER})*'          # «… 1 і підпункт «a» пункту 3 статті …»
_RIAD = rf'(?:{_NOMER}(?:\([a-z]+\))?{_TA})*'
# «Article 6(1)(c)» і «article 6, paragraphe 1, sous c)»; з переліку («Article 6(1) and (3)») — перший пункт; «7 bis» не береться
_POSYLANNIA = (re.compile(rf'\bArticle ({_NOMER})\(({_NOMER})\)(?:\(([a-z])\))?'),
               re.compile(rf"\barticle ({_NOMER}), paragraphe ({_NOMER})(?! (?:bis|ter|quater)\b)(?:, sous ([a-z])\))?"))


def posylannia(o, u):
    """Посилання оригіналу на пункт статті, яких у перекладі немає: ['6(1)(c)'] — переставлені чи загублені номери."""
    nema, o = [], re.sub(r'\b1 ?er\b', '1', o)
    for st, pu, lit in sorted({m for r in _POSYLANNIA for m in r.findall(o)}):
        zraz = (rf'\bпункт\w* {_RIAD}{pu}\b{_DALI}'
                rf' (?:її |його |цієї |цієї самої |цього )?(?:статті|статей) {_RIAD}{st}\b')
        for m in re.finditer(zraz, u, re.I):
            if not lit or re.search(rf'«{lit}»|\({lit}\)|«[a-z]»–«[a-z]»', u[max(0, m.start() - 90):m.start() + 1]):
                break
        else:
            nema.append(f'{st}({pu})' + (f'({lit})' if lit else ''))
    return nema


def perevirka(o, u, typ):
    """Зауваження до перекладу: числа, дати, посилання на статті, номери справ, ECLI, напрям висновку, довжина, російські літери."""
    o = re.sub(r'\bnot, (?:however|as such|in themselves|in itself),? preclude', 'not preclude', o).replace('nothing precludes', 'nothing prevents')
    o = re.sub(r'\b1 er\b', '1er', o)         # «1 er octobre» — верхній індекс, відірваний у джерелі
    o = re.sub(r'(?<=\d)°(?=[a-zéû]{3})', ' ', o)     # «8°novembre 2019» — збій пробілу в джерелі
    z = []
    if _chysla(o) != _chysla(u):
        z.append(f'числа: {dict(_chysla(o) - _chysla(u))} / {dict(_chysla(u) - _chysla(o))}')
    if _daty(o, _EN + _FR) != _daty(u, _MIS):
        z.append('дати')
    if posylannia(o, u):
        z.append('посилання на статті: ' + ', '.join(posylannia(o, u)))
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
    # «(ii)» третього рівня українською — «підпункт «ii» »: на 11 знаків довше; лише верхня межа
    trety = 11 * len(re.findall(r'\((?:[a-z]{1,2}|\d+)\)\([ivx]+\)', o))
    if len(o) > 120 and not (0.6 < len(u) / len(o) and len(u) < 1.5 * len(o) + trety):
        z.append(f'довжина {len(u) / len(o):.2f}')
    return z


_PIDPYS = re.compile(r"\s*\[Signatures?\]\s*$")
_PISLIA_NOMERA = re.compile(r"\d\s+(?:P|R|RENV|REV|PPU)\.(?=\s)|\b(?:dépens|costs)(?=\s)")


def _bez_zalyshkiv(t):
    """Прізвища суддів після номера справи «T-502/24 R.» чи «C-272/23 P.» (крапка належить і номеру, і реченню) або після «dépens» / «costs»
    без крапки, а також «[Signature]» (1.8.2). Відрізається лише кінець із самих власних назв, щонайменше двох."""
    t = _PIDPYS.sub('', t or '')
    if not t or t[-1] in ".;:)»”\"":
        return t
    m = None
    for m in _PISLIA_NOMERA.finditer(t):
        pass
    if m:
        imena = [w for w in t[m.end():].split() if w not in cjeu._CHASTKY]
        if len(imena) >= 2 and all(w[0].isupper() and not w.isupper() and re.fullmatch(r"[\w'’‑‐-]+", w) and not re.search(r'\d', w) for w in imena):
            return t[:m.end()]
    return t


def rezoliutyvna(r, dopovidach=''):
    return _bez_zalyshkiv(cjeu.bez_pidpysiv(bez_oholoshennia(r), dopovidach))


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
        x['u'] = sumy(x['u'])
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
VIDKRYTI = set('@Aaml @Aavt @Abzp @Acrp @Adub @Aeaw @Aepr @Apsd1 @Apsd2 @Arem @Aret @Arux @Astrok @Aucp @Avde @U119 @U145 @U208 @U269 '
               '@B833 @Bpovp @Brest @Bshlu @Btre @Bvykr'.split())


def komy(t, mk):
    """Зайва кома між назвою акта («… про спільну систему податку на додану вартість») і продовженням речення."""
    for k, _, u in mk:
        if k not in VIDKRYTI and u in t:
            # «Поняття «…», що міститься в … Директиви …, слід» — кома закриває зворот після назви поняття, а не стоїть після назви акта
            t = re.sub(r'(^Поняття «[^»]+», [^,]*)?' + re.escape(u) + r', (?=(?:слід тлумачити|і|й|та|[ув] поєднанні|[ув] світлі|не застосову\w+|зі змінами)\b)',
                       lambda m: m[0] if m[1] else u + ' ', t)
    return t


def bez_komy():
    """Вираз: назва акта з незакритим зворотом, після якої бракує коми («… які незаконно перебувають на території слід тлумачити»; 1.4.5)."""
    if not _BEZ_KOMY:
        n = sorted((u for k, _, u in makrosy() if k in VIDKRYTI), key=len, reverse=True)
        _BEZ_KOMY.append(re.compile('(' + '|'.join(map(re.escape, n)) + r')(?= (?:і )?(?:слід тлумачити|[ув] поєднанні|[ув] світлі)\b)'))
    return _BEZ_KOMY[0]


_BEZ_KOMY = []


def skorochennia(teka=TEKA):
    """Постійні скорочення зворотів: {'EUR': 'Відомства … (EUIPO)'} — у перекладі порції пишуть $EUR."""
    f = os.path.join(teka, 'skorochennia.tsv')
    if not os.path.exists(f):
        return {}
    with open(f, encoding='utf-8') as h:
        return {k.lstrip('$'): v for k, v in (x.rstrip('\n').split('\t') for x in h if x.strip() and x[0] != '#')}


def rozkryty(riadky, postiini=None):
    """Рядки перекладу порції → [(номер, текст)]: вилучає означення «=X|зворот» і розкриває $X (довші назви — першими)."""
    d, teksty = dict(skorochennia() if postiini is None else postiini), []
    vlasni = set()
    for r in riadky:
        r = r.rstrip('\n')
        if r.startswith('='):
            k, _, v = r[1:].partition('|')
            if not re.fullmatch(r'[A-Z][A-Z0-9]*', k) or not v.strip() or k in vlasni:
                raise SystemExit(f'хибне чи повторне означення скорочення: {r[:60]}')
            vlasni.add(k)
            d[k] = v.strip()
        elif r.strip():
            n, _, t = r.partition('|')
            teksty.append((int(n), t.strip()))
    zraz = re.compile(r'\$(' + '|'.join(sorted(d, key=len, reverse=True)) + ')') if d else None
    vyhid = []
    for n, t in teksty:
        for _ in range(4):                       # означення може містити інше скорочення
            if zraz:
                t = zraz.sub(lambda m: d[m.group(1)], t)
        m = re.search(r'\$[A-Z]\w*', t)
        if m:
            raise SystemExit(f'невідоме скорочення {m.group(0)} у рядку {n}')
        vyhid.append((n, t))
    return vyhid


def rozhornuty(t, mk, bez_zaivykh=True):
    """bez_zaivykh=False — ком після назв актів не чіпати (виправлення суцільної вичитки, з 1.4.5)."""
    t = t.replace('СТТ', 'слід тлумачити так, що')
    for k, _, u in sorted(mk, key=lambda m: -len(m[0])):
        t = t.replace(k, u)
    if re.search(r'@[A-Z]\w', t):
        raise SystemExit(f"невідомий макрос: {t[t.index('@'):][:30]}")
    t = re.sub(r'\b((?:Європейського Парламенту і )?Ради|Комісії) \1(?= )', r'\1', t)      # «Директиви Ради @Apdv»: установа вже є в макросі (1.4.2)
    return komy(t, mk) if bez_zaivykh else t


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
        for n, t in rozkryty(f):
            ua[n] = sumy(rozhornuty(t, mk, getattr(a, 'komy', True)))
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


# ---------- звірка латинських назв (1.6.0) ----------
_LAT = r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]"
_LAT_SLOVO = _LAT + r"(?:" + _LAT + r"|[.'\u2019\u2011-])*"
_LAT_RIAD = re.compile(r'(?<!\w)' + _LAT_SLOVO + r'(?:(?: | [&+\u2013-] )' + _LAT_SLOVO + ')*')
_VEL = r"[A-Z\u00c0-\u00de\u0100-\u017f][\w.'\u2019\u2011-]*"
_OSOBA = re.compile(r'\b(?:Mr|Ms|Mrs|M\.|Mme|Mlle)\s+(' + _VEL + r'(?:\s+(?:(?:de|del|della|der|den|van|von|di|da|dos|el|al|la|le|du|i|y|bin|ben)\s+)*' + _VEL + ')*)')
_KOMPANIIA = re.compile(r'((?!Orders |Declares |Dismisses |Annuls |Case |Cases |Court )' + _VEL + ',? (?:' + _FORMA + r'))(?!\w|\.\d|-)')
# загальне слово само по собі після «і» — уривок назви («… Manufacturers і Distributors»), а не окрема сторона
_ZAHALNE = (r'(?:Associations?|Federations?|Manufacturers?|Manufacturing|Industr(?:y|ies)|Producers?|Production|Distribut(?:ors?|ion)|Trad(?:e|ers?|ing)|Import(?:s|ers?)?|Export(?:s|ers?)?|'
            r'Employers?|Development|Research|Services?|Management|Technolog(?:y|ies)|Food|Health|Environment|Energy|Transport|Commerce|Science|Culture|Sons|Consult(?:ing|ants?)|Engineering|'
            r'Marketing|Systems|Solutions|Entertainment|Sports?|Space|Security|Justice|Settlements?|Communications?|Investments?|Fils|Industrie|Sciences?|Betting)')
_NEZAVERSHENE = r'(?:Corporate|Commercial|Industrial|Financial|Economic|Legal|Public|Social|Technical|Scientific|Gaming|Import|Export|Defence|Research|of|for|de|du|des|di|für)'
_PODIL = re.compile('(?<![\\w.-])(?:(' + _NEZAVERSHENE + ') (?:і|та|й) (' + _LAT_SLOVO + ')|(' + _LAT_SLOVO + ') (?:і|та|й) (' + _ZAHALNE + r'))(?![\w.])')


def _zvesty_nazvu(t):
    """Назва для порівняння: без лапок, регістру і різниці між дефісом, тире та пробілом."""
    t = re.sub(r"(?<!\w)([LlDd])['\u2019](?=[\w\u2018\u201c\u00ab])", r'\1 ', t)   # «L’Associazione», «d’“assistant des hôpitaux”»: артикль — окремо
    t = re.sub(r"(?<=\w)['\u2019]s(?!\w)", ' ', t)                  # «Sberbank Europe AG’s»
    t = re.sub('[\u2018\u2019\u201a\u201c-\u201e\u00ab\u00bb"\'`\u00b4]', '', t)
    return re.sub(r'[\s\u2010-\u2014-]+', ' ', t).lower()


_LATYNKA = {}


def latynka_vyniatky(teka=TEKA):
    """Латинські вислови, яких в оригіналі дослівно немає, але вони правильні (latynka.txt)."""
    if teka not in _LATYNKA:
        f = os.path.join(teka, 'latynka.txt')
        _LATYNKA[teka] = set()
        if os.path.exists(f):
            with open(f, encoding='utf-8') as h:
                _LATYNKA[teka] = {_zvesty_nazvu(x.strip()).strip(' -.') for x in h if x.strip() and x[0] != '#'}
    return _LATYNKA[teka]


_SKOROCH = set()                # «EUIPO», «Fusion for Energy» — латинські назви й скорочення, які додають правила


def nazvy_zauvazhennia(o, u, vyniatky=None):
    """Латинські назви: чи є кожна в перекладі дослівно, чи не змінено, не поділено на «і» і чи лишилася крапка скорочення."""
    if not _SKOROCH:
        for v in STORONY.values():
            for y in v[:2]:
                _SKOROCH.update([_zvesty_nazvu(x.group(0)).strip(' .') for x in _LAT_RIAD.finditer(y)] + [_zvesty_nazvu(x) for x in re.findall(r'\b[A-Za-z][A-Za-z-]{2,}\b', y)])
    vyn, zo, zu, z = latynka_vyniatky() if vyniatky is None else vyniatky, _zvesty_nazvu(o), _zvesty_nazvu(u), []
    for m in _LAT_RIAD.finditer(u):
        x = _zvesty_nazvu(m.group(0)).strip(' -.')
        if sum(c.isalpha() for c in x) > 3 and x not in vyn and x not in _SKOROCH and not re.search(r'(?<![^\W\d_])' + re.escape(x) + r'(?![^\W\d_])', zo):
            z.append(f'назви «{m.group(0).strip()}» немає в оригіналі')
    for v in (_OSOBA, _KOMPANIIA):
        for m in v.finditer(o):
            x = re.sub(r"['\u2019]s$", '', m.group(1))
            y = _zvesty_nazvu(x).strip(' .')
            if y not in zu and y not in vyn:
                z.append(f'назву «{x}» пропущено чи змінено')
    for m in _PODIL.finditer(u):
        a, b = m.group(1) or m.group(3), m.group(2) or m.group(4)
        if re.search(r'\b' + re.escape(_zvesty_nazvu(a)) + r'\W+(?:and|et|und|&) ' + re.escape(_zvesty_nazvu(b)) + r'\b', zo) and _zvesty_nazvu(m.group(0)) not in vyn:
            z.append(f'поділено назву «{m.group(0)}»')
    m = re.search(r'(?:\b(?:Inc|Corp|Co|Ltd|ltd)|& C)\.;$', o)
    if m and u.endswith(m.group(0).replace('.;', ';')):
        z.append('крапка скорочення')
    return z


# «… зі змінами, внесеними Регламентом № 1791/2006 слід тлумачити» — після номера змінювального акта зворот має закрити кома (1.6.2);
# не помилка: далі назва самого акта («… від 27 липня 2006 року про …»), ще один акт («і Директивою …») чи дужка
_ZMINY = re.compile(r'\bвнесени(?:ми|м) (?:(?! про )[^,;:()«»]|\([А-ЯІЇЄҐ, ]+\)){0,140}?(?:№ ?\d+(?:/\d+)*|\b\d{2,4}/\d+)(?:/[А-ЯІЇЄҐ]+)?'
                    r'(?: від \d{1,2} [а-яіїєґ]+ \d{4} року)? (?!(?:про|щодо|і|й|та|або|чи|а|від|до|Ради|Комісії|Європейського)\b)[а-яіїєґ]')


def zauvazhennia(o, u, term):
    """Зауваження до оформлення й термінів перекладу (числа й напрям висновку звіряє perevirka)."""
    z = []
    r, ro = u.count('«') - u.count('»'), sum(o.count(x) for x in '\u2018\u201c') - len(re.findall(r'[\u2019\u201d](?!\w)', o))      # апостроф («d’origine») — не лапка
    if r and r * ro <= 0 and not _LAPKY_VYNIATKY.search(u):     # ланцюжок розрізано посеред назви в лапках — у перекладі так само
        z.append('лапки')
    if re.search(r'  | [,;]|,,', u):
        z.append('пробіли')
    m = re.search(r'\b([^\W\d]{3,}) \1\b', u)
    if m and m.group(0) not in o:                 # «Baden Baden» — так і в оригіналі
        z.append('повтор слова')
    if sumy(u) != u:
        z.append('запис суми')
    if re.search(r'статт[юі] 47 статті|@[A-Z]|\$[A-Z]|\bСТТ\b|\bMBI\b', u):
        z.append('макрос')
    if bez_komy().search(u):
        z.append('кома після назви акта')
    if _ZMINY.search(u):
        z.append('кома після «внесеними …»')
    if re.search(r'[а-яіїєґ][a-z]|[a-z][а-яіїєґ]', u, re.I):
        z.append('мішані абетки')
    z += [f'термін «{m.group(0)}» — потрібно «{tak}»' for ro, ne, tak in term if ro.search(o) for m in [ne.search(u)] if m]
    return z + nazvy_zauvazhennia(o, u)


def riznobii(pary):
    """Різні переклади оригіналів, що відрізняються лише артиклем, регістром чи розділовими знаками."""
    d = {}
    for o, u in pary:
        k = re.sub(r'\W+', ' ', re.sub(r'\b(?:the|a|an)\b', '', o.lower())).strip()
        d.setdefault(k, set()).add(u.rstrip(';.').strip().lower())
    return {k: sorted(v) for k, v in d.items() if len(v) > 1}


# ---------- одна назва акта — один переклад (1.7.0) ----------
_AKT_NAZVA_EN = re.compile(r'(?<![\d/])(\d+/\d+)(?:/[A-Z]+)? of (\d{1,2}) (' + '|'.join(_EN) + r') (\d{4}),? (?=(?:on|concerning|regarding|relating|dealing|[a-z]+ing)\b)')
_AKT_NAZVA_UA = re.compile(r'(?<![\d/])(\d+/\d+)(?:/[А-ЯІЇЄҐ]+)? від (\d{1,2}) (' + '|'.join(_MIS) + r') (\d{4}) року,? (?=[а-яіїєґ])')
_KIN_NAZVY_EN = re.compile(r",? (?:must|shall|cannot|does|do|has|have|should|read|taken|is|are|was|were|as (?:last |subsequently )?(?:amended|corrected|rectified|adapted|implemented|"
                           r"interpreted|applied|supplemented|extended|modified|regards the)|in (?:conjunction|combination|particular|the (?:light|version)|its|so far)|together|by which|"
                           r"to which|which|where|if|before)\b|[;:]| \((?!(?:EU|EC|EEC|CFSP|Euratom)\b)|\.(?= |$)|$")
_KIN_NAZVY_UA = re.compile(r",? (?:слід|зокрема|[ув] (?:їх )?(?:поєднанн|світл|редакц|частин|версі|аспект)|із? змін|зі змін|не (?:застосов|перешкодж|допуска|викон)|з урахув)|"
                           r"[;:]| \((?!(?:ЄС|ЄЕС|СЗБП|Євратом)\b)|\.(?= |$)|$")
_PISLIA_NAZVY = re.compile(r"(?:і|та|й|або|чи|а також|якщо|за умови|що|як\w+|є|[А-ЯІЇЄҐ])\b|«")      # назва могла скінчитися, далі — інший зміст
_SLOVO_NAZVY = re.compile(r"\w+(?:['\u2019/.\u2011-]\w+)*")
_TOTOZHNI = {'та': 'і', 'й': 'і', 'із': 'з', 'зі': 'з', 'в': 'у'}


def akty_vyniatky(teka=TEKA):
    f = os.path.join(teka, 'akty.txt')
    if not os.path.exists(f):
        return set()
    with open(f, encoding='utf-8') as h:
        return {x.strip() for x in h if x.strip() and x[0] != '#'}


def nazvy_aktiv(pary, vyniatky=None):
    """[(номер акта, один переклад назви, інший)…] — той самий акт (номер і дата) з тією самою назвою в оригіналі названо по-різному.

    Порівнюються слова (без розділових знаків; «і / та / й», «з / із / зі», «у / в» — те саме) до першої розбіжності. Різні продовження
    речення після назви розбіжністю не вважаються, тож відмінність у самому кінці назви може лишитися непоміченою. Французькі назви не порівнюються.
    """
    hrupy, vyniatky = {}, akty_vyniatky() if vyniatky is None else vyniatky
    for o, u in pary:
        en = {}
        for m in _AKT_NAZVA_EN.finditer(o):
            t = o[m.end():]
            en.setdefault((m[1], int(m[2]), _EN.index(m[3]), m[4]), t[:_KIN_NAZVY_EN.search(t).start()])
        for m in _AKT_NAZVA_UA.finditer(u) if en else ():
            k = (m[1], int(m[2]), _MIS.index(m[3]), m[4])
            if k in en and m[1] not in vyniatky:
                t = u[m.end():]
                hrupy.setdefault(k, {}).setdefault(t[:_KIN_NAZVY_UA.search(t).start()], _SLOVO_NAZVY.findall(en.pop(k).lower()))
    out = []
    for k, nazvy in hrupy.items():
        vydy = []
        for u, e in nazvy.items():
            s = [(_TOTOZHNI.get(m[0].lower(), m[0].lower()).replace('\u2019', "'"), m.start()) for m in _SLOVO_NAZVY.finditer(u)]
            for s2, u2, e2 in vydy:
                ne = next((i for i, (a, b) in enumerate(zip(e, e2)) if a != b), min(len(e), len(e2)))     # спільний початок назв в оригіналі
                n = next((i for i, (a, b) in enumerate(zip(s, s2)) if a[0] != b[0]), None)
                if ne < 3 or n is None or (ne < min(len(e), len(e2)) and n >= 0.48 * ne):
                    continue
                dali = u[s[n][1]:], u2[s2[n][1]:]
                mizh = (u[s[n - 1][1]:s[n][1]] + u2[s2[n - 1][1]:s2[n][1]]) if n else ''
                if n >= 0.4 * ne and (',' in mizh or any(_PISLIA_NAZVY.match(x) for x in dali)):
                    continue
                out.append((k[0], u2, u))
                break
            else:
                vydy.append((s, u, e))
    return out


def ustanovy_pravyl():
    """[(назва в оригіналі, українська назва)…] зі словника сторін — також у родовому відмінку."""
    return [(k, v) for k, z in STORONY.items() for v in z[:2]]


def z_pravyl(p, meta, z='2020'):
    """{(оригінал, переклад)} — одиниці, перекладені правилами, а не пам'яттю (з 1.5.0)."""
    out = {}
    for _, _, _, w, r, _ in rishennia(meta, z):
        for o, u in [(x, p.punkt_ua(x)) for _, x in punkty(r)[1] if x not in p.punkty] + [(x, u) for x, u in p.slova_odynytsi(w) if x not in p.slova]:
            if u:
                out[o] = u
    return list(out.items())


def _slovnyk_uk():
    try:
        import pymorphy3
        return pymorphy3.MorphAnalyzer(lang='uk')
    except (ImportError, ValueError):            # бібліотеки чи українського словника немає
        return None


def pravopys_vyniatky(teka=TEKA):
    f = os.path.join(teka, 'pravopys.txt')
    if not os.path.exists(f):
        return set()
    with open(f, encoding='utf-8') as h:
        return {x.strip() for x in h if x.strip() and x[0] != '#'}


def nevidomi_slova(teksty, vyniatky):
    """{слово: приклад} — українські слова від 4 літер, яких немає ні в словнику pymorphy3, ні в pravopys.txt; None — словника немає."""
    m = _slovnyk_uk()
    if m is None:
        return None
    pershi = {}
    for t in teksty:
        for x in re.findall(r"[А-ЯІЇЄҐа-яіїєґ][А-ЯІЇЄҐа-яіїєґ'\u2019]*", t):
            x = x.lower().replace('\u2019', "'").strip("'")
            if len(x) > 3:
                pershi.setdefault(x, t)
    return {x: t for x, t in sorted(pershi.items()) if x not in vyniatky and not m.word_is_known(x) and not m.word_is_known(x.replace("'", '\u2019'))}


# ---------- узгодження прикметника чи «цей» з іменником (1.8.0) ----------
_VKAZ = set('цей ця це ці цього цьому цим цієї цій цю цією цих цими тієї тією'.split())
_VKAZ_SAMI = {'це', 'цього', 'цьому', 'цим'}                 # після прийменника — часто самостійні: «для цього інформація …»
_PRYIM = set('для при в у від до внаслідок щодо із з зі на за про без після через крім попри проти під над перед між'.split())
_SPOL = {'і', 'та', 'й', 'чи', 'або'}
_PORIADKOVI = re.compile(r'(?:перш|друг|трет|четверт|п.ят|шост|сьом|восьм|дев.ят|десят)\w+$')          # «абзац другий пункту 1»
# прикметники, що керують давальним («тотожний марці»), і присудки в орудному («визнати недійсним договір»), іменник «керуючий»
_Z_DAVALNYM = re.compile(r"(?:властив|притаманн|рівнозначн|рівноцінн|рівн|тотожн|належн|еквівалентн|н?е?пропорційн|доступн|відом|подібн)\w+$")
_PRYSUDOK = re.compile(r'(?:не)?(?:дійсн|чинн|прийнятн|законн|складн|можлив|правомірн|обов.язков|справедлив|потрібн)(?:им|ою|ими)$|керуюч')


def uzhodzhennia_vyniatky(teka=TEKA):
    f = os.path.join(teka, 'uzhodzhennia.txt')
    if not os.path.exists(f):
        return set()
    with open(f, encoding='utf-8') as h:
        return {x.strip() for x in h if x.strip() and x[0] != '#'}


def neuzhodzheni(teksty, vyniatky):
    """{'цього довідки': приклад} — сусідні прикметник або «цей» та іменник, які не збігаються ні за одним розбором (рід, число, відмінок);
    None — словника немає. Не бачить дієприкметника з керованим словом («наданий прокуратурою»), орудного присудка («визнати нечинним»)
    і слів, між якими стоїть щось іще."""
    m = _slovnyk_uk()
    if m is None:
        return None
    rozbir = functools.lru_cache(None)(lambda w: [x.tag for x in m.parse(w)])

    def razom(x, y):
        if x.case and y.case and x.case != y.case or ('plur' in x) != ('plur' in y):         # у словнику подекуди немає відмінка — не помилка
            return False
        return 'plur' in x or not x.gender or not y.gender or x.gender == y.gender

    @functools.lru_cache(None)
    def pohana(a, b):
        ta, vkaz = rozbir(a), a in _VKAZ
        if not vkaz and not all(x.POS == 'ADJF' for x in ta) or not vkaz and all(x.case == 'ablt' for x in ta):
            return False
        for ch in filter(None, b.split('-')):                              # «держави-члена», «інтернет-платформу»: досить узгодження з однією частиною
            tb = rozbir(ch)
            if not all(y.POS == 'NOUN' for y in tb) or any(razom(x, y) for x in ta for y in tb):
                return False
            if not vkaz and any('pssv' in x for x in ta) and any(y.case in ('ablt', 'datv', 'gent') for y in tb):
                return False
            if _PORIADKOVI.match(a) and any(y.case == 'gent' for y in tb):
                return False
            if _Z_DAVALNYM.match(a) and any(y.case == 'datv' for y in tb) or not vkaz and _PRYSUDOK.match(a):
                return False
        return True

    out = {}
    for t in teksty:
        slova = [(x[0].lower().replace('\u2019', "'"), x.start(), x.end()) for x in re.finditer(r"[А-ЯІЇЄҐа-яіїєґ'\u2019-]+", t)]
        for i in range(1, len(slova)):
            (a, s1, e1), (b, s2, e2) = slova[i - 1], slova[i]
            if t[e1:s2] not in (' ', '\u00a0') or len(b) < 4 or t[s2:e2].isupper():
                continue
            pop = slova[i - 2][0] if i > 1 and t[slova[i - 2][2]:s1] == ' ' else ''
            if a in _VKAZ_SAMI and pop in _PRYIM or a not in _VKAZ and pop in _SPOL:        # «на світовому і європейському рівнях»
                continue
            if f'{a} {b}' not in vyniatky and pohana(a, b):
                out.setdefault(f'{a} {b}', t)
    return dict(sorted(out.items()))


def urivok(slovo, t, n=40):
    i = t.lower().replace('\u2019', "'").find(slovo)
    return t[max(0, i - n):i + len(slovo) + n]


def cmd_perevirka(a):
    p, term, n = Pamiat(), terminy(), 0
    pary, meta = list(p.slova.items()) + list(p.punkty.items()), getattr(a, 'meta', None)
    pravyla = ustanovy_pravyl() + (z_pravyl(p, meta) if meta else [])
    for o, u in pary + pravyla:
        z = zauvazhennia(o, u, term)
        if z:
            n += 1
            print(f"[{'; '.join(z)}] {o[:90]} → {u[:140]}")
    for k, a1, a2 in nazvy_aktiv(pary + pravyla):
        n += 1
        i = next((i for i, (x, y) in enumerate(zip(a1, a2)) if x != y), min(len(a1), len(a2)))
        print(f'[назва акта {k} — різні переклади: звести (portsii.py zvedennia) або прийняти (pereklad.py akty --pryiniaty {k})] '
              f'…{a1[max(0, i - 40):i + 60]}… / …{a2[max(0, i - 40):i + 60]}…')
    nevid = nevidomi_slova([u for _, u in pary + pravyla], pravopys_vyniatky())
    for x, t in (nevid or {}).items():
        n += 1
        print(f'[правопис: «{x}» — виправити або, якщо слово правильне, pereklad.py pravopys --pryiniaty {x}] …{urivok(x, t)}…')
    for x, t in (neuzhodzheni([u for _, u in pary + pravyla], uzhodzhennia_vyniatky()) or {}).items():
        n += 1
        print(f'[узгодження: «{x}» — виправити або, якщо правильно, pereklad.py uzhodzhennia --pryiniaty "{x}"] …{urivok(x, t)}…')
    r = riznobii(pary)
    if a.riznobii:
        for k, v in r.items():
            print(f'різні переклади: {k[:80]} → ' + ' | '.join(x[:120] for x in v))
    print(f"записів {len(pary)}, з правил {len(pravyla)}{'' if meta else ' (лише установи: без --meta)'}, термінів {len(term)}, "
          f"зауважень {n}, різних перекладів {len(r)}{'; правопис не перевірено — немає pymorphy3 чи словника uk' if nevid is None else ''}")
    return 1 if n else 0


def cmd_pravopys(a):
    """Прийняти перевірені очима слова до винятків pravopys.txt."""
    v = pravopys_vyniatky() | {x.strip().lower() for x in a.pryiniaty.split(',') if x.strip()}
    with open(os.path.join(TEKA, 'pravopys.txt'), 'w', encoding='utf-8') as f:
        f.writelines(x + '\n' for x in sorted(v))
    print(f'винятків правопису: {len(v)}')


def cmd_uzhodzhennia(a):
    """Прийняти перевірені очима пари слів до винятків uzhodzhennia.txt."""
    v = uzhodzhennia_vyniatky() | {x.strip().lower() for x in a.pryiniaty.split('|') if x.strip()}
    with open(os.path.join(TEKA, 'uzhodzhennia.txt'), 'w', encoding='utf-8') as h:
        h.write('# сусідні слова, які словник вважає неузгодженими, — перевірено очима\n' + ''.join(x + '\n' for x in sorted(v)))
    print(f'винятків узгодження: {len(v)}')


def cmd_latynka(a):
    """Прийняти перевірені очима латинські вислови до винятків latynka.txt."""
    f = os.path.join(TEKA, 'latynka.txt')
    v = set()
    if os.path.exists(f):
        with open(f, encoding='utf-8') as h:
            v = {x.strip() for x in h if x.strip() and x[0] != '#'}
    v |= {x.strip() for x in a.pryiniaty.split('|') if x.strip()}
    with open(f, 'w', encoding='utf-8') as h:
        h.write('# латинські вислови перекладу, яких немає в оригіналі дослівно, — перевірено очима\n' + ''.join(x + '\n' for x in sorted(v)))
    print(f'винятків латинки: {len(v)}')


def cmd_akty(a):
    """Прийняти перевірені очима номери актів, назву яких правильно перекладено по-різному, до винятків akty.txt."""
    v = akty_vyniatky() | {x.strip() for x in a.pryiniaty.split(',') if x.strip()}
    with open(os.path.join(TEKA, 'akty.txt'), 'w', encoding='utf-8') as h:
        h.write('# номери актів, назву яких правильно перекладено по-різному, — перевірено очима\n' + ''.join(x + '\n' for x in sorted(v)))
    print(f'винятків назв актів: {len(v)}')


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
    x.add_argument('--meta', help='cellar-meta.sqlite — перевірити й усе, що перекладають правила')
    x = sp.add_parser('latynka')
    x.add_argument('--pryiniaty', required=True, help='правильні латинські вислови, яких немає в оригіналі, через |')
    x = sp.add_parser('akty')
    x.add_argument('--pryiniaty', required=True, help='номери актів через кому, напр. 2003/88')
    x = sp.add_parser('uzhodzhennia')
    x.add_argument('--pryiniaty', required=True, help='правильні пари слів, які словник вважає неузгодженими, через |')
    x = sp.add_parser('pravopys')
    x.add_argument('--pryiniaty', required=True, help='правильні слова, яких немає в словнику, через кому')
    a = ap.parse_args()
    sys.exit({'stan': cmd_stan, 'cherha': cmd_cherha, 'dodaty': cmd_dodaty, 'portsiia': cmd_portsiia, 'zlyty': cmd_zlyty,
              'perevirka': cmd_perevirka, 'pravopys': cmd_pravopys, 'uzhodzhennia': cmd_uzhodzhennia, 'latynka': cmd_latynka, 'akty': cmd_akty}[a.k](a))


if __name__ == '__main__':
    main()
