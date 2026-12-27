#!/usr/bin/env python3
"""Порції українського перекладу вкладки «Практика Суду ЄС» (Judex): підготовка, зведення з перевіркою, вибіркова звірка, коміт.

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
"""
import argparse
import contextlib
import io
import json
import os
import random
import re
import subprocess
import sys

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KORIN, 'cellar'))
import pereklad  # noqa: E402

VERSIIA = '1.0.0'
MEZHA = 28000
AVTOR = "В'ячеслав Плескач"
PAMIAT = 'cellar/pamiat_perekladu'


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


def git(*k):
    return subprocess.run(['git', '-C', KORIN, *k], capture_output=True, text=True, check=True).stdout.strip()


def cmd_komit(a):
    pam = pereklad.Pamiat()
    nema = bez_perekladu(odynytsi(shliakh(a, '.jsonl')), pam)
    if nema:
        raise SystemExit(f"порцію {a.nomer} не зведено: бракує {', '.join(map(str, nema))}")
    if git('config', 'user.name') != AVTOR:
        raise SystemExit(f'автор комітів — не {AVTOR}: git config user.name')
    if git('diff', '--cached', '--name-only'):
        raise SystemExit('в індексі git уже є інші зміни — спершу закомітити або прибрати їх')
    if pereklad.cmd_perevirka(argparse.Namespace(riznobii=False)):
        raise SystemExit('перевірка пам’яті має зауваження')
    t = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'], cwd=KORIN, capture_output=True, text=True)
    print(t.stderr.strip().splitlines()[-1] if t.stderr.strip() else 'тести: немає виводу')
    if t.returncode:
        print(t.stderr[-3000:])
        raise SystemExit('тести не пройшли — коміт не зроблено')
    with open(shliakh(a, '.celex'), encoding='utf-8') as f:
        celex = {x.strip() for x in f}
    usi = list(pereklad.rishennia(a.meta, a.z))
    povni = {c for c, _, _, w, r, _ in usi if ye_povnyi(pam, w, r)}
    nepovni = sorted(celex - povni)
    if nepovni:                       # напр. вступна формула, якої не знають правила, — переклад є, але поле не складається
        print('не складаються повністю: ' + ', '.join(nepovni))
    git('add', '--', PAMIAT)
    if not git('diff', '--cached', '--name-only'):
        raise SystemExit('у пам’яті перекладу немає змін')
    git('commit', '-q', '-m', f'Переклад для Judex: порція {a.nomer} — {len(celex & povni)} рішень')
    print(git('log', '-1', '--format=%h %an — %s'))
    print(f'усе українською: {len(povni)} з {len(usi)}, лишилося {len(usi) - len(povni)}')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='k', required=True)
    for k in ('pidhotuvaty', 'zvesty', 'zvirka', 'komit'):
        x = sp.add_parser(k)
        x.add_argument('nomer', type=int)
        x.add_argument('--robota', required=True)
        if k in ('pidhotuvaty', 'komit'):
            x.add_argument('--meta', required=True)
            x.add_argument('--z', default='2020')
        if k == 'pidhotuvaty':
            x.add_argument('--rishen', type=int, default=50)
            x.add_argument('--zanovo', action='store_true')
        if k == 'zvesty':
            x.add_argument('--popry', default='', help='номери через кому')
        if k == 'zvirka':
            x.add_argument('--skilky', type=int, default=4)
    a = ap.parse_args()
    sys.exit({'pidhotuvaty': cmd_pidhotuvaty, 'zvesty': cmd_zvesty, 'zvirka': cmd_zvirka, 'komit': cmd_komit}[a.k](a))


if __name__ == '__main__':
    main()
