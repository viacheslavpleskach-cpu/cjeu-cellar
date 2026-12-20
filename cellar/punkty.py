"""Розбивка тексту рішення Суду ЄС (XHTML чи HTML із CELLAR) на нумеровані пункти.

Три формати розмітки:
- xhtml       — <p class="coj-count" id="pointN"> (або class="count", конвертер 7.x), текст у сусідній комірці;
- legacy      — <P class="C01Pointnumerote…"><A NAME="pointN">, далі абзаци C02Alinea…, C03Tiret…;
- eurlex-old  — розділи <a name="MO"> (мотиви), "CO" (витрати), "DI" (резолютивна частина);
                пункт — число на початку абзацу.
Якщо пунктів немає — 'lyshe-reziume' (у CELLAR цією мовою лише резюме).

Стан розбору нумерації (`rozbir`, з 20.12.2026 — аудит практики, № 26):
  ok       — номери йдуть підряд;
  vytiah   — пропуск поруч із позначкою «…» / «(…)» (опубліковано витягом);
  propusk  — пропуск номерів без такої позначки (`propusky` — які номери): межі сусідніх пунктів не підтверджено;
  povtor   — той самий номер пункту двічі (`povtory`);
  nema     — пунктів немає (лише резюме).
Номер, що трапляється раніше очікуваного й далі в тексті є (перелік у цитаті «12. Member States…»), — текст пункту;
номер, якого більше не буде, — новий пункт із пропуском (раніше весь подальший текст приклеювався до попереднього пункту).
Резолютивна частина — повністю (до 20.12.2026 обрізалася на 6 000 знаках без позначки).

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
# Початок резолютивної частини: «On those grounds» / «Par ces motifs», за якими незабаром іде формула суду (hereby, dit pour
# droit, déclare…). Береться останній такий початок: «On those grounds, the Commission granted…» у мотивах — не резолюція
# (замір 20.12.2026: без обрізання на 6 000 знаках у 111 документах «резолюцією» ставав великий шматок мотивів).
REZ_POCHATOK = re.compile(r'(?:On those grounds|Par ces motifs)\b,?(?=[^.;]{0,220}?\b(?:hereby|rules|dit pour droit|'
                          r'déclare|decide|décide|arrête|orders|declares)\b)', re.I)
REZ_KINETS = re.compile(r'\[Signatures\]|\bSignatures\b|\* ?Language of the case|\* ?Langue de procédure|'
                        r'\(\s*\*\s*1\s*\)\s*(?:Language|Langue)|Delivered in open court|Ainsi prononcé|'
                        r'Prononcé en audience publique')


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


REZIUME_RE = re.compile(r"^(?:Summary of the [Jj]udg(?:e)?ment|Sommaire de l.arr[êe]t|Sommaire)\b")


def parse_legacy(root):
    """Пункти розділу резюме («Summary of the Judgment», «Sommaire de l'arrêt») — не пункти рішення: до 20.12.2026 вони
    потрапляли в індекс як пп. 1, 2, 3… поруч зі справжніми (замір 20.12.2026: 1 207 документів)."""
    punkty, rozdil, cur, reziume = [], '', None, False
    for el in _body(root).iter('p'):
        cls = el.get('class') or ''
        if reziume and cls[:1] not in ('S', ''):
            reziume = False   # класи резюме — S01PointAltN, S40Titre…; перший абзац рішення (C19Centre, C75Debutdesmotifs…)
        a = el.find('.//a[@name]')
        name = a.get('name') if a is not None else ''
        m = POINT_RE.match(name or '')
        if m and reziume:
            cur = None
        elif m:
            t = re.sub(r'^%s\s*' % m.group(1), '', _text(el))
            cur = {'n': int(m.group(1)), 'rozdil': rozdil, 'tekst': t}
            punkty.append(cur)
        elif re.search(r'Titre|titre|Niveau', cls):
            rozdil, cur = _text(el), None
            reziume = bool(REZIUME_RE.match(rozdil))
        elif cur is not None and re.search(r'Alinea|Tiret|Marge|Retrait', cls):
            cur['tekst'] += ' ' + _text(el)
        elif re.search(r'Dispositif|Signature', cls):
            cur = None
    return punkty, _rezoliutyvna(root)


NOMER_ABZ = re.compile(r'^(\d{1,3})\s*\.?\s*(?=\S)')
MAKS_STRYBOK = 40
TRYKRAPKA = re.compile(r'…|\.\.\.|\(\s*\.\s*\.\s*\.\s*\)')


def parse_eurlex_old(root):
    abzatsy, rez = [], []   # (розділ, текст) абзаців мотивів і витрат
    sec = None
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
            abzatsy.append(('Costs' if sec == 'CO' else '', t))
        elif sec == 'DI':
            rez.append(t)
    return rozbyty_abzatsy(abzatsy), norm(' '.join(rez))


def rozbyty_abzatsy(abzatsy):
    """Абзаци (розділ, текст) → пункти. Пункт — абзац із очікуваним номером; номер, більший за очікуваний, — новий
    пункт лише тоді, коли очікуваного номера далі немає (інакше це перелік у цитаті). Пропуск позначається
    'propusk' (або 'vytiah', якщо поруч «…»); номери, менші за очікуваний, — текст пункту."""
    kandydaty = {}
    for i, (_, t) in enumerate(abzatsy):
        m = NOMER_ABZ.match(t)
        if m:
            kandydaty.setdefault(int(m.group(1)), []).append(i)
    punkty, cur, expect = [], None, 1
    for i, (rozdil, t) in enumerate(abzatsy):
        m = NOMER_ABZ.match(t)
        n = int(m.group(1)) if m else None
        novyi = m and (n == expect or (punkty and expect < n <= expect + MAKS_STRYBOK
                                       and not any(j > i for j in kandydaty.get(expect, ()))))
        if novyi:
            cur = {'n': n, 'rozdil': rozdil, 'tekst': t[m.end():]}
            if n != expect:
                okil = ' '.join(x for _, x in abzatsy[max(0, i - 2):i]) + ' ' + (punkty[-1]['tekst'][-40:] if punkty else '')
                cur['_propusk'] = 'vytiah' if TRYKRAPKA.search(okil) else 'propusk'
            punkty.append(cur)
            expect = n + 1
        elif cur is not None:
            cur['tekst'] += ' ' + t
    return punkty


def _rezoliutyvna(root):
    t = norm(' '.join(_body(root).itertext()))
    pochatky = list(REZ_POCHATOK.finditer(t))
    if not pochatky:
        m = REZ_RE.search(t)   # формули суду поруч немає — як до 20.12.2026 (перше «On those grounds»)
        return norm(m.group(1)) if m else ''
    p = pochatky[-1].start()
    k = REZ_KINETS.search(t, p)
    return norm(t[p:k.start() if k else len(t)])


def stan_numeratsii(punkty):
    """(rozbir, propusky, povtory) — див. шапку модуля. Позначки '_propusk' прибирає з пунктів."""
    if not punkty:
        return 'nema', [], []
    ns = [p['n'] for p in punkty]
    povtory = sorted({n for n in ns if ns.count(n) > 1})
    propusky, vytiah = [], False
    ochik = 1
    for p in punkty:
        vyd = p.pop('_propusk', None)
        if p['n'] > ochik:
            if vyd == 'vytiah':
                vytiah = True
            else:
                propusky += list(range(ochik, p['n']))
        ochik = max(ochik, p['n'] + 1)
    if povtory:
        return 'povtor', propusky, povtory
    if propusky:
        return 'propusk', propusky, []
    return ('vytiah' if vytiah else 'ok'), [], []


def rozbyty(dani):
    """dani — шлях до файла або bytes. Повертає format, punkty, rezoliutyvna, vytiah."""
    raw = open(dani, 'rb').read() if isinstance(dani, str) else dani
    try:
        # без оголошеного кодування lxml читає байти як latin-1 («…» ламалося); CELLAR віддає UTF-8
        parser = LH.HTMLParser(encoding='utf-8') if b'charset' not in raw[:4096].lower() and b'encoding=' not in raw[:200] \
            else None
        root = LH.fromstring(raw, parser=parser)
    except Exception:
        return {'format': 'pomylka', 'punkty': [], 'rezoliutyvna': '', 'vytiah': False, 'rozbir': 'pomylka',
                'propusky': [], 'povtory': []}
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
    rozbir, propusky, povtory = stan_numeratsii(punkty)
    # витяг — лише пропуск із позначкою «…» (або JUDG_EXTRACT у метаданих — див. zbir.stan_rozboru); пропуск без позначки
    # — rozbir 'propusk', а не витяг: межі пунктів не підтверджено (до 20.12.2026 будь-який пропуск вважався витягом)
    return {'format': fmt, 'punkty': punkty, 'rezoliutyvna': rez, 'vytiah': rozbir == 'vytiah', 'rozbir': rozbir,
            'propusky': propusky, 'povtory': povtory}


if __name__ == '__main__':
    r = rozbyty(sys.argv[1])
    print(json.dumps({'format': r['format'], 'k_punktiv': len(r['punkty']), 'vytiah': r['vytiah'], 'rozbir': r['rozbir'],
                      'propusky': r['propusky'], 'povtory': r['povtory'],
                      'ostannii': r['punkty'][-1]['n'] if r['punkty'] else None,
                      'rez': r['rezoliutyvna'][:300]}, ensure_ascii=False, indent=1))
