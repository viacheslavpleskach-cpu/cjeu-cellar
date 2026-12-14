"""Розбивка тексту рішення Суду ЄС (XHTML чи HTML із CELLAR) на нумеровані пункти.

Три формати розмітки:
- xhtml       — <p class="coj-count" id="pointN"> (або class="count", конвертер 7.x), текст у сусідній комірці;
- legacy      — <P class="C01Pointnumerote…"><A NAME="pointN">, далі абзаци C02Alinea…, C03Tiret…;
- eurlex-old  — розділи <a name="MO"> (мотиви), "CO" (витрати), "DI" (резолютивна частина);
                пункт — число на початку абзацу.
Якщо пунктів немає — 'lyshe-reziume' (у CELLAR цією мовою лише резюме).

Автор: В'ячеслав Плескач
"""
import json
import re
import sys

from lxml import html as LH

POINT_RE = re.compile(r'^point(\d+)$')
WS = re.compile(r'\s+')
REZ_RE = re.compile(r'(On those grounds,?.*?|Par ces motifs,?.*?)'
                    r'(?=\[Signatures\]|Signatures|\* Language of the case|\* Langue de procédure|$)', re.S)


def norm(t):
    return WS.sub(' ', t.replace('\xa0', ' ')).strip()


def _text(el):
    return norm(' '.join(el.itertext()))


def _body(root):
    b = root.find('.//body')
    return b if b is not None else root


def parse_xhtml(root):
    punkty, rozdil = [], ''
    for el in _body(root).iter():
        if not isinstance(el.tag, str):
            continue
        cls = el.get('class') or ''
        if el.tag == 'p' and re.match(r'coj-title-grseq|title-grseq', cls):
            rozdil = _text(el)
            continue
        m = POINT_RE.match(el.get('id') or '')
        if m and el.tag == 'p':
            tr = next((a for a in el.iterancestors() if a.tag == 'tr'), None)
            if tr is None:
                continue
            tds = [c for c in tr if c.tag == 'td']
            if len(tds) < 2:
                continue
            punkty.append({'n': int(m.group(1)), 'rozdil': rozdil, 'tekst': _text(tds[1])})
    return punkty, _rezoliutyvna(root)


def parse_legacy(root):
    punkty, rozdil, cur = [], '', None
    for el in _body(root).iter('p'):
        cls = el.get('class') or ''
        a = el.find('.//a[@name]')
        name = a.get('name') if a is not None else ''
        m = POINT_RE.match(name or '')
        if m:
            t = re.sub(r'^%s\s*' % m.group(1), '', _text(el))
            cur = {'n': int(m.group(1)), 'rozdil': rozdil, 'tekst': t}
            punkty.append(cur)
        elif re.search(r'Titre|titre|Niveau', cls):
            rozdil, cur = _text(el), None
        elif cur is not None and re.search(r'Alinea|Tiret|Marge|Retrait', cls):
            cur['tekst'] += ' ' + _text(el)
        elif re.search(r'Dispositif|Signature', cls):
            cur = None
    return punkty, _rezoliutyvna(root)


def parse_eurlex_old(root):
    sec, punkty, cur, rez, expect = None, [], None, [], 1
    for el in _body(root).iter():
        if not isinstance(el.tag, str):
            continue
        if el.tag == 'a' and el.get('name') in ('MO', 'CO', 'DI', 'KE', 'SM', 'PA'):
            sec = el.get('name')
            continue
        if el.tag != 'p':
            continue
        t = _text(el)
        if not t:
            continue
        if sec in ('MO', 'CO'):
            m = re.match(r'^(\d{1,3})\s*\.?\s*(?=\S)', t)
            if m and int(m.group(1)) == expect:
                cur = {'n': expect, 'rozdil': 'Costs' if sec == 'CO' else '', 'tekst': t[m.end():]}
                punkty.append(cur)
                expect += 1
            elif cur is not None:
                cur['tekst'] += ' ' + t
        elif sec == 'DI':
            rez.append(t)
    return punkty, norm(' '.join(rez))[:6000]


def _rezoliutyvna(root):
    m = REZ_RE.search(norm(' '.join(_body(root).itertext())))
    return norm(m.group(1))[:6000] if m else ''


def rozbyty(dani):
    """dani — шлях до файла або bytes. Повертає format, punkty, rezoliutyvna, vytiah."""
    raw = open(dani, 'rb').read() if isinstance(dani, str) else dani
    try:
        root = LH.fromstring(raw)
    except Exception:
        return {'format': 'pomylka', 'punkty': [], 'rezoliutyvna': '', 'vytiah': False}
    if root.xpath('//p[@class="coj-count" or @class="count"][starts-with(@id,"point")]'):
        fmt = 'xhtml'
        punkty, rez = parse_xhtml(root)
    elif root.xpath('//a[@name="MO"]'):
        fmt = 'eurlex-old'
        punkty, rez = parse_eurlex_old(root)
    else:
        fmt = 'legacy'
        punkty, rez = parse_legacy(root)
    if not punkty:
        fmt = 'lyshe-reziume'
    ns = [x['n'] for x in punkty]
    vytiah = bool(ns) and len(set(ns)) < max(ns)  # частину пунктів пропущено («…»)
    return {'format': fmt, 'punkty': punkty, 'rezoliutyvna': rez, 'vytiah': vytiah}


if __name__ == '__main__':
    r = rozbyty(sys.argv[1])
    print(json.dumps({'format': r['format'], 'k_punktiv': len(r['punkty']), 'vytiah': r['vytiah'],
                      'ostannii': r['punkty'][-1]['n'] if r['punkty'] else None,
                      'rez': r['rezoliutyvna'][:300]}, ensure_ascii=False, indent=1))
