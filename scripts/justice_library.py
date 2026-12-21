"""Build the public document catalogue and connect the existing site to its reader."""
from html import escape
import hashlib
import json
from pathlib import Path
import shutil
from urllib.parse import urlsplit


def check_documents(root, records):
    ids = set()
    paths = set()
    for entry in records:
        doc_id, path = entry['id'], entry['url']
        directory = {'law': '/documents/justice/', 'form': '/documents/services/'}.get(entry['type'])
        if doc_id in ids or path in paths or not directory or not path.startswith(directory):
            raise ValueError(f'Duplicate or invalid document: {doc_id}')
        ids.add(doc_id)
        paths.add(path)
        file = root / path.lstrip('/')
        data = file.read_bytes()
        if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-8192:] or entry['pages'] < 1:
            raise ValueError(f'Invalid reading copy: {file.name}')
        if hashlib.sha256(data).hexdigest() != entry['sha256'] or len(data) != entry['bytes']:
            raise ValueError(f'Catalogue and PDF differ: {file.name}')


def publish_documents(root, out, laws, service_forms):
    if any(row['type'] != 'law' for row in laws):
        raise ValueError('The public law catalogue accepts legislation only')
    if any(row['type'] != 'form' for row in service_forms):
        raise ValueError('Expected a service form')
    records = [*laws, *service_forms]
    check_documents(root, records)
    (out / 'documents').mkdir(exist_ok=True)
    shutil.copyfile(root / 'documents/catalogue.json', out / 'documents/catalogue.json')
    shutil.copytree(root / 'reader', out / 'reader', ignore=shutil.ignore_patterns('dialog.html', 'library.html'))
    for entry in records:
        relative = entry['url'].lstrip('/')
        source = root / relative
        for path in [relative, *[alias.lstrip('/') for alias in entry.get('aliases', [])]]:
            dest = out / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Keep supplied editions' original pages at their historic source URLs.
            original = urlsplit(entry.get('original', '')).path.lstrip('/')
            if original == path and (root / path).is_file():
                shutil.copyfile(root / path, dest)
            else:
                shutil.copyfile(source, dest)
    shutil.copyfile(root / 'scripts/hjpa-document-reader.js', out / 'scripts/hjpa-document-reader.js')


def resources_for_gia(records, old):
    prior = {row['id']:row for row in old}
    result = []
    for entry in records:
        item = dict(prior.get(entry['id'], {}))
        item.update(id=entry['id'], title=entry['title'], type='pdf', category=entry['type'],
                    filename=Path(entry['url']).name, source=entry['publisher'],
                    url=entry['url'], localURL=entry['url'], downloadURL=entry['url'],
                    embed=entry['url'], page=1, externalOnly=False, unavailable=False,
                    description=entry.get('edition', entry['group']), year='',
                    originalURL=entry.get('sourceUrl') or entry.get('original') or entry['url'],
                    copyStatus='Hosted by Hanover JPA', currentness=entry.get('edition', 'Check the issuing authority for later amendments.'),
                    keywords=entry.get('keywords',''))
        result.append(item)
    return result


def reader_markup(root, records):
    public = [{k:v for k,v in row.items() if k not in ('bytes','sha256')} for row in records]
    payload = json.dumps(public, ensure_ascii=False, separators=(',',':')).replace('<', r'\u003c')
    return ((root / 'reader/dialog.html').read_text() +
            '<script type="application/json" id="hjpa-library-data">'+ payload +'</script>'
            '<script defer src="/reader/viewer.js"></script>'
            '<script defer src="/scripts/hjpa-document-reader.js"></script>')


def render_library(root, out, records, markup):
    cards = []
    for row in records:
        title, group = escape(row['title']), escape(row['group'])
        pages = f"{row['pages']} page" + ('s' if row['pages'] != 1 else '')
        if row['id'] == 'seals-act':
            pages += ' · Repealed Act'
        elif row['id'] == 'bail-regs':
            pages += ' · 2001 edition'
        cards.append(f'<a class="document-card" data-id="{escape(row["id"])}" href="{escape(row["url"])}">'
                     f'<span class="subject">{group}</span><strong>{title}</strong><small>{pages}</small></a>')
    subjects = sorted({r['group'] for r in records})
    page = (root / 'reader/library.html').read_text()
    page = page.replace('<!-- READER_STYLES -->','<link rel="stylesheet" href="/reader/viewer.css">')
    page = page.replace('<!-- READER -->',markup).replace('<!-- CARDS -->','\n'.join(cards))
    page = page.replace('<!-- COUNT -->',str(len(cards)))
    page = page.replace('<!-- SUBJECTS -->',''.join(f'<option>{escape(s)}</option>' for s in subjects))
    (out / 'documents.html').write_text(page, encoding='utf-8')
