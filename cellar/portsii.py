#!/usr/bin/env python3
"""Порції українського перекладу вкладки «Практика Суду ЄС» (Judex): підготовка, зведення з перевіркою, вибіркова звірка, коміт;
облік суцільної вичитки (з 1.1.0).

Автор: В'ячеслав Плескач

Обгортка над cellar/pereklad.py для чатів: робочі файли порції — у теці --robota (поза репозиторієм), у репозиторії
змінюється лише cellar/pamiat_perekladu/.

  python3 -I cellar/portsii.py pidhotuvaty 78 --meta cellar-meta.sqlite --robota ../robota [--rishen 50]
        спершу рішення зі значенням для України 1 і 3, коли таких без перекладу немає — решта, найцитованіші першими;
        p78.jsonl — одиниці, p78_1.txt, p78_2.txt… — частини до 28 КБ (довший вивід у чаті обрізається)
  python3 -I cellar/portsii.py zvesty 78 --robota ../robota [--popry 5,17]
        переклад — p78_ua.txt або p78_ua_1.txt, p78_ua_2.txt… (рядки «N|переклад»); додає в пам'ять, показує, чого бракує,
        і перевіряє всю пам'ять (pereklad.py perevirka); код 0 — порцію зведено повністю
  python3 -I cellar/portsii.py zvirka 78 --robota ../robota [--skilky 4]
        оригінал і переклад кількох одиниць порції для звірки змісту очима: найдовший пункт і випадкові (вибірка стала для номера)
  python3 -I cellar/portsii.py komit 78 --meta cellar-meta.sqlite --robota ../robota
        лише повністю зведену порцію: перевірка пам'яті, усі тести, автор комітів, локальний коміт (push не робить)

Суцільна вичитка (одиниця — фрагмент ключових слів чи пункт резолютивної частини, також перекладений правилами):
  python3 -I cellar/portsii.py vychytka 1 --meta cellar-meta.sqlite --robota ../robota [--kb 80]
        невичитані одиниці рішень: спершу значення 1 і 3, далі решта, найцитованіші першими; v1.jsonl — одиниці,
        v1_1.txt, v1_2.txt… — «N w|оригінал» і рядок «  = переклад» (назви актів, однакові з макросом в обох мовах, згорнуто)
  python3 -I cellar/portsii.py vychytka 5 --vybirka 300 --meta cellar-meta.sqlite --robota ../robota
        вибіркова вичитка решти (без значення 1 і 3): 300 випадкових невичитаних одиниць, вибір визначає номер частини; скільки
        з них виправлено, vychytano записує у vybirka.tsv, а lyshylosia показує частку з межами 95 %;
        --hrupa 13 — вибірка зі значення 1 і 3; --typ r чи --typ w — лише пункти чи лише фрагменти (також для частин підряд)
        --dzherelo pravyla — лише одиниці, складені правилами, стисло: одиниці одного шаблону (різні лише назвами, датами, номерами) —
        перша повністю, решта підстановками «N: …», нетипові — повністю; --dzherelo pamiat — решта (з 1.5.0)
  python3 -I cellar/portsii.py vychytano 1 --meta cellar-meta.sqlite --robota ../robota [--krim 5,17] [--popry 9]
        виправлення — v1_ua.txt: «N|новий переклад» або «N:старе=>нове» (старе трапляється в перекладі рівно раз; рядків з
        тим самим N може бути кілька); решту одиниць частини, крім --krim, позначає вичитаними і показує, скільки лишилося
  python3 -I cellar/portsii.py lyshylosia --meta cellar-meta.sqlite
  python3 -I cellar/portsii.py komit 1 --vychytka --meta cellar-meta.sqlite --robota ../robota
  python3 -I cellar/portsii.py tsykl 1 --dali 2 --typ r --meta cellar-meta.sqlite --robota ../robota [--pravyla z.tsv --opys "Переклад: …" [--terminy t.tsv]]
        увесь цикл однією командою (з 1.5.0): внести виправлення частини 1, перевірка, тести, коміт → зведення різнобою окремим комітом
        разом із новими рядками terminy.tsv (не пройшло перевірку чи тести — відкочується лише зведення) → видати частину 2 з тими
        самими --typ, --dzherelo, --kb. Запускати на передньому плані; після збою — та сама команда: зроблений коміт частини пропускається
Зведення різнобою в усій пам'яті (з 1.4.0):
  python3 -I cellar/portsii.py zvedennia pravyla.tsv --meta cellar-meta.sqlite [--tykho] [--zapysaty [--opys "Переклад: …"]]
        правила — рядки «вираз оригіналу<TAB>вираз перекладу<TAB>заміна» (регулярні вирази; у заміні \\1 — група, {п} — буква «п» того
        самого регістру, що й перша буква знайденого); без --zapysaty лише показує заміни; зміна, після якої з'являється нове
        зауваження (числа, номери актів, напрям висновку, довжина), не вноситься; позначки вичитаного переходять на новий текст;
        --opys — ще й перевірка, тести і локальний коміт. Видану, але не внесену частину вичитки після цього видати знову (--zanovo)
Позначка (pamiat_perekladu/vychytano.txt) — хеш оригіналу разом із перекладом: зміниться те чи інше — одиниця знову невичитана.
"""
import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import random
import re
import sqlite3
import subprocess
import sys

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KORIN, 'cellar'))
import pereklad  # noqa: E402

VERSIIA = '1.5.0'
MEZHA = 28000
AVTOR = "В'ячеслав Плескач"
PAMIAT = 'cellar/pamiat_perekladu'
HRUPY = {'13': 'значення 1 і 3', 'reshta': 'решта'}          # групи вибіркової вичитки


def shliakh(a, kinets):
    return os.path.join(a.robota, f'p{a.nomer}{kinets}')


def podilyty(tekst, mezha=MEZHA):
    """Частини за цілими рядками, кожна не більша за mezha байтів (довший рядок — окремою частиною)."""
    ch, rozmir = [[]], 0
    for r in tekst.splitlines(keepends=True):
        n = len(r.encode())
        if ch[-1] and rozmir + n > mezha:
            ch.append([])
            rozmir = 0
        ch[-1].append(r)
        rozmir += n
    return [''.join(x) for x in ch if x]


def odynytsi(fajl):
    with open(fajl, encoding='utf-8') as f:
        return [json.loads(x) for x in f]


def bez_perekladu(od, pam):
    """Номери одиниць порції, яких немає в пам'яті (зокрема не доданих через зауваження)."""
    return [i for i, x in enumerate(od, 1) if x['o'] not in (pam.slova if x['t'] == 'w' else pam.punkty)]


def vybirka(od, nomer, skilky):
    """Найдовший пункт резолютивної частини і випадкові одиниці; для того самого номера порції — ті самі."""
    if not od:
        return []
    naid = max(range(len(od)), key=lambda i: (od[i]['t'] == 'r', len(od[i]['o'])))
    reshta = [i for i in range(len(od)) if i != naid]
    return [i + 1 for i in [naid] + sorted(random.Random(nomer).sample(reshta, min(max(skilky - 1, 0), len(reshta))))]


def ye_povnyi(pam, w, r):
    return bool((not w or pam.slova_ua(w)) and (not r or pam.rezoliutyvna_ua(r)))


def cmd_pidhotuvaty(a):
    if os.path.exists(shliakh(a, '.jsonl')) and not a.zanovo:
        raise SystemExit(f"порцію {a.nomer} вже підготовлено ({shliakh(a, '.jsonl')}); повторити — --zanovo")
    os.makedirs(a.robota, exist_ok=True)
    for zn in ({'1', '3'}, None):
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            pereklad.cmd_portsiia(argparse.Namespace(meta=a.meta, z=a.z, znachennia=zn, rishen=a.rishen, vyhid=shliakh(a, '.jsonl')))
        if odynytsi(shliakh(a, '.jsonl')):
            break
    t = b.getvalue()
    with open(shliakh(a, '.celex'), 'w', encoding='utf-8') as f:
        f.writelines(x + '\n' for x in re.findall(r'^## (\S+) \(', t, re.M))
    fajly = []
    for i, ch in enumerate(podilyty(t), 1):
        fajly.append(shliakh(a, f'_{i}.txt'))
        with open(fajly[-1], 'w', encoding='utf-8') as f:
            f.write(ch)
    print(t.split('\n', 1)[0] + (' (значення 1 і 3)' if zn else ' (решта)'))
    print(f"порція {a.nomer}: одиниць {len(odynytsi(shliakh(a, '.jsonl')))}, частини: {', '.join(fajly)}")
    return 0


def cmd_zvesty(a):
    z = re.compile(rf'p{a.nomer}_ua(?:_(\d+))?\.txt')
    fajly = sorted((f for f in os.listdir(a.robota) if z.fullmatch(f)), key=lambda f: int(z.fullmatch(f).group(1) or 0))
    if not fajly:
        raise SystemExit(f'немає файлів p{a.nomer}_ua*.txt у {a.robota}')
    riadky = []
    for f in fajly:
        with open(os.path.join(a.robota, f), encoding='utf-8') as h:
            riadky += [x.rstrip('\n') + '\n' for x in h]
    nomery = [x.split('|')[0] for x in riadky if re.match(r'\d+\|', x)]
    dvichi = sorted({n for n in nomery if nomery.count(n) > 1}, key=int)
    if dvichi:
        raise SystemExit('двічі перекладено: ' + ', '.join(dvichi))
    with open(shliakh(a, '_zvedeno.txt'), 'w', encoding='utf-8') as f:
        f.writelines(riadky)
    pereklad.cmd_zlyty(argparse.Namespace(portsiia=shliakh(a, '.jsonl'), pereklad=shliakh(a, '_zvedeno.txt'), popry=a.popry))
    nema = bez_perekladu(odynytsi(shliakh(a, '.jsonl')), pereklad.Pamiat())
    print(f"порція {a.nomer}: {'зведено повністю' if not nema else 'не в пам’яті: ' + ', '.join(map(str, nema))}")
    return 1 if pereklad.cmd_perevirka(argparse.Namespace(riznobii=False)) or nema else 0


def cmd_zvirka(a):
    od, pam = odynytsi(shliakh(a, '.jsonl')), pereklad.Pamiat()
    for i in vybirka(od, a.nomer, a.skilky):
        x = od[i - 1]
        print(f"{i}{x['t']} {x['o']}\n  → {(pam.slova if x['t'] == 'w' else pam.punkty).get(x['o'], 'НЕМАЄ В ПАМ’ЯТІ')}\n")
    return 0


# ---------- суцільна вичитка ----------
def khesh(t, o, u):
    return hashlib.sha256(f'{t}\t{o}\t{u}'.encode()).hexdigest()[:16]


def _fajl_vychytano(pam):
    return os.path.join(pam.teka, 'vychytano.txt')


def vychytani(pam):
    f = _fajl_vychytano(pam)
    if not os.path.exists(f):
        return set()
    with open(f, encoding='ascii') as h:
        return {x.strip() for x in h if x.strip()}


def zapysaty_vychytano(pam, v):
    with open(_fajl_vychytano(pam), 'w', encoding='ascii') as h:
        h.writelines(x + '\n' for x in sorted(v))


def ua_odynytsi(pam, t, o):
    return pam.slovo_ua(o) if t == 'w' else pam.punkt_ua(o)


def za_rishenniamy(pam, meta, z='2020'):
    """[(чи значення 1 або 3, celex, назва, [(t, o, u)…])] — спершу значення 1 і 3, у групі — найцитованіші; лише перекладені одиниці."""
    c = sqlite3.connect(meta)
    cyt = dict(c.execute('SELECT na, COUNT(DISTINCT z) FROM posylannia GROUP BY na'))
    c.close()
    r13 = {x[0] for x in pereklad.rishennia(meta, z, {'1', '3'})}
    out = []
    for celex, _, n, w, r, _ in pereklad.rishennia(meta, z):
        od = [('w', x) for x in dict.fromkeys(o for o, _ in pam.slova_odynytsi(w))] + [('r', x) for _, x in pereklad.punkty(r)[1]]
        od = [(t, o, u) for t, o in od for u in [ua_odynytsi(pam, t, o)] if u]
        if od:
            out.append((celex in r13, celex, n, od))
    return sorted(out, key=lambda x: (not x[0], -cyt.get(x[1], 0), x[1]))


def zalyshok(pam, meta, z='2020'):
    """{група: Counter} — усього і невичитано: одиниць, рішень, знаків перекладу."""
    v, s, vzhe = vychytani(pam), {True: {}, False: {}}, {}
    for hr, _, _, od in za_rishenniamy(pam, meta, z):
        d = s[hr]
        def dod(k, n=1):
            d[k] = d.get(k, 0) + n
        nevych = False
        for x in od:
            h = khesh(*x)
            nevych |= h not in v
            if h in vzhe:
                continue
            vzhe[h] = 1
            dod('одиниць')
            if h not in v:
                dod('невичитано')
                dod('невичитано ' + x[0])
                dod('знаків', len(x[2]))
        dod('рішень')
        dod('рішень невичитано', int(nevych))
    return s


def _fajl_vybirky(pam):
    return os.path.join(pam.teka, 'vybirka.tsv')


def vybirky(pam):
    """{номер частини: {'w': (одиниць, виправлено), 'r': (…)}} — підсумки вибіркової вичитки решти."""
    f = _fajl_vybirky(pam)
    if not os.path.exists(f):
        return {}
    with open(f, encoding='utf-8') as h:
        r = [(x.rstrip('\n').split('\t') + ['решта'])[:6] for x in h if x.strip() and x[0] != '#']
    r = [([int(y) for y in x[:5]], x[5]) for x in r]             # до 1.3.0 групи не записували: вибірка була лише з решти
    return {n: {'w': (a, b), 'r': (c, d), 'hrupa': hr} for (n, a, b, c, d), hr in r}


def zapysaty_vybirku(pam, nomer, od, zmineni, hrupa):
    v = vybirky(pam)
    v[nomer] = {t: (sum(x['t'] == t for x in od), sum(od[i - 1]['t'] == t for i in zmineni)) for t in 'wr'}
    v[nomer]['hrupa'] = hrupa
    with open(_fajl_vybirky(pam), 'w', encoding='utf-8') as h:
        h.write('# частина\tфрагментів ключових слів\tвиправлено\tпунктів резолютивної частини\tвиправлено\tгрупа\n')
        h.writelines('\t'.join(map(str, (n, *v[n]['w'], *v[n]['r'], v[n]['hrupa']))) + '\n' for n in sorted(v))


def mezhi(k, n):
    """Межі 95 % для частки k з n (Вілсон), у відсотках."""
    p, z = k / n, 1.96
    c, d = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - d) / (1 + z * z / n) * 100), (c + d) / (1 + z * z / n) * 100


def pokazaty_vybirky(pam):
    usi = vybirky(pam).values()
    for hr, t, nazva in ((hr, t, nazva) for hr in HRUPY.values() for t, nazva in (('w', 'фрагменти ключових слів'), ('r', 'пункти резолютивних частин'))):
        v = [x for x in usi if x['hrupa'] == hr]
        n, k = sum(x[t][0] for x in v), sum(x[t][1] for x in v)
        if n:
            a, b = mezhi(k, n)
            print(f'вибірка, {hr}, {nazva}: виправлено {k} з {n} — {k / n * 100:.1f} % (межі 95 %: {a:.1f}–{b:.1f} %)')


def pokazaty_zalyshok(pam, meta, z='2020'):
    s = zalyshok(pam, meta, z)
    for hr, nazva in ((True, 'значення 1 і 3'), (False, 'решта')):
        d = s[hr]
        print(f"вичитка, {nazva}: лишилося {d.get('невичитано', 0)} з {d.get('одиниць', 0)} одиниць ({d.get('знаків', 0)} знаків), "
              f"рішень — {d.get('рішень невичитано', 0)} з {d.get('рішень', 0)}; пунктів — {d.get('невичитано r', 0)}, фрагментів — {d.get('невичитано w', 0)}")
    pokazaty_vybirky(pam)


def zhornuty_paru(o, u, mk):
    """Назва акта, перекладена точно за макросом, — тим самим макросом в обох мовах; інша — повністю."""
    for k, e, ua in mk:
        if e in o and o.count(e) == u.count(ua):
            o, u = o.replace(e, k), u.replace(ua, k)
    return o, u


_DATA = re.compile(r'\b\d{1,2} (?:[A-Z][a-zûé]+|[a-zûé]+|[а-яіїєґ]+) (?:19|20)\d\d(?: року)?')
_NOMER = re.compile(r'\b[A-Z]{1,2}[-\u2010\u2011]\d+/\d\d(?: [A-Z][A-Z()]*)*|\b\d[\d/.]*(?: \d{3})*\b')
_LATYNA = re.compile(r'[^\sА-Яа-яІЇЄҐіїєґ§]+(?: [^\sА-Яа-яІЇЄҐіїєґ§]+)*')     # в українському перекладі латиницею — лише назви й скорочення
_RADY_UA = 'перш друг трет четверт п.ят шост сьом восьм дев.ят десят велик'.split()


def vyhliad(o, u):
    """(шаблон пари, підстановки) — дати, номери, латинські назви, дослівно спільні для обох мов, і номер апеляційної ради замінено
    позначками §1, §2… за порядком в оригіналі, тож переставлені сторони чи номери дають інший шаблон; крапку й «;» у кінці,
    однакові в обох мовах, відкинуто. Переклади правил з однаковим шаблоном відрізняються лише підстановками: досить прочитати один."""
    def nomer(x):                     # тимчасова позначка — символ приватної ділянки Юнікоду
        znaky.append(x)
        return chr(0xE000 + len(znaky) - 1)
    znaky = []
    o, u = (x.replace('\u2019', "'").strip() for x in (o, u))
    if o[-1:] in ('.', ';') and o[-1:] == u[-1:]:
        o, u = o[:-1].rstrip(), u[:-1].rstrip()
    daty = [m[0] for m in _DATA.finditer(o)]
    if len(daty) == len(_DATA.findall(u)):                                      # дати записано по-різному — за порядком; збіг звіряє perevirka
        for d in daty:
            z = nomer(d)
            o, u = _DATA.sub(z, o, count=1), _DATA.sub(z, u, count=1)
    spilni = {m[0].strip(' ,;:"«»()') for m in _LATYNA.finditer(u)}
    spilni = {x for x in spilni if re.search(r'[^\W\d_]', x) and x != 'EUIPO'}
    for v in (spilni, {m[0] for m in _NOMER.finditer(o)}):
        for n in sorted(v, key=lambda x: (-len(x), x)):
            r = re.compile(r'(?<!\w)' + re.escape(n) + r'(?!\w)')
            if r.search(o) and r.search(u):
                z = nomer(n)
                o, u = r.sub(z, o), r.sub(z, u)
    a = re.search(r'\b(\w+)(?= Board of Appeal| [Cc]hambre de recours)', o)
    b = re.search(r'\w+(?:\'\w+)?(?= апеляційної ради)', u)
    k = pereklad._PORIADK.get(a[1]) if a and b else None
    if k is not None and re.match(_RADY_UA[k], b[0].lower()):
        z = nomer(a[1])
        o, u = o[:a.start()] + z + o[a.end():], u[:b.start()] + z + u[b.end():]
    pid = {}
    for m in re.finditer('[\ue000-\uf8ff]', o):
        pid.setdefault(m[0], len(pid) + 1)
    o, u = (re.sub('[\ue000-\uf8ff]', lambda m: f'§{pid[m[0]]}' if m[0] in pid else m[0], x) for x in (o, u))
    return (o, u), [znaky[ord(z) - 0xE000] for z in pid]


def stysnuty(od, mk, mezha=2):
    """Рядки одиниць, перекладених правилами: спершу групи від mezha одиниць одного шаблону (перша — повністю, решта — підстановками),
    потім нетипові — повністю."""
    hrupy, out = {}, []
    for i, x in enumerate(od, 1):
        sh, pid = vyhliad(x['o'], x['u'])
        hrupy.setdefault((x['t'], *sh), []).append((i, x, pid))
    vsi = sorted(hrupy.values(), key=lambda g: (len(g) < mezha, -len(g) if len(g) >= mezha else 0, g[0][0]))
    for g in vsi:
        povni = g[:1] if len(g) >= mezha else g
        if len(g) >= mezha:
            out.append(f'## шаблон, одиниць {len(g)}\n')
        elif out and not any(x.startswith('## нетипові') for x in out) or not out:
            out.append('## нетипові\n')
        for i, x, _ in povni:
            o, u = zhornuty_paru(x['o'], x['u'], mk)
            out.append(f"{i}{x['t']}|{o}\n  = {u}\n")
        out += [f"  {i}: {'; '.join(pid) or 'без підстановок'}\n" for i, _, pid in g[len(povni):]]
    return out, sum(len(g) >= mezha for g in vsi)


def cmd_vychytka(a):
    f = os.path.join(a.robota, f'v{a.nomer}.jsonl')
    if os.path.exists(f) and not a.zanovo:
        raise SystemExit(f'частину {a.nomer} вже видано ({f}); повторити — --zanovo')
    os.makedirs(a.robota, exist_ok=True)
    pam, mk = pereklad.Pamiat(), pereklad.makrosy()
    vzhe, od, t, rozmir = vychytani(pam), [], [], 0
    rishennia = za_rishenniamy(pam, a.meta, a.z)
    if a.vybirka:                     # одиниця, яка є і в рішенні зі значенням 1 чи 3, належить до цієї групи, а не до решти
        a.kb, holovna = float('inf'), a.hrupa == '13'
        holovni = {khesh(*x) for hr, _, _, odr in rishennia if hr for x in odr}
        usi = holovni if holovna else {khesh(*x) for hr, _, _, odr in rishennia if not hr for x in odr} - holovni
        rishennia = [(hr, c, n, odr) for hr, c, n, odr in rishennia if hr == holovna]
    if a.typ:                         # лише пункти резолютивних частин (r) або лише фрагменти ключових слів (w)
        rishennia = [(hr, c, n, [x for x in odr if x[0] == a.typ]) for hr, c, n, odr in rishennia]
    if a.dzherelo:                    # переклад узято з пам'яті чи складено правилами
        z_pam = {'w': pam.slova, 'r': pam.punkty}
        rishennia = [(hr, c, n, [x for x in odr if (x[1] in z_pam[x[0]]) == (a.dzherelo == 'pamiat')]) for hr, c, n, odr in rishennia]
    if a.vybirka:
        ye = sorted({khesh(*x) for _, _, _, odr in rishennia for x in odr} & usi - vzhe)
        vybir = set(random.Random(a.nomer).sample(ye, min(a.vybirka, len(ye))))
        rishennia = [(hr, c, n, [x for x in odr if khesh(*x) in vybir]) for hr, c, n, odr in rishennia]
    for hr, celex, n, odr in rishennia:
        novi = []
        for x in odr:
            h = khesh(*x)
            if h not in vzhe:
                vzhe.add(h)
                novi.append(x)
        if not novi:
            continue
        if od and rozmir >= a.kb * 1000:
            break
        t.append(f"## {celex} [{'1, 3' if hr else 'решта'}] {n[:90]}\n")
        for x in novi:
            od.append(dict(zip('tou', x)))
            o, u = zhornuty_paru(x[1], x[2], mk)
            t.append(f'{len(od)}{x[0]}|{o}\n  = {u}\n')
            rozmir += len(t[-1].encode())
    if not od:
        print('невичитаних одиниць немає')
        return 0
    with open(f, 'w', encoding='utf-8') as h:
        h.writelines(json.dumps(x, ensure_ascii=False) + '\n' for x in od)
    poznachka = os.path.join(a.robota, f'v{a.nomer}.vybirka')
    if a.vybirka:
        with open(poznachka, 'w', encoding='utf-8') as h:
            h.write(HRUPY[a.hrupa])
    elif os.path.exists(poznachka):
        os.remove(poznachka)
    rishen, fajly, prymitka = sum(x.startswith('## ') for x in t), [], ''
    if a.dzherelo == 'pravyla':
        t, k = stysnuty(od, mk)
        prymitka = f', шаблонів {k}'
    for i, ch in enumerate(podilyty(''.join(t)), 1):
        fajly.append(os.path.join(a.robota, f'v{a.nomer}_{i}.txt'))
        with open(fajly[-1], 'w', encoding='utf-8') as h:
            h.write(ch)
    print(f"вичитка {a.nomer}: одиниць {len(od)}, рішень {rishen}{prymitka}, частини: {', '.join(fajly)}")
    return 0


def vypravlennia(riadky, od):
    """Рядки v1_ua.txt → рядки для zlyty: заміни «N:старе=>нове» розгорнуто в повний переклад."""
    out, zaminy = [], {}
    for r in riadky:
        r = r.rstrip('\n')
        m = re.match(r'(\d+):(.+?)=>(.*)$', r)
        if not m:
            if r.strip():
                out.append(r + '\n')
            continue
        n, stare, nove = int(m[1]), m[2], m[3]
        if not 1 <= n <= len(od):
            raise SystemExit(f'одиниці {n} у частині немає')
        u = zaminy.get(n, od[n - 1]['u'])
        if u.count(stare) != 1:
            raise SystemExit(f'{n}: «{stare}» у перекладі трапляється {u.count(stare)} раз(ів), а має — один')
        zaminy[n] = u.replace(stare, nove)
    povni = {int(x.split('|')[0]) for x in out if re.match(r'\d+\|', x)}
    if povni & set(zaminy) or max(povni | {0}) > len(od):
        raise SystemExit('та сама одиниця і повністю, і заміною, або номера немає в частині')
    return out + [f'{n}|{u}\n' for n, u in zaminy.items()], povni | set(zaminy)


def cmd_vychytano(a):
    baza = os.path.join(a.robota, f'v{a.nomer}')
    od, f, zmineni = odynytsi(baza + '.jsonl'), baza + '_ua.txt', set()
    krim = {int(x) for x in a.krim.split(',') if x}
    if os.path.exists(f):
        with open(f, encoding='utf-8') as h:
            riadky, zmineni = vypravlennia(h, od)
        with open(baza + '_zvedeno.txt', 'w', encoding='utf-8') as h:
            h.writelines(riadky)
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            pereklad.cmd_zlyty(argparse.Namespace(portsiia=baza + '.jsonl', pereklad=baza + '_zvedeno.txt', popry=a.popry, komy=False))
        print(b.getvalue().split('; без перекладу')[0])
    pam = pereklad.Pamiat()
    v, inshi = vychytani(pam), []
    for i, x in enumerate(od, 1):
        u = ua_odynytsi(pam, x['t'], x['o'])
        if i in krim:
            continue
        # переклад має бути той, що видано, або виправлений у цій частині; змінений кимось іншим — не вичитаний
        if not u or (u == x['u']) == (i in zmineni):
            inshi.append(i)
        else:
            v.add(khesh(x['t'], x['o'], u))
    zapysaty_vychytano(pam, v)
    if os.path.exists(baza + '.vybirka'):
        with open(baza + '.vybirka', encoding='utf-8') as h:
            zapysaty_vybirku(pam, a.nomer, od, zmineni, h.read().strip() or HRUPY['reshta'])
    print(f"вичитка {a.nomer}: одиниць {len(od)}, виправлено {len(zmineni - set(inshi) - krim)}, без позначки: "
          f"{', '.join(map(str, sorted(krim | set(inshi)))) or 'немає'}")
    pokazaty_zalyshok(pam, a.meta, a.z)
    return 1 if pereklad.cmd_perevirka(argparse.Namespace(riznobii=False, meta=a.meta)) or inshi else 0


def cmd_lyshylosia(a):
    pokazaty_zalyshok(pereklad.Pamiat(), a.meta, a.z)
    return 0


def pravyla_zvedennia(fajl):
    out = []
    with open(fajl, encoding='utf-8') as f:
        for i, r in enumerate(f, 1):
            if not r.strip() or r[0] == '#':
                continue
            p = r.rstrip('\n').split('\t')
            if len(p) != 3 or not p[0] or not p[1]:
                raise SystemExit(f'рядок {i}: має бути «вираз оригіналу<TAB>вираз перекладу<TAB>заміна»')
            try:
                out.append((re.compile(p[0]), re.compile(p[1]), p[2]))
            except re.error as e:
                raise SystemExit(f'рядок {i}: помилка у виразі — {e}')
    if not out:
        raise SystemExit('правил немає')
    return out


def zvesty_tekst(o, u, pravyla, lik=None):
    """Переклад u після всіх правил, чий вираз є в оригіналі o; lik[i] — у скількох записах спрацювало правило i."""
    def zamina(m, tak):
        velyka = m[0][:1].isupper()
        return m.expand(re.sub(r'\{([^\W\d_])\}', lambda b: b[1].upper() if velyka else b[1].lower(), tak))
    for i, (ro, ne, tak) in enumerate(pravyla):
        if ro.search(o):
            n = ne.sub(lambda m: zamina(m, tak), u)
            if n != u:
                u = n
                if lik is not None:
                    lik[i] += 1
    return u


def cmd_zvedennia(a):
    pravyla, pam = pravyla_zvedennia(a.pravyla), pereklad.Pamiat()
    if a.opys and not a.zapysaty:
        raise SystemExit('--opys — лише разом із --zapysaty')
    if a.opys:                        # щоб у коміт зведення не потрапили чужі незакомічені зміни; рядок у terminy.tsv — його частина
        inshi = [x for x in git('status', '--porcelain', '--', PAMIAT).splitlines() if not x.endswith('/terminy.tsv')]
        if inshi:
            raise SystemExit('у пам’яті перекладу вже є незакомічені зміни — спершу закомітити або прибрати їх: ' + '; '.join(inshi))
    lik, zminy, vidmova = [0] * len(pravyla), [], 0
    for t, d in (('w', pam.slova), ('r', pam.punkty)):
        for o, u in d.items():
            n = zvesty_tekst(o, u, pravyla, lik)
            if n == u:
                continue
            z = [x for x in pereklad.perevirka(o, n, t) if x not in pereklad.perevirka(o, u, t)]
            if z:
                vidmova += 1
                print(f"НЕ ЗМІНЕНО [{'; '.join(z)}]: {o[:110]}")
                continue
            zminy.append((t, o, n))
            if not a.tykho:
                i = next((i for i, (x, y) in enumerate(zip(u, n)) if x != y), min(len(u), len(n)))
                print(f'{t}| …{u[max(0, i - 45):i + 70]}…\n → …{n[max(0, i - 45):i + 70]}…')
    for i, n in enumerate(lik):
        print(f"правило {i + 1}: {n}{' — нічого не знайдено' if not n else ''}  {pravyla[i][1].pattern[:70]} → {pravyla[i][2][:60]}")
    if not a.zapysaty:
        print(f'записів змінилося б: {len(zminy)}, відхилено: {vidmova}; нічого не записано (--zapysaty)')
        return 1 if vidmova else 0
    v, stari = vychytani(pam), [ua_odynytsi(pam, t, o) for t, o, _ in zminy]      # позначка — за перекладом, як його бачить вичитка
    for t, o, n in zminy:
        (pam.slova if t == 'w' else pam.punkty)[o] = n
    pereneseno = 0
    for (t, o, _), u in zip(zminy, stari):
        if khesh(t, o, u) in v:
            v.discard(khesh(t, o, u))
            v.add(khesh(t, o, ua_odynytsi(pam, t, o)))
            pereneseno += 1
    pereklad.zapysaty(pam)
    if pereneseno:
        zapysaty_vychytano(pam, v)
    print(f'змінено записів: {len(zminy)}, відхилено: {vidmova}, позначок вичитаного перенесено: {pereneseno}')
    if a.opys:
        pered_komitom(a.meta)
        zakomityty(a.opys)
        return 1 if vidmova else 0
    return 1 if pereklad.cmd_perevirka(argparse.Namespace(riznobii=False, meta=a.meta)) or vidmova else 0


def git(*k):
    return subprocess.run(['git', '-C', KORIN, *k], capture_output=True, text=True, check=True).stdout.strip()


def pered_komitom(meta=None):
    if git('config', 'user.name') != AVTOR:
        raise SystemExit(f'автор комітів — не {AVTOR}: git config user.name')
    if git('diff', '--cached', '--name-only'):
        raise SystemExit('в індексі git уже є інші зміни — спершу закомітити або прибрати їх')
    if pereklad.cmd_perevirka(argparse.Namespace(riznobii=False, meta=meta)):
        raise SystemExit('перевірка пам’яті має зауваження')
    t = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'], cwd=KORIN, capture_output=True, text=True)
    print(t.stderr.strip().splitlines()[-1] if t.stderr.strip() else 'тести: немає виводу')
    if t.returncode:
        print(t.stderr[-3000:])
        raise SystemExit('тести не пройшли — коміт не зроблено')


def zakomityty(opys):
    git('add', '--', PAMIAT)
    if not git('diff', '--cached', '--name-only'):
        raise SystemExit('у пам’яті перекладу немає змін')
    git('commit', '-q', '-m', opys)
    print(git('log', '-1', '--format=%h %an — %s'))


def cmd_komit(a):
    pam = pereklad.Pamiat()
    if a.vychytka:
        pered_komitom(a.meta)
        od, v = odynytsi(os.path.join(a.robota, f'v{a.nomer}.jsonl')), vychytani(pam)
        ua = [ua_odynytsi(pam, x['t'], x['o']) for x in od]
        n = sum(khesh(x['t'], x['o'], u) in v for x, u in zip(od, ua))
        zakomityty(f"Вичитка для Judex: частина {a.nomer} — {n} одиниць, виправлено {sum(x['u'] != u for x, u in zip(od, ua))}")
        pokazaty_zalyshok(pam, a.meta, a.z)
        return 0
    nema = bez_perekladu(odynytsi(shliakh(a, '.jsonl')), pam)
    if nema:
        raise SystemExit(f"порцію {a.nomer} не зведено: бракує {', '.join(map(str, nema))}")
    pered_komitom(a.meta)
    with open(shliakh(a, '.celex'), encoding='utf-8') as f:
        celex = {x.strip() for x in f}
    usi = list(pereklad.rishennia(a.meta, a.z))
    povni = {c for c, _, _, w, r, _ in usi if ye_povnyi(pam, w, r)}
    nepovni = sorted(celex - povni)
    if nepovni:                       # напр. вступна формула, якої не знають правила, — переклад є, але поле не складається
        print('не складаються повністю: ' + ', '.join(nepovni))
    zakomityty(f'Переклад для Judex: порція {a.nomer} — {len(celex & povni)} рішень')
    print(f'усе українською: {len(povni)} з {len(usi)}, лишилося {len(usi) - len(povni)}')
    return 0


def cmd_tsykl(a):
    """Частину N внести й закомітити → звести різнобій (--pravyla, --terminy) окремим комітом → видати частину --dali."""
    novi = []
    if bool(a.pravyla) != bool(a.opys) or a.terminy and not a.pravyla:
        raise SystemExit('--pravyla і --opys — лише разом, --terminy — лише з ними')
    if git('status', '--porcelain', '--', PAMIAT):
        raise SystemExit('у пам’яті перекладу вже є незакомічені зміни — спершу закомітити або прибрати їх')
    if a.pravyla:
        pravyla_zvedennia(a.pravyla)  # помилка у файлі правил — до першої зміни
    if a.terminy:
        with open(a.terminy, encoding='utf-8') as f:
            novi = [r.rstrip('\n') for r in f if r.strip()]
        for r in novi:
            if r[0] != '#' and len(r.split('\t')) != 3:
                raise SystemExit(f'--terminy: має бути «вираз оригіналу<TAB>небажаний варіант<TAB>потрібний»: {r}')
    if a.dali is not None and os.path.exists(os.path.join(a.robota, f'v{a.dali}.jsonl')) and not a.zanovo:
        raise SystemExit(f'частину {a.dali} вже видано; повторити — --zanovo')
    if re.search(rf'^Вичитка для Judex: частина {a.nomer} — ', git('log', '-200', '--format=%s'), re.M):
        print(f'частину {a.nomer} вже закомічено — крок пропущено')
    else:
        if cmd_vychytano(a):
            raise SystemExit(f'частину {a.nomer} внесено із зауваженнями — виправити v{a.nomer}_ua.txt, прибрати внесене '
                             f'(git checkout -- {PAMIAT}) і повторити; коміт не зроблено')
        cmd_komit(argparse.Namespace(**{**vars(a), 'vychytka': True}))
    if a.pravyla:
        try:
            if cmd_zvedennia(argparse.Namespace(pravyla=a.pravyla, zapysaty=True, tykho=a.tykho, opys=None, meta=None)):
                raise SystemExit('зведення має зауваження')
            if novi:
                with open(os.path.join(KORIN, PAMIAT, 'terminy.tsv'), 'r+', encoding='utf-8') as f:
                    ye = f.read()
                    f.write(''.join(r + '\n' for r in novi if r not in ye.splitlines()))
            pered_komitom(a.meta)
            zakomityty(a.opys)
        except BaseException:         # перед зведенням пам'ять збігалася з комітом, тож відкочується лише воно
            git('checkout', '--', PAMIAT)
            print('ЗВЕДЕННЯ ВІДКОЧЕНО: пам’ять — як після останнього коміту; виправити правила й повторити ту саму команду')
            raise
    if a.dali is None:
        return 0
    return cmd_vychytka(argparse.Namespace(**{**vars(a), 'nomer': a.dali}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='k', required=True)
    for k in ('pidhotuvaty', 'zvesty', 'zvirka', 'komit', 'vychytka', 'vychytano', 'lyshylosia', 'tsykl'):
        x = sp.add_parser(k)
        if k != 'lyshylosia':
            x.add_argument('nomer', type=int)
            x.add_argument('--robota', required=True)
        if k not in ('zvesty', 'zvirka'):
            x.add_argument('--meta', required=True)
            x.add_argument('--z', default='2020')
        if k == 'pidhotuvaty':
            x.add_argument('--rishen', type=int, default=50)
        if k in ('pidhotuvaty', 'vychytka', 'tsykl'):
            x.add_argument('--zanovo', action='store_true')
        if k in ('zvesty', 'vychytano', 'tsykl'):
            x.add_argument('--popry', default='', help='номери через кому')
        if k == 'zvirka':
            x.add_argument('--skilky', type=int, default=4)
        if k == 'komit':
            x.add_argument('--vychytka', action='store_true', help='коміт частини вичитки, а не порції перекладу')
        if k in ('vychytka', 'tsykl'):
            x.add_argument('--kb', type=int, default=80, help='обсяг частини, КБ')
            x.add_argument('--vybirka', type=int, default=0, help='стільки випадкових одиниць, а не наступна частина підряд')
            x.add_argument('--hrupa', choices=list(HRUPY), default='reshta', help='звідки вибірка: значення 1 і 3 чи решта')
            x.add_argument('--typ', choices=['r', 'w'], help='лише пункти резолютивних частин (r) чи лише фрагменти ключових слів (w)')
            x.add_argument('--dzherelo', choices=['pamiat', 'pravyla'], help='лише переклади з пам’яті чи лише складені правилами (стислий перелік за шаблонами)')
        if k == 'tsykl':
            x.add_argument('--dali', type=int, help='номер наступної частини')
            x.add_argument('--pravyla', help='файл правил зведення (поза репозиторієм)')
            x.add_argument('--opys', help='опис коміту зведення')
            x.add_argument('--terminy', help='файл рядків, які дописати в terminy.tsv у тому самому коміті')
            x.add_argument('--tykho', action='store_true', help='не показувати кожної заміни зведення')
        if k in ('vychytano', 'tsykl'):
            x.add_argument('--krim', default='', help='номери, які не позначати вичитаними')
    x = sp.add_parser('zvedennia')
    x.add_argument('pravyla', help='файл правил (поза репозиторієм)')
    x.add_argument('--meta', required=True)
    x.add_argument('--zapysaty', action='store_true')
    x.add_argument('--tykho', action='store_true', help='не показувати кожної заміни')
    x.add_argument('--opys', help='опис локального коміту (лише з --zapysaty)')
    a = ap.parse_args()
    sys.exit(globals()[f'cmd_{a.k}'](a))


if __name__ == '__main__':
    main()
