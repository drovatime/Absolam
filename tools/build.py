#!/usr/bin/env python3
"""Builds docs/data from public dictionaries plus data/glossary.tsv.

    pip install wordfreq pyyaml
    python3 tools/build.py

Sources are fetched from npm and GitHub into .cache/ the first time.
Output: docs/data/{index,shelves}.json, d/NNN.json (entries), w/NNN.json (writer).
"""
import collections, hashlib, json, multiprocessing, pathlib, re, shutil, subprocess, urllib.request
from wordfreq import zipf_frequency

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE, OUT = ROOT / '.cache', ROOT / 'docs' / 'data'
PKGS = {'websters-english-dictionary': '2.0.0', 'wordnet-db': '3.1.14', 'moby': '1.1.2', 'es-kjv': '1.0.2'}


# Public-domain novels, from the PG-19 copy of Project Gutenberg
PG19 = 'https://storage.googleapis.com/deepmind-gutenberg'
NOVELS = {
    'H': {'Moby-Dick': 2701, 'The Piazza Tales': 15859, 'Pierre': 34970, 'White-Jacket': 10712,
          'Redburn': 8118, 'Typee': 1900, 'Omoo': 4045, 'Battle-Pieces': 12384},
    'J': {'Dubliners': 2814, 'A Portrait of the Artist': 4217, 'Chamber Music': 2817, 'Exiles': 55945},
}


# Roget's Thesaurus, 1911 edition as extended by MICRA (Project Gutenberg #22)
ROGET = 'https://raw.githubusercontent.com/GITenberg/Roget-s-Thesaurus_22/master/22.txt'
# Open English WordNet: the maintained successor to Princeton's WordNet
OEWN = 'https://raw.githubusercontent.com/globalwordnet/english-wordnet/2026-edition/src/yaml'
OEWN_FILES = ['entries-' + c for c in '0abcdefghijklmnopqrstuvwxyz'] + ['adj.all', 'adj.pert', 'adj.ppl'] + \
    ['adv.' + x for x in 'contrast degree domain focus frequency manner spatial speaker_oriented temporal'.split()] + \
    ['name.' + x for x in 'act animal artifact cognition communication event group location object person plant possession state time'.split()] + \
    ['noun.' + x for x in ('Tops act animal artifact attribute body cognition communication event feeling food group location motive object '
                           'person phenomenon plant possession process quantity relation shape state substance time').split()] + \
    ['verb.' + x for x in ('body change cognition communication competition consumption contact creation emotion motion perception '
                           'possession social stative weather').split()]


def fetch_url(url, f):
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(urllib.request.urlopen(url, timeout=90).read())
    return f


def fetch_book(n):
    f = CACHE / 'books' / f'{n}.txt'
    f.parent.mkdir(parents=True, exist_ok=True)
    for split in ('train', 'validation', 'test'):
        if f.exists(): break
        try:
            f.write_bytes(urllib.request.urlopen(f'{PG19}/{split}/{n}.txt', timeout=60).read())
        except urllib.error.HTTPError:
            pass
    return f.read_text(encoding='utf-8')


def fetch():
    for name, ver in PKGS.items():
        d = CACHE / name
        if (d / 'package').exists():
            continue
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(['npm', 'pack', f'{name}@{ver}', '--silent'], cwd=d, check=True, stdout=subprocess.DEVNULL)
        tgz = next(d.glob('*.tgz'))
        subprocess.run(['tar', 'xzf', tgz.name], cwd=d, check=True)
        tgz.unlink()


_z = {}
def z(w):
    if w not in _z:
        _z[w] = zipf_frequency(w, 'en')
    return _z[w]


def key(s):
    return re.sub(r'\s+', ' ', s.replace('_', ' ').replace('’', "'").strip().lower())


# ---------------------------------------------------------------- WordNet
POS = {'n': 'noun', 'v': 'verb', 'a': 'adjective', 's': 'adjective', 'r': 'adverb'}

def wordnet():
    base = CACHE / 'wordnet-db/package/dict'
    syn = {}
    for f, p in (('noun', 'n'), ('verb', 'v'), ('adj', 'a'), ('adv', 'r')):
        for line in open(base / f'data.{f}', encoding='utf-8'):
            if line.startswith(' '):
                continue
            head, gloss = line.rstrip('\n').split(' | ', 1)
            t = head.split()
            n = int(t[3], 16)
            raw = [re.sub(r'\((a|p|ip)\)$', '', t[4 + 2 * i]) for i in range(n)]
            k = 4 + 2 * n
            ptr = []
            for i in range(int(t[k])):
                sym, off, pp, st = t[k + 1 + 4 * i: k + 5 + 4 * i]
                ptr.append((sym, pp.replace('s', 'a') + off, st))
            cut = gloss.find('; "')
            d, ex = (gloss[:cut], re.findall(r'"([^"]+)"', gloss[cut:])) if cut > 0 else (gloss, [])
            syn[p + t[0]] = dict(pos=POS[t[2]], words=[w.replace('_', ' ') for w in raw], d=d.strip(), ex=ex[:1], ptr=ptr)
    order = collections.defaultdict(list)          # word -> synset ids, commonest first
    for f, p in (('noun', 'n'), ('verb', 'v'), ('adj', 'a'), ('adv', 'r')):
        for line in open(base / f'index.{f}', encoding='utf-8'):
            if line.startswith(' '):
                continue
            t = line.split()
            order[key(t[0])] += [p + o for o in t[-int(t[2]):]]
    return syn, order


# ---------------------------------------------------------------- Open English WordNet
def read_yaml(name):
    """One source file, kept as JSON after the first (slow) read."""
    import yaml
    f = CACHE / 'oewn' / f'{name}.json'
    if not f.exists():
        src = fetch_url(f'{OEWN}/{name}.yaml', CACHE / 'oewn' / f'{name}.yaml')
        f.write_text(json.dumps(yaml.load(src.read_text(encoding='utf-8'), yaml.CSafeLoader), default=str))
    return name, json.loads(f.read_text())


def open_wordnet(pool):
    """The same shape as wordnet(); 'an' holds antonyms by word."""
    kind = {'s': 'a', 'e': 'n'}                          # satellite adjectives; names
    sid = lambda x: kind.get(x[-1], x[-1]) + x[-1] + x[:-2]
    text = lambda x: x if isinstance(x, str) else x.get('text', '') if isinstance(x, dict) else str(x)
    syn, order, lemma = {}, collections.defaultdict(list), {}
    files = dict(pool.map(read_yaml, OEWN_FILES, chunksize=1))
    entries = {}
    for name, data in files.items():
        if name.startswith('entries-'):
            entries.update(data); continue
        for i, s in data.items():
            syn[sid(i)] = dict(pos=POS[sid(i)[0]], words=[str(w) for w in s['members']], d=text(s['definition'][0]).strip(),
                               ex=[text(x) for x in s.get('example', [])[:1]], an={},
                               ptr=[('@', sid(x), '') for x in s.get('hypernym', [])] + [('&', sid(x), '') for x in s.get('similar', [])])
    for i, s in list(syn.items()):
        for sym, o, _ in list(s['ptr']):
            if sym == '@' and o in syn: syn[o]['ptr'].append(('~', i, ''))
    for w, e in entries.items():
        for p in e.values():
            for x in p['sense']: lemma[x['id']] = w
    for w, e in entries.items():
        for p in sorted(e, key=lambda p: 'nevasr'.find(p[0])):
            for x in e[p]['sense']:
                i = sid(x['synset'])
                if i not in syn: continue
                if i not in order[key(w)]: order[key(w)].append(i)
                an = [lemma[a] for a in x.get('antonym', []) if a in lemma]
                if an: syn[i]['an'].setdefault(key(w), []).extend(an)
    return syn, order


# ---------------------------------------------------------------- Roget 1911
def roget():
    """[(head number, part of speech, [paragraph as groups of words])], and the words it marks obsolete."""
    t = fetch_url(ROGET, CACHE / 'roget.txt').read_text(encoding='latin-1').replace('\r', '')
    t = t[re.search(r'^ +#1\.', t, re.M).start():t.index('*** END OF')]
    t = re.sub(r'<--.*?-->', '', t, flags=re.S)
    kinds = {'N': 'noun', 'V': 'verb', 'Adj': 'adjective', 'Adv': 'adverb'}
    out, old = [], set()
    for head in re.split(r'^ +#(?=\d)', t, flags=re.M)[1:]:
        num = re.match(r'\d+[a-z]?', head)[0]
        body = head.split('--', 1)[-1]
        pos = 'noun'
        for para in re.split(r'\n(?= {4,}\S)|\n\n', body):
            para = re.sub(r'\s+', ' ', para).strip()
            m = re.match(r'(N|V|Adj|Adv|Phr|Int|Pron|Prep|Conj)\. ', para)
            if m: pos, para = kinds.get(m[1]), para[m.end():]
            if not pos: continue
            para = re.sub(r'"[^"]*"', '', para)
            para = re.sub(r'\[(?!obs)[^\]]*\]', '~', para)            # [Lat], [Fr], glosses: skip the word they mark
            para = re.sub(r'\[obs\d?\]', '', para)
            para = re.sub(r'&c\.? ?(?:(?:adj|adv|v|n)\.)? ?(?:\([^)]*\))? ?(?:\d+[a-z]?)?', '', para)
            groups = []
            for g in re.split(r'[;:.]', para):
                ws = []
                for x in g.split(','):
                    x = x.strip().lower()
                    w = re.sub(r'^to |[|!]+$', '', x)
                    if re.fullmatch(r"[a-z][a-z'-]{2,}", w):
                        ws.append(w)
                        if '|' in x: old.add(w)
                if ws: groups.append(list(dict.fromkeys(ws)))
            if groups: out.append((num, pos, groups))
    return out, old


# ---------------------------------------------------------------- King James Bible
PARTS = [('The Law', 5), ('The histories', 17), ('Psalms and wisdom', 22), ('The prophets', 39), ('The Gospels and Acts', 44), ('The letters and Revelation', 66)]

def bible():
    """[(verse, 'Ruth 1:1', part of the Bible)] in order."""
    t = (CACHE / 'es-kjv/package/json/verses-1769.js').read_text(encoding='utf-8')
    out, books = [], []
    for ref, v in json.loads(re.sub(r',\s*}', '}', t[t.index('{'):t.rindex('}') + 1])).items():
        book = ref.rsplit(' ', 1)[0]
        if book not in books: books.append(book)
        part = next(n for n, last in PARTS if len(books) <= last)
        v = re.sub(r'\s+', ' ', re.sub(r'[\[\]#]', '', v)).strip()
        out.append((v, ref, part))
    assert len(books) == 66, books
    return out


def bible_glossary():
    rows = {}
    for line in open(ROOT / 'data/kjv.tsv', encoding='utf-8'):
        if line.startswith('#') or not line.strip(): continue
        w, pos, d, eq, ref = (line.rstrip('\n').split('|') + [''])[:5]
        eq = [e for e in eq.split(',') if e]
        rows[w] = dict(ref=ref, w=w, pos=pos, d=d, a='K', b='', eq=[e.lstrip('=') for e in eq], same={e[1:] for e in eq if e[0] == '='})
    return rows


# ---------------------------------------------------------------- Webster 1913
AUTHORS = {
    'Shak': 'Shakespeare', 'Milton': 'Milton', 'Dryden': 'Dryden', 'Chaucer': 'Chaucer', 'Spenser': 'Spenser',
    'Pope': 'Pope', 'Bacon': 'Bacon', 'Addison': 'Addison', 'Macaulay': 'Macaulay', 'Tennyson': 'Tennyson',
    'Sir W. Scott': 'Walter Scott', 'South': 'South', 'Swift': 'Swift', 'Locke': 'Locke', 'Burke': 'Burke',
    'Jer. Taylor': 'Jeremy Taylor', 'Cowper': 'Cowper', 'Blackstone': 'Blackstone', 'Sir T. Browne': 'Thomas Browne',
    'Fuller': 'Fuller', 'Johnson': 'Johnson', 'Coleridge': 'Coleridge', 'B. Jonson': 'Ben Jonson', 'Gray': 'Gray',
    'Hooker': 'Hooker', 'Longfellow': 'Longfellow', 'Boyle': 'Boyle', 'Byron': 'Byron', 'Prior': 'Prior',
    'De Quincey': 'De Quincey', 'Arbuthnot': 'Arbuthnot', 'Bp. Hall': 'Bishop Hall', 'Beau. & Fl': 'Beaumont & Fletcher',
    'Thackeray': 'Thackeray', 'Goldsmith': 'Goldsmith', 'Wordsworth': 'Wordsworth', 'Holland': 'Holland',
    'I. Taylor': 'Isaac Taylor', 'Chapman': 'Chapman', 'Sir P. Sidney': 'Philip Sidney', 'Hawthorne': 'Hawthorne',
    'Carlyle': 'Carlyle', 'Clarendon': 'Clarendon', 'Evelyn': 'Evelyn', 'I. Watts': 'Isaac Watts',
    'W. Irving': 'Washington Irving', 'Prescott': 'Prescott', 'Dr. H. More': 'Henry More', 'Dickens': 'Dickens',
    'Thomson': 'Thomson', 'Barrow': 'Barrow', 'Mrs. Browning': 'Elizabeth Barrett Browning', 'Atterbury': 'Atterbury',
    'Young': 'Young', 'Tillotson': 'Tillotson', 'Drayton': 'Drayton', 'Emerson': 'Emerson', 'Lowell': 'Lowell',
    'Glanvill': 'Glanvill', 'Keble': 'Keble', 'M. Arnold': 'Matthew Arnold', 'Hudibras': 'Hudibras', 'Fairfax': 'Fairfax',
    'Gay': 'Gay', 'Waller': 'Waller', 'Southey': 'Southey', 'Motley': 'Motley', 'Herbert': 'Herbert', 'Denham': 'Denham',
    'Sir W. Raleigh': 'Walter Raleigh', 'Landor': 'Landor', 'G. Eliot': 'George Eliot', 'C. Kingsley': 'Kingsley',
    'Piers Plowman': 'Piers Plowman', 'Burton': 'Burton', 'Donne': 'Donne', 'Massinger': 'Massinger', 'Daniel': 'Daniel',
    'R. Browning': 'Robert Browning', 'Browning': 'Robert Browning', 'Marston': 'Marston', 'Keats': 'Keats', 'Shelley': 'Shelley',
    'Burns': 'Burns', 'Moore': 'Moore', 'Campbell': 'Campbell', 'Hood': 'Hood', 'Rogers': 'Rogers', 'Lamb': 'Lamb',
    'Marlowe': 'Marlowe', 'Collins': 'Collins', 'Bryant': 'Bryant', 'Whittier': 'Whittier', 'Poe': 'Poe', 'Cooper': 'Cooper',
    'Bunyan': 'Bunyan', 'Tyndale': 'Tyndale', 'Latimer': 'Latimer', 'Gower': 'Gower', 'Wyclif': 'Wyclif', 'Defoe': 'Defoe',
    'De Foe': 'Defoe', 'Sterne': 'Sterne', 'Blake': 'Blake', 'Lover': 'Lover', 'Trench': 'Trench', 'Hallam': 'Hallam',
    'Sir T. Elyot': 'Thomas Elyot', 'Sir T. More': 'Thomas More', 'Dyer': 'Dyer', 'Akenside': 'Akenside', 'Otway': 'Otway',
}
BOOKS = ('Gen Ex Lev Num Deut Josh Judg Ruth Sam Kings Chron Ezra Neh Esther Job Ps Prov Eccl Cant Isa Jer Lam Ezek Dan '
         'Hos Joel Amos Mic Hab Zech Mal Matt Mark Luke John Acts Rom Cor Gal Eph Phil Col Thess Tim Heb James Pet Rev').split()
CITE = re.compile(r'(?<=[a-z.,!?;:")\]\'] )(?:(' + '|'.join(re.escape(a) for a in sorted(AUTHORS, key=len, reverse=True)) +
                  r')\.(?= |$)|(?:(?:[12] )?(?:' + '|'.join(BOOKS) + r')\. [ivxlc]+\. \d+(?:, \d+)*\.))')
TAGS = [('obsolete', r'Obs'), ('archaic', r'Archaic'), ('poetic', r'Poet'), ('rare', r'\bR\b|Rare'),
        ('dialect', r'Scot|Prov|Dial|Local|Southern U|Western U|Southwestern'), ('colloquial', r'Colloq|Low|Slang|Cant')]
ABBR = re.compile(r'(?:\b(?:[A-Z]|esp|etc|i\. ?e|e\. ?g|viz|cf|specif|usually|Mr|Mrs|St|Dr|Sir|Eng|Fr|L|Gr|pl|imp|p|obs|n|a|v|See|Cf|vs|approx|Illust|No|fig))\.$')


def first_sentence(t):
    """End index of the definition proper: where a new capitalised sentence starts."""
    for m in re.finditer(r'[.!?]["\')]?(?= +["\'(]?(?:[A-Z]|--|\. \. \.))|\](?= +[A-Z"])', t):
        before = t[:m.start() + 1]
        if before.count('[') > before.count(']') or before.count('(') > before.count(')'): continue
        if t[m.start()] != ']' and ABBR.search(t[:m.start() + 1]):
            continue
        rest = t[m.end():].lstrip()
        if rest.startswith('['):
            continue
        if re.match(r'(Hence|Specifically|Also|Especially|Called|In [a-z ]+,|Now |Formerly|Used)', rest):
            continue
        return m.end()
    return len(t)


def parse_sense(t):
    t = re.sub(r'\s+', ' ', t).strip()
    # A usage note, synonym list or run of sub-entries closes the sense
    extra = ''
    m = re.search(r' (?=(?:Note:|Syn\. --|-- [A-Z][a-z]+["*]))', t)
    if m:
        extra, t = t[m.end():], t[:m.start()]
    cut = first_sentence(t)
    d, rest = t[:cut].strip(), t[cut:].strip()
    quotes, pos = [], 0
    for m in CITE.finditer(rest):
        q = rest[pos:m.start()].strip(' -')
        who = AUTHORS[m[1]] if m[1] else m[0].rstrip('.')
        pos = m.end()
        if re.search(r'\b[A-Z]\.$', q): continue   # "H. Coleridge." is not Coleridge
        # an authority not in our list may sit between two quotations: keep the later one
        q = re.split(r'(?<=[.!?"]) (?:[A-Z]\. )*[A-Z][a-z]+\. (?=[A-Z"])', q)[-1]
        q = re.sub(r'^(?:(?:[A-Z][a-z]*\. ){1,3})(?=[A-Z"])', '', q).strip(' "')
        if 12 < len(q) < 320 and '[' not in q[:1]:
            quotes.append([q, who])
    more = rest[pos:].strip()
    tags = []
    for b in re.findall(r'\[([^\]]{1,60})\]', d):
        tags += [n for n, r in TAGS if re.search(r, b)]
    d = re.sub(r' ?\[(?:Obs|Archaic|Poetic|R\.|Rare|Colloq|Scot|Prov|Local|Low|Slang)[^\]]*\]', '', d)
    # a lone trailing authority ("To grow dark. Thackeray.") is not a definition
    s = {'d': d}
    if tags: s['g'] = sorted(set(tags))
    if quotes: s['q'] = quotes[:2]
    more = ' '.join(x for x in (more, extra) if x)
    if len(more) > 25: s['m'] = more[:180].rsplit(' ', 1)[0] + '…' if len(more) > 180 else more
    return s


def parse_webster(text):
    out = []
    for block in text.split('\n\n'):
        parts = re.split(r'(?:(?<=\s)|^)\d{1,2}\. (?=[A-Z(\[])', block.strip())
        senses = [parse_sense(p) for p in parts if len(p.strip()) > 2]
        senses = [s for s in senses if len(s['d']) > 2]
        if senses: out.append(senses)
    return out


def clean_gloss(d):
    return re.sub(r'^\([A-Z][^)]{0,25}\) ', '', d)


def gloss_heads(d):
    """'Twilight; dusk; the fall of the evening.' -> twilight, dusk"""
    d = re.sub(r'\[[^\]]*\]|\([^)]*\)', '', d)
    for seg in re.split(r'[;,.:]| or ', d):
        s = re.sub(r'^(?:to be|to|a|an|the|very|hence|also|in|with|being|one who) ', '', seg.strip().lower())
        if re.fullmatch(r"[a-z'-]{3,}", s): yield s


# ---------------------------------------------------------------- glossary
def glossary():
    rows = []
    for line in open(ROOT / 'data/glossary.tsv', encoding='utf-8'):
        if line.startswith('#') or not line.strip(): continue
        w, pos, d, src, eq = (line.rstrip('\n').split('|') + [''] * 5)[:5]
        a, _, books = src.partition(':')
        rows.append(dict(w=w.strip(), pos=pos, d=d, a=a.strip(), b=books.strip(), eq=[e.strip() for e in eq.split(',') if e.strip()]))
    return rows


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def shard(entries, folder, limit):
    """Sorted entries cut into files of about `limit` characters; returns first keys."""
    firsts, cur, size, n = [], {}, 0, 0
    for k in sorted(entries):
        s = len(json.dumps(entries[k], ensure_ascii=False)) + len(k) + 4
        if cur and size + s > limit:
            dump(OUT / folder / f'{n:03}.json', cur); n += 1; cur, size = {}, 0
        if not cur: firsts.append(k)
        cur[k] = entries[k]; size += s
    dump(OUT / folder / f'{n:03}.json', cur)
    return firsts


def main():
    fetch()
    if OUT.exists(): shutil.rmtree(OUT)
    syn, order = wordnet()
    raw = json.load(open(CACHE / 'websters-english-dictionary/package/dictionary.json'))
    with multiprocessing.Pool() as pool:
        web = dict(zip(map(key, raw), pool.map(parse_webster, raw.values(), chunksize=500)))
        new, new_order = open_wordnet(pool)
    # Princeton's WordNet now only fills gaps, chiefly the names of people and places
    syn.update(new)
    order.update({w: ids for w, ids in new_order.items() if ids})
    heads, roget_old = roget()
    verses, kjv = bible(), bible_glossary()
    moby = {}
    for line in open(CACHE / 'moby/package/words.txt', encoding='utf-8', errors='replace'):
        t = [key(x) for x in line.strip().split(',') if x]
        if t: moby[t[0]] = set(t[1:])
    gloss = {key(g['w']): g for g in glossary()}
    mine = set(gloss)
    for w, g in kjv.items(): gloss.setdefault(w, g)

    # --- entries
    ent = collections.defaultdict(dict)
    for w, ids in order.items():
        # WordNet carries tens of thousands of taxa and place names nobody writes
        if w not in web and w not in gloss and z(w) == 0: continue
        out = []
        for i in ids[:14]:
            s = syn[i]
            r = {'p': i[0], 'd': s['d']}
            sy = [x for x in s['words'] if key(x) != w]
            if sy: r['s'] = sy[:8]
            if s['ex']: r['x'] = s['ex'][0]
            an = [x for sym, o, st in s['ptr'] if sym == '!' and
                  key(s['words'][max(int(st[:2], 16) - 1, 0)]) == w
                  for x in [syn[o]['words'][max(int(st[2:], 16) - 1, 0)]]]
            an += s.get('an', {}).get(w, [])
            if an: r['a'] = an[:4]
            out.append(r)
        ent[w]['n'] = out
    for w, h in web.items():
        if h: ent[w]['w'] = h
    for w, g in gloss.items():
        ent[w]['c'] = {k: g[k] for k in ('pos', 'd', 'a', 'b') if g[k]}
    beside = collections.defaultdict(collections.Counter)      # words Roget sets side by side
    for num, pos, groups in heads:
        for g in groups:
            for w in g: beside[w].update(x for x in g if x != w)
    for w in list(ent):
        ent[w]['z'] = round(z(w), 1)
        # Moby only where the link holds in both directions: one-way links are loose
        near = {x for x in moby.get(w, ()) if w in moby.get(x, ())}
        have = {key(x) for r in ent[w].get('n', []) for x in r.get('s', [])}
        near = sorted(near - have - {w}, key=lambda x: -z(x))[:18]
        kin = sorted((x for x in beside.get(w, ()) if x in ent and x not in have), key=lambda x: (-beside[w][x], -z(x)))[:14]
        near = list(dict.fromkeys(kin + near))[:26]
        if near: ent[w]['t'] = near

    # --- novels: hard words with the sentence they stand in
    HIDE = re.compile(r'nigg|negro|savage|cannibal', re.I)
    def passage(sents, w):
        best = None
        for t in sents:
            if HIDE.search(t): continue
            if len(t) > 210:
                i = re.search(rf'\b{re.escape(w)}', t, re.I).start()
                a, b = max(0, i - 95), min(len(t), i + 95)
                t = ('…' + t[a:b].split(' ', 1)[1] if a else t[a:b]) if b == len(t) else (('…' + t[a:b].split(' ', 1)[1] if a else t[a:b]).rsplit(' ', 1)[0] + '…')
                if not re.search(rf'\b{re.escape(w)}', t, re.I): continue
            q = abs(len(t) - 120)
            if len(t) > 35 and (best is None or q < best[0]): best = (q, t)
        return best and best[1]

    def meaning(w):
        if w in gloss: return gloss[w]['d']
        ds = [clean_gloss(s['d']) for h in web.get(w, []) for s in h[:1]] + [r['d'] for r in ent[w].get('n', [])[:1]]
        ds = [d for d in ds if len(d) > 11 and not re.match(r'(See|Same as|of |imp|p\. |pl\.|Obs|Alt\.)', d)]
        return ds[0][:220] if ds else None

    def easy(w):
        """breathlessly, leafless, unblessed: plain to anyone who knows the root."""
        todo, seen = [w], set()
        while todo:
            x = todo.pop()
            if x in seen or len(x) < 3: continue
            seen.add(x)
            if x != w and z(x) >= 3.1 and x in ent: return True
            for pre in ('un', 'in', 'dis', 'over', 'out', 're', 'mis', 'fore', 'under', 'counter', 'co', 'ever'):
                if x.startswith(pre) and len(x) > len(pre) + 3: todo.append(x[len(pre):])
            for suf in ('ly', 'ness', 'less', 'ful', 'ed', 'ing', 'ings', 'er', 'ers', 'est', 'ish', 'like', 'es', 's', 'y', 'able', 'ment', 'ship', 'wise', 'ation', 'ively', 'ive', 'en'):
                if x.endswith(suf) and len(x) > len(suf) + 2:
                    b = x[:-len(suf)]
                    todo += [b, b + 'e', b + 'le'] + ([b[:-1] + 'y'] if b[-1] == 'i' else []) + ([b[:-1]] if b[-1] == b[-2] else [])
        # two common words side by side: teakwood, moneylender
        return any(z(w[:i]) >= 3.4 and z(w[i:]) >= 3.4 for i in range(4, len(w) - 3))

    novel_rows = {}
    for a, books in NOVELS.items():
        found, texts = {}, {}
        for title, n in books.items():
            t = re.sub(r'\s+', ' ', re.sub(r'[_*]', '', fetch_book(n)))
            texts[title] = t.lower()
            where = collections.defaultdict(list)
            for s in re.split(r'(?<=[.!?;]["”\' ])\s*(?=["“A-Z-])', t):
                for w in set(re.findall(r"(?<![\w'-])[a-z][a-z-]{3,}(?![\w'’-])", s)): where[w].append(s.strip())
            for w, ss in where.items():
                if w in found or not 0 < z(w) <= 2.45 and w not in gloss or w not in gloss and easy(w): continue
                if w in gloss and gloss[w]['a'] == 'O': continue
                if w not in web and w not in ent or w in ent and any(re.search(r'offensive|slur', r['d']) for r in ent[w].get('n', [])): continue
                d, q = meaning(w), passage(ss, w)
                if d and q: found[w] = [w, d, q, title]
        for g in gloss.values():                      # a book we hold must really contain the word
            if g['a'] == a:
                for b in g['b'].split('; '):
                    assert b not in texts or g['w'] in texts[b], f"{g['w']} is not in {b}"
                found.setdefault(g['w'], [g['w'], g['d'], '', g['b']])
        # rarest first, sharing the shelf out between the books
        by = collections.defaultdict(list)
        for r in found.values(): by[r[3]].append(r)
        for rs in by.values(): rs.sort(key=lambda r: (r[0] not in gloss, z(r[0]) if z(r[0]) > .9 else 2.3, r[0]))
        rows = [r for title, rs in by.items() for r in rs[:220 if title in ('Moby-Dick', 'Dubliners', 'A Portrait of the Artist') else 75]]
        novel_rows[a] = sorted(rows)
        for w, d, q, title in rows:
            if q: ent[w].setdefault('b', []).append([q, title, a])

    # --- King James: the same, verse by verse
    where = collections.defaultdict(list)
    for v in verses:
        for w in set(re.findall(r"(?<![\w'-])[a-z][a-z-]{2,}(?![\w'’-])", v[0])): where[w].append(v)
    in_bible = set(where)
    def verse_for(w, vs):
        got = [(abs(len(q) - 110), q, v[1], v[2]) for v in vs for q in [passage([v[0]], w)] if q]
        return min(got)[1:] if got else None
    bible_rows = {}
    for w, vs in where.items():
        if w in kjv or not 0 < z(w) <= 2.45 or re.search(r'(eth|est|edst)$', w) or w in mine and gloss[w]['a'] != 'O' or easy(w): continue
        if w not in web and w not in ent: continue
        d, q = meaning(w), verse_for(w, vs)
        if d and q: bible_rows[w] = [w, d, q[0], q[2], q[1]]
    for w, g in kjv.items():
        form = re.compile(rf"(?<![\w-]){w}(?:s|es|d|ed|eth|est|ing)?(?![\w-])", re.I)
        vs = [v for v in verses if v[1] == g['ref']] or where.get(w) or [v for v in verses if form.search(v[0])]
        q = verse_for(w, vs)
        assert q, f'{w} is not in the King James Bible'
        in_bible.add(w)
        bible_rows[w] = [w, g['d'], q[0], q[2], q[1]]
    for w, d, q, part, ref in bible_rows.values(): ent[w].setdefault('b', []).append([q, ref, 'K'])

    # --- writer: plain word -> stranger words
    def register(w, tags):
        if w in gloss and gloss[w]['a'] != 'K': return 'shelf'
        for r in ('dialect', 'poetic', 'archaic', 'obsolete', 'rare'):
            if r in tags: return r
        return 'archaic' if w in kjv else 'obsolete' if w in roget_old else 'literary'

    # Slurs and names of peoples stay in the dictionary but are never offered to a writer
    slur = re.compile(r'offensive|ethnic slur|disparag|derogat|\bnegro|\brace\b|racial|a member of (?:a|an|the) .*(?:people|tribe)', re.I)
    barred = {w for w, e in ent.items() if any(slur.search(r['d']) for r in e.get('n', []))
              or any(slur.search(x['d']) and re.search('negro', x['d'], re.I) for h in e.get('w', []) for x in h)}
    barred |= {'turko-iranian', 'hottentot', 'niggard', 'niggardly', 'niggardliness', 'niggardness'}

    def ok(w):
        return re.fullmatch(r"[a-z][a-z'-]{2,}", w) and w in ent and w not in barred and (z(w) <= 3.0 or w in mine)

    def guess_pos(d):
        if re.match(r'(?:Hence, |Also, )?[Tt]o [a-z]', d): return 'verb'
        if re.match(r'(An?|The|One|Any|That which|Some) ', d): return 'noun'
        if re.match(r'In an? |[A-Z][a-z]+ly[;,.]', d): return 'adverb'
        return ''

    def senses(w):
        for h in web.get(w, []):
            for s in h:
                d = clean_gloss(s['d'])
                yield d, guess_pos(d), s.get('g', [])
        for r in ent[w].get('n', []): yield r['d'], POS[r['p']], []

    def row(w, target):
        """[word, register, gloss, part of speech], from the sense that names the plain word."""
        if w in kjv and target in kjv[w]['eq']:
            g = kjv[w]                                 # 2: already in the tense or number of the plain word
            return [w, 'shelf' if w in mine else 'archaic', g['d'], g['pos'], 2 if target in g['same'] else 1]
        bib = [1] if w in in_bible else []
        if w in mine:
            return [w, 'shelf', gloss[w]['d'], gloss[w]['pos'].split(',')[0]] + bib
        all_ = list(senses(w))
        d, p, g = next((s for s in all_ if re.search(rf'\b{re.escape(target)}', s[0], re.I)), all_[0])
        if not p:
            # vote: the word's own parts of speech, then those of the words that gloss it
            votes = collections.Counter({x: 1.5 for x in {POS[r['p']] for r in ent[w].get('n', [])}})
            for h in set(gloss_heads(d)):
                kinds = {POS[r['p']] for r in ent.get(h, {}).get('n', [])}
                for x in kinds: votes[x] += 1 / len(kinds)
            for x, n in roget_pos[w].items(): votes[x] += 2 * n / sum(roget_pos[w].values())
            p = votes.most_common(1)[0][0] if votes else 'adjective' if re.search(r'(y|ous|ful|al|ish|some|ate|ic|ed|ent|ant|less|ive)$', w) else 'noun'
        return [w, register(w, g), d if len(d) <= 105 else d[:105].rsplit(' ', 1)[0] + '…', p] + bib

    score = collections.defaultdict(lambda: collections.defaultdict(float))
    plain = lambda w: re.fullmatch(r'[a-z-]{3,}', w) and z(w) >= 3.2
    for g in [*(gloss[w] for w in mine), *kjv.values()]:
        for e in g['eq']: score[e][key(g['w'])] += 6 if g['a'] != 'K' else 5
    roget_pos = collections.defaultdict(collections.Counter)
    core = {}                                          # each plain word's leading synonyms
    for w, ids in order.items():
        if not plain(w): continue
        c = set()
        for n, i in enumerate(ids[:3]):
            c |= {key(x) for x in syn[i]['words']}
            for sym, o, _ in syn[i]['ptr']:
                if (sym == '&' or sym == '@' and n == 0) and o in syn: c |= {key(x) for x in syn[o]['words']}
        core[w] = c - {w}
    # Roget: words between the same semicolons are near neighbours. The rest of the paragraph
    # is looser, and counts only where it also touches the plain word's leading synonyms.
    for num, pos, groups in heads:
        pair = collections.defaultdict(float)
        for n, g in enumerate(groups):
            for w in g: roget_pos[w][pos] += 1
            for m in filter(plain, g):
                for x in g:
                    if x != m and ok(x): pair[m, x] = max(pair[m, x], 3 / max(1, len(g) / 9))
                for other in groups:
                    if other is g or not core.get(m, set()) & set(other): continue
                    for x in other:
                        if x != m and ok(x): pair[m, x] = max(pair[m, x], 1.6)
        for (m, x), v in pair.items(): score[m][x] += v
    for w, hs in web.items():
        if not ok(w): continue
        for h in hs:
            for n, s in enumerate(h):
                d = clean_gloss(s['d'])
                if re.match(r'(See|Same as|Obs|p\. p|imp|pl\.|of [A-Z])', d): continue
                for m in set(gloss_heads(d)):
                    if plain(m) and m != w: score[m][w] += 4 if n == 0 else 2.5
    for w, ids in order.items():
        if not plain(w): continue
        for n, i in enumerate(ids[:5]):
            s = syn[i]; wt = 4 / (1 + .5 * n)
            for x in s['words']:
                if x.islower() and ok(key(x)): score[w][key(x)] += wt
            for sym, o, _ in s['ptr']:
                if sym in ('&', '~') and n < 3 and o in syn:
                    if sym == '~' and i[0] == 'n' and len([1 for q in s['ptr'] if q[0] == '~']) > 40: continue
                    for x in syn[o]['words']:
                        if x.islower() and ok(key(x)): score[w][key(x)] += wt * (.45 if sym == '&' else .35)
        # Moby mixes every sense of a word, so a link from it counts only when the
        # candidate is also linked to the word's leading WordNet synonyms.
        for x in moby.get(w, ()):
            if ok(x) and w in moby.get(x, ()):
                n = len(core[w] & moby[x])
                if n >= 2: score[w][x] += min(1.5 + .3 * n, 3)
    # Old thesauruses file insults under the names of peoples, so those names get no suggestions,
    # and slurs are neither suggested nor answered. They can still be looked up when reading.
    barred |= {'gook', 'polack', 'comanches', 'pygmy', 'spastic', 'negro', 'mulatto', 'jewess', 'redskin', 'squaw', 'injun'}
    peoples = set('arab turk turkish moor irish irishman welsh scot scotch english englishman french frenchman german dutch dutchman spanish spaniard mexican italian greek russian chinese chinaman japanese asian oriental hebrew israeli israelite jew jewish indian african american aborigine aboriginal eskimo gypsy tartar mongol hindu muslim mohammedan persian egyptian ethiopian apache cherokee caucasian homosexual lesbian transgender cripple crippled negro mulatto jewess nigger faggot fag dyke redskin squaw injun half-breed half-caste mixed-blood gook polack spastic'.split())
    stem = lambda w: re.sub(r'(ness|ing|ed|ly|es|s|y|e)$', '', w)
    writer = {}
    for m, c in score.items():
        rows = []
        for w, sc in c.items():
            if not sc >= 1.4 or w in barred or stem(w) == stem(m): continue
            if z(w) == 0 and w not in gloss: sc *= .6          # unattested spellings sink
            rows.append((sc * (1 + .12 * (3 - min(z(w), 3))), w))
        rows.sort(key=lambda r: (-r[0], r[1]))
        rows = [row(w, m) for _, w in rows[:24]]
        if m in peoples: continue
        if len(rows) > 1 or z(m) >= 3.5: writer[m] = rows

    # --- everyday thesaurus: ordinary synonyms by part of speech, for Carver's Absolam mode.
    # Kept out of docs/, since this app offers only the stranger words.
    crude = {w for w, ids in order.items() for i in ids[:1] if re.search(r'obscene|vulgar|slang for|offensive', syn[i]['d'], re.I)}
    crude |= {'homo', 'prick', 'bitch', 'dick', 'kike', 'yid', 'chink', 'nip', 'wop', 'dago', 'spic', 'greaser', 'fag', 'faggot', 'dyke', 'queer', 'fairy', 'pansy', 'coon', 'spade', 'wasp', 'spook', 'cracker', 'retard', 'retarded', 'cripple', 'spastic', 'moron', 'mongoloid', 'savage', 'squaw', 'gypsy', 'gyp', 'jew', 'negro', 'pygmy', 'redskin', 'injun', 'oriental', 'eff', 'hump', 'screw', 'holocaust', 'cunt', 'twat', 'pussy', 'whore', 'slut'}
    lemma = {w: {i[0] for i in ids} for w, ids in order.items() if re.fullmatch(r"[a-z][a-z-]{1,}", w) and any(x.islower() for i in ids for x in syn[i]['words'] if key(x) == w)}
    FUNCTION = set('be have do will shall may can must not a an the and or but if of to in on at by for from with as so no it he she we you i me my one two three four five six seven eight nine ten'.split())
    compared = lambda x, p: p == 'a' and any(x.endswith(e) and 'a' in lemma.get(b, ()) for e in ('er', 'est') for b in (x[:-len(e)], x[:-len(e)] + 'e'))
    usual = lambda x, p: p in lemma.get(x, ()) and z(x) > 2.7 and len(x) > 1 and '-' not in x and not compared(x, p) and x not in barred and x not in crude and x not in FUNCTION
    near = collections.defaultdict(lambda: collections.defaultdict(float))
    heart, first = {}, {}
    for w, kinds in lemma.items():
        if z(w) < 2.0 or w in FUNCTION or w in peoples: continue
        for p in kinds:
            if p == 'n' and w in ('black', 'white', 'coloured', 'colored', 'brown', 'yellow', 'red'): continue   # as nouns, only slurs
            ids, c, main = [i for i in order[w] if i[0] == p and not re.search(r'sexual|obscene|vulgar|offensive', syn[i]['d'], re.I)], set(), set()
            for n, i in enumerate(ids[:8]):
                wt = 5 / (1 + .6 * n)
                for x in map(key, syn[i]['words']):
                    c.add(x)
                    if n == 0: main.add(x)
                    if usual(x, p): near[w, p][x] += wt
                for sym, o, _ in syn[i]['ptr']:
                    if o not in syn or sym not in ('&', '@', '~') or n > 3: continue
                    for x in map(key, syn[o]['words']):
                        if sym == '&' or n == 0: c.add(x)
                        if n == 0: main.add(x)
                        if usual(x, p): near[w, p][x] += wt * {'&': .4, '@': .3, '~': .15}[sym]
            heart[w, p] = c - {w}
            first[w, p] = main - {w}
    letter = {'noun': 'n', 'verb': 'v', 'adjective': 'a', 'adverb': 'r'}
    for num, pos, groups in heads:
        p, pair = letter[pos], collections.defaultdict(float)
        for g in groups:
            for w in g:
                if (w, p) not in heart: continue
                for x in g:
                    if usual(x, p): pair[w, x] = max(pair[w, x], 2.2 / max(1, len(g) / 8))
                for other in groups:
                    if other is not g and heart[w, p] & set(other):
                        for x in other:
                            if usual(x, p): pair[w, x] = max(pair[w, x], .8)
        for (w, x), v in pair.items(): near[w, p][x] += v
    # Moby mixes every sense together, so a word counts by how much of the main meaning it shares:
    # "unhappy" keeps company with most words for "sad", "horse" with none.
    for (w, p), c in heart.items():
        pool = moby.get(w, ())
        main = {m for m in first[w, p] if m in pool}
        for x in pool:
            if usual(x, p) and w in moby.get(x, ()):
                n, m = len(c & moby[x]), len(main & moby[x])
                share = m / max(4, len(main))
                v = min(.6 + .2 * n, 1.5) if n >= 2 else 0
                if m >= 2: v += 2.5 * share
                near[w, p][x] += v
    everyday = {}
    for (w, p), c in near.items():
        top = sorted((-v * (1 + .15 * (z(x) - 3)), x) for x, v in c.items() if v >= 1.6 and x != w and stem(x) != stem(w))[:26]
        if top: everyday.setdefault(w, {})[p] = ' '.join(x for _, x in top)
    dump(CACHE / 'everyday.json', everyday)

    # --- shelves
    def by_author(names, top=2.6, cap=500):
        out = {}
        for w, hs in web.items():
            if not re.fullmatch(r"[a-z][a-z'-]{2,}", w) or not 0.9 <= z(w) <= top: continue
            for h in hs:
                for s in h:
                    for q, who in s.get('q', []):
                        # keep only quotations that really contain the word
                        if who in names and len(q) < 200 and re.search(rf'\b{re.escape(w[:max(4, len(w) - 2)])}', q, re.I) and w not in out \
                                and not re.match(r'(of |See |imp|Same as)', s['d']) and len(s['d']) > 11:
                            out[w] = [w, clean_gloss(s['d'])[:220], q, who]
        rows = sorted(out.values())
        return rows if len(rows) <= cap else [rows[i * len(rows) // cap] for i in range(cap)]
    cur = lambda a: [[g['w'], g['d'], g['b']] for g in sorted(gloss.values(), key=lambda g: g['w']) if g['a'] == a]
    shelves = [
        dict(id='mccarthy', name='Cormac McCarthy', kind='c', rows=cur('M')),
        dict(id='faulkner', name='William Faulkner', kind='c', rows=cur('F')),
        dict(id='melville', name='Herman Melville', kind='q', rows=novel_rows['H']),
        dict(id='joyce', name='James Joyce', kind='q', rows=novel_rows['J']),
        dict(id='king-james', name='The King James Bible', kind='q', rows=sorted(bible_rows.values())),
        dict(id='old-words', name='The old small words', kind='c', rows=cur('O')),
        dict(id='shakespeare', name='Shakespeare', kind='q', rows=by_author({'Shakespeare'})),
        dict(id='romantics', name='The Romantic poets', kind='q',
             rows=by_author({'Wordsworth', 'Coleridge', 'Byron', 'Keats', 'Shelley', 'Blake', 'Southey', 'Burns'}, 3.3)),
        dict(id='milton', name='Milton', kind='q', rows=by_author({'Milton'})),
        dict(id='chaucer-spenser', name='Chaucer and Spenser', kind='q', rows=by_author({'Chaucer', 'Spenser'})),
    ]
    dump(OUT / 'shelves.json', shelves)
    idx = dict(d=shard(ent, 'd', 900_000), w=shard(writer, 'w', 900_000), n=len(ent))
    idx['v'] = hashlib.sha1(b''.join(p.read_bytes() for p in sorted(OUT.rglob('*.json')))).hexdigest()[:10]
    dump(OUT / 'index.json', idx)
    print(len(ent), 'entries', len(idx['d']), 'shards;', len(writer), 'plain words', len(idx['w']), 'shards')
    for s in shelves: print(' ', s['name'], len(s['rows']))


if __name__ == '__main__':
    main()
