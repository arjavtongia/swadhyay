"""
Checks the site for the mistakes that break it quietly: a text the list points to that is not there,
a link or picture to nowhere, a common question whose verse has moved, a file the offline list names
but the repository lacks, or web pages in read/ left behind the texts.

    python tools/check_site.py                    # everything
    python tools/check_site.py --base origin/main # also: did the offline list change without VERSION?

It prints each problem and exits with 1 if there are any, so the check on GitHub (.github/workflows/
check.yml) fails and says what to fix. The JavaScript side (drawings named in the pictures, interface
words in both languages, the Ask search) is checked by tools/check_js.mjs.
"""
import filecmp
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pages  # noqa: E402  (same folder; its parse_book() reads texts as the app does)

ROOT = build_pages.ROOT
problems = []


def problem(where, what):
    problems.append(f'{where}: {what}')


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def exists(path):
    return os.path.isfile(os.path.join(ROOT, path))


def load_json(path):
    try:
        with open(os.path.join(ROOT, path), encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        problem(path, 'file is missing')
    except json.JSONDecodeError as e:
        problem(path, f'not valid JSON: {e}')
    return None


def check_json_files():
    """Every JSON file the app or the server reads must parse."""
    files = ['manifest.webmanifest'] + [rel(p) for p in glob.glob(os.path.join(ROOT, 'content', '**', '*.json'), recursive=True)]
    files += [rel(p) for p in glob.glob(os.path.join(ROOT, 'ask-index', 'v2', '**', '*.json'), recursive=True)]
    for f in files:
        load_json(f)


def check_books(books, categories):
    cats = {c['id'] for c in categories}
    seen = set()
    for i, b in enumerate(books):
        where = f'content/books.json #{i + 1} ({b.get("id", "?")})'
        for field in ('id', 'file', 'category', 'title', 'unit', 'source'):
            if field not in b:
                problem(where, f'has no "{field}"')
        bid = b.get('id', '')
        if bid in seen:
            problem(where, 'the same id is used twice')
        seen.add(bid)
        if not re.fullmatch(r'[a-z0-9-]+', bid):
            problem(where, 'id must be small letters, digits and hyphens (it is part of web addresses)')
        if b.get('category') not in cats:
            problem(where, f'category "{b.get("category")}" is not in content/categories.json')
        if b.get('file') and not exists(b['file']):
            problem(where, f'{b["file"]} does not exist')
        for t in ('title', 'unit'):
            if isinstance(b.get(t), dict) and not (b[t].get('hi') and b[t].get('en')):
                problem(where, f'"{t}" needs both "hi" and "en"')
        if b.get('cover') and not exists(b['cover']):
            problem(where, f'cover picture {b["cover"]} does not exist')
    listed = {b.get('file') for b in books}
    for p in glob.glob(os.path.join(ROOT, 'content', '**', '*.txt'), recursive=True):
        if rel(p) not in listed:
            problem(rel(p), 'is not listed in content/books.json, so the app never shows it')


def check_texts(site):
    """Inside each text: links to other texts, and pictures."""
    for b in site.books:
        if not exists(b.get('file', '')):
            continue
        sections, verses, _ = site.load(b)
        if not verses:
            problem(b['file'], 'has no text')
        for v in verses:
            where = f'{b["file"]} ({b["id"]} #{v["pos"]})'
            for ln in v['links']:
                target = site.by_id.get(ln['book'])
                if not target:
                    problem(where, f'लिंक: to "{ln["book"]}", which is not in content/books.json')
                elif exists(target['file']):
                    n = len(site.load(target)[1])
                    if ln['pos'] > n:
                        problem(where, f'लिंक: to {ln["book"]}/{ln["pos"]}, but that text has {n} parts')
            for img in v['images']:
                if not exists(img['src']):
                    problem(where, f'चित्र: {img["src"]} does not exist')
                if not img['credit'] and '/katha/' in img['src']:
                    problem(where, f'चित्र: {img["src"]} has no credit (photographer and license)')


def check_pictures(site):
    """chitra.json files: the texts they name, the places they point at, the texts their rows open."""
    for path in sorted(glob.glob(os.path.join(ROOT, 'content', '**', 'chitra.json'), recursive=True)):
        data = load_json(rel(path)) or {}
        for bid, pics in data.items():
            book = site.by_id.get(bid)
            if not book:
                problem(rel(path), f'"{bid}" is not in content/books.json')
                continue
            n = len(site.load(book)[1]) if exists(book['file']) else 0
            for pic in pics:
                for at in pic.get('at', []):
                    if not (isinstance(at, int) and 1 <= at <= n):
                        problem(rel(path), f'{bid}: picture "{(pic.get("title") or {}).get("hi", "")}" is at {at}, but the text has {n} parts')
                links = [pic.get('link')] + [it.get('link') for it in pic.get('items', []) if isinstance(it, dict)]
                for link in filter(None, links):
                    target = link.split('/')[0]
                    if target not in site.by_id:
                        problem(rel(path), f'{bid}: link to "{link}", which is not in content/books.json')


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def check_faq(site):
    """Common questions: each source must still be in the verse it points at (as tools/build_ask_index.js set it)."""
    faq = load_json('content/faq.json') or []
    ids = set()
    for item in faq:
        if item.get('id') in ids:
            problem('content/faq.json', f'id "{item.get("id")}" is used twice')
        ids.add(item.get('id'))
        for src in item.get('sources', []):
            where = f'content/faq.json ({item.get("id")})'
            book = site.by_id.get(src.get('book'))
            if not book:
                problem(where, f'source book "{src.get("book")}" is not in content/books.json')
                continue
            verses = site.load(book)[1]
            pos = src.get('pos')
            if not isinstance(pos, int) or not 1 <= pos <= len(verses):
                problem(where, f'source {src.get("book")} has no place {pos}; run node tools/build_ask_index.js')
                continue
            if src.get('find'):
                v = verses[pos - 1]
                text = norm(' '.join(v['lines'] + v['padya'] + v['prose'] + v['proseEn'] + v['moral'] + v['moralEn'] +
                                     [p['text'] for p in v['parts']] + [v['topic'], v['topicEn']]))
                if norm(src['find']) not in text:
                    problem(where, f'"{src["find"]}" is no longer in {src["book"]} #{pos}; run node tools/build_ask_index.js')


def check_other_lists(site):
    audio = load_json('content/audio.json') or {}
    for bid, parts in (audio.get('books') or {}).items():
        if bid not in site.by_id:
            problem('content/audio.json', f'"{bid}" is not in content/books.json')
        for part in parts:
            if not exists(part.get('file', '')):
                problem('content/audio.json', f'{bid}: {part.get("file")} does not exist')
    for bid in (load_json('content/sponsors.json') or {}):
        if bid not in site.by_id:
            problem('content/sponsors.json', f'"{bid}" is not in content/books.json')
    with open(os.path.join(ROOT, 'js', 'app.js'), encoding='utf-8') as f:
        app = f.read()
    fest = re.search(r'const FESTIVALS = \[(.*?)\n  \];', app, re.S)
    for bid in re.findall(r"book: '([^']+)'", fest.group(1) if fest else ''):
        if bid not in site.by_id:
            problem('js/app.js FESTIVALS', f'book "{bid}" is not in content/books.json')


def sw_files(text):
    m = re.search(r'const FILES = \[(.*?)\];', text, re.S)
    return re.findall(r"'([^']+)'", m.group(1)) if m else None


def sw_version(text):
    m = re.search(r"const VERSION = '([^']+)'", text)
    return m.group(1) if m else None


def check_offline_list(base):
    """sw.js: every file it saves must exist (one missing file stops the whole offline save), and a
    change to the list needs a new VERSION, or phones keep the old list."""
    with open(os.path.join(ROOT, 'sw.js'), encoding='utf-8') as f:
        sw = f.read()
    files = sw_files(sw)
    if files is None or not sw_version(sw):
        problem('sw.js', 'could not find FILES or VERSION')
        return
    for f in files:
        if f != './' and not exists(f):
            problem('sw.js', f'FILES names {f}, which does not exist')
    if base:
        try:
            old = subprocess.run(['git', 'show', f'{base}:sw.js'], cwd=ROOT, capture_output=True,
                                 text=True, encoding='utf-8', check=True).stdout
        except (subprocess.CalledProcessError, FileNotFoundError):
            print(f'(could not read sw.js at {base}; skipped the VERSION check)')
            return
        if sorted(sw_files(old) or []) != sorted(files) and sw_version(old) == sw_version(sw):
            problem('sw.js', f'the FILES list changed since {base}, but VERSION is still {sw_version(sw)}; raise it')


def check_pages():
    """read/ and sitemap.xml must be what tools/build_pages.py writes from the texts as they are now."""
    with tempfile.TemporaryDirectory() as tmp:
        build_pages.build(tmp)
        fresh_read, have_read = os.path.join(tmp, 'read'), os.path.join(ROOT, 'read')
        stale = []
        if not os.path.isdir(have_read):
            stale.append('read/ is missing')
        else:
            def walk(a, b, prefix=''):
                cmp = filecmp.dircmp(a, b)
                stale.extend(prefix + x + ' is missing' for x in cmp.left_only)
                stale.extend(prefix + x + ' is left from a removed text' for x in cmp.right_only)
                _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
                stale.extend(prefix + x + ' is out of date' for x in mismatch + errors)
                for d in cmp.common_dirs:
                    walk(os.path.join(a, d), os.path.join(b, d), prefix + d + '/')
            walk(fresh_read, have_read, 'read/')
        if not os.path.isfile(os.path.join(ROOT, 'sitemap.xml')) or \
                not filecmp.cmp(os.path.join(tmp, 'sitemap.xml'), os.path.join(ROOT, 'sitemap.xml'), shallow=False):
            stale.append('sitemap.xml is out of date')
        if not os.path.isfile(os.path.join(ROOT, 'llms.txt')) or \
                not filecmp.cmp(os.path.join(tmp, 'llms.txt'), os.path.join(ROOT, 'llms.txt'), shallow=False):
            stale.append('llms.txt is out of date')
        for s in stale[:10]:
            problem('web pages', s)
        if stale:
            problem('web pages', f'{len(stale)} in all; run python tools/build_pages.py and commit read/, sitemap.xml and llms.txt')


def main():
    base = None
    if '--base' in sys.argv:
        base = sys.argv[sys.argv.index('--base') + 1]
    site = build_pages.Site()
    check_json_files()
    check_books(site.books, site.categories)
    check_texts(site)
    check_pictures(site)
    check_faq(site)
    check_other_lists(site)
    check_offline_list(base)
    check_pages()
    if problems:
        print(f'{len(problems)} problem(s):')
        for p in problems:
            print(' -', p)
        sys.exit(1)
    print(f'All good: {len(site.books)} texts, their links, pictures, common questions, the offline list and the web pages.')


if __name__ == '__main__':
    main()
