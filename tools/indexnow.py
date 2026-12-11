"""
Tells search engines (Bing, Yandex, Seznam, Naver and others that share IndexNow) which pages
changed, so they crawl them within hours instead of waiting to find them. Google does not take
IndexNow; it reads sitemap.xml.

The key is not a secret: IndexNow checks that we own the site by fetching the key file at the top
of the site (KEY_FILE below), so keep that file. One request takes up to 10,000 addresses.

    python tools/indexnow.py --changed <commit before> <commit after>   # the pages a push changed
    python tools/indexnow.py --all                                      # every page in sitemap.xml
    add --dry-run to print the addresses without sending them

.github/workflows/indexnow.yml runs the first form after each push to main.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://arjavtongia.github.io/swadhyay/'
HOST = 'arjavtongia.github.io'
KEY = '883a38fcc700f1d5ee558bc4781a1242'
KEY_FILE = SITE + KEY + '.txt'
ENDPOINT = 'https://api.indexnow.org/indexnow'
MAX_URLS = 10_000


def url_of(path):
    """The address a changed file is served at, or None if it is not a page people search for."""
    path = path.replace('\\', '/')
    if path == 'index.html':
        return SITE
    if not (path.startswith('read/') and path.endswith('.html')):
        return None
    if path.endswith('/index.html'):
        return SITE + path[:-len('index.html')]
    return SITE + path


def changed_urls(before, after):
    """Pages added, changed or removed between two commits (a removed page tells engines to drop it)."""
    out = subprocess.run(['git', 'diff', '--name-only', '--no-renames', before, after],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    urls = [url_of(p) for p in out.splitlines()]
    return sorted({u for u in urls if u})


def all_urls():
    with open(os.path.join(ROOT, 'sitemap.xml'), encoding='utf-8') as f:
        return re.findall(r'<loc>([^<]+)</loc>', f.read())


def wait_until_live(url, tries=20, pause=30):
    """GitHub Pages publishes a minute or two after a push; send only once the site serves the key."""
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                if r.status == 200 and r.read().decode().strip() == KEY:
                    return True
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(pause)
    return False


def submit(urls):
    body = json.dumps({'host': HOST, 'key': KEY, 'keyLocation': KEY_FILE, 'urlList': urls}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Content-Type': 'application/json; charset=utf-8'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode(errors='replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors='replace')


def main():
    args = sys.argv[1:]
    dry = '--dry-run' in args
    if '--all' in args:
        urls = all_urls()
    elif '--changed' in args:
        i = args.index('--changed')
        urls = changed_urls(args[i + 1], args[i + 2])
    else:
        sys.exit(__doc__)
    if not urls:
        print('No pages changed; nothing to send.')
        return
    print(f'{len(urls)} pages:')
    for u in urls[:20]:
        print('  ' + u)
    if len(urls) > 20:
        print(f'  … and {len(urls) - 20} more')
    if dry:
        return
    # The workflow first waits for GitHub Pages to finish building this commit; this makes sure the
    # key file itself is served before IndexNow tries to fetch it.
    if not wait_until_live(KEY_FILE):
        sys.exit(f'The key file {KEY_FILE} is not being served; not sending.')
    for start in range(0, len(urls), MAX_URLS):
        status, text = submit(urls[start:start + MAX_URLS])
        # 200: received. 202: received, key still being checked. Anything else is a problem.
        print(f'IndexNow answered {status} {text[:300]}')
        if status not in (200, 202):
            sys.exit(1)


if __name__ == '__main__':
    main()
