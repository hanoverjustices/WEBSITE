"""Generate both indexes and a deployable allowlisted site. Originals stay untouched."""
from pathlib import Path
from PIL import Image, ImageOps
import hashlib,json,re,subprocess,shutil,datetime,sys,urllib.request
from urllib.parse import quote
from justice_library import publish_documents, resources_for_gia, reader_markup, render_library
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'notice-assets'
EXT={'.jpg','.jpeg','.png','.webp'}
def added(path):
    result=subprocess.run(['git','log','--no-renames','--diff-filter=A','--format=%ct','--',str(path.relative_to(ROOT))],cwd=ROOT,text=True,capture_output=True)
    times=[int(t) for t in result.stdout.splitlines() if t.isdigit()]
    return min(times) if times else 0

def scan(folder,posters=False):
    rows=[]
    for p in sorted((ROOT/folder).iterdir()):
        if p.suffix.lower() not in EXT:continue
        if p.is_symlink() or not p.is_file():raise ValueError('Only regular image files are supported: '+p.name)
        date=None
        if posters:
            m=re.fullmatch(r'(\d{4}-\d{2}-\d{2}|undated)__(.+)',p.stem)
            if not m:raise ValueError('Rename poster using YYYY-MM-DD__title or undated__title: '+p.name)
            if m[1]!='undated':date=datetime.date.fromisoformat(m[1]).isoformat()
            title=m[2].replace('-',' ').replace('_',' ')
        else:title=p.stem.replace('-',' ').replace('_',' ')
        data=p.read_bytes();digest=hashlib.sha256(data).hexdigest()[:16]
        with Image.open(p) as im:
            im.load();preview=ImageOps.exif_transpose(im).convert('RGB');preview.thumbnail((1100,1700) if posters else (1920,1440))
            name=f'{"poster" if posters else "slide"}-{digest}.webp';preview.save(ASSETS/'generated'/name,'WEBP',quality=88)
        row={'id':hashlib.sha256(p.name.encode()).hexdigest()[:16],'title':title,'filename':p.name,'date':date,'added':added(p),'image':f'notice-assets/generated/{name}','original':quote(folder+'/'+p.name,safe='/')+'?v='+digest}
        rows.append(row)
    # Recent first; simultaneous migrations use event date descending then filename ascending.
    rows.sort(key=lambda r:r['filename'].casefold())
    rows.sort(key=lambda r:r['date'] or '',reverse=True)
    rows.sort(key=lambda r:r['added'],reverse=True)
    return rows

def main():
    generated=ASSETS/'generated'
    if generated.exists():shutil.rmtree(generated)
    generated.mkdir(parents=True)
    notices=scan('announcements',True);slides=scan('homepage-slideshow')
    content={'notices':notices,'slides':slides}
    for filename,data in [('announcements-index.json',notices),('slideshow-index.json',slides)]:
        (ASSETS/filename).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    (ASSETS/'content.js').write_text('window.HJPA_CONTENT='+json.dumps(content,ensure_ascii=False).replace('<','\\u003c')+';\n')
    out=ROOT/'_site'
    if out.exists():shutil.rmtree(out)
    out.mkdir()
    for name in ['index.html','CNAME']:shutil.copyfile(ROOT/name,out/name)
    (out/'arcade').mkdir()
    shutil.copyfile(ROOT/'arcade'/'index.html',out/'arcade'/'index.html')
    shutil.copytree(ASSETS,out/'notice-assets',ignore=shutil.ignore_patterns('gia-documents'))
    # The homepage references historical images through notice-assets/site-images/.
    # Keep the original URLs intact by packaging existing root-level source images.
    site_images=out/'notice-assets'/'site-images'
    site_images.mkdir(parents=True,exist_ok=True)
    for p in ROOT.iterdir():
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in EXT:
            shutil.copyfile(p,site_images/p.name)
    for folder in ['announcements','homepage-slideshow']:
        (out/folder).mkdir()
        for p in (ROOT/folder).iterdir():
            if p.suffix.lower() in EXT:shutil.copyfile(p,out/folder/p.name)
    records=json.loads((ROOT/'documents/catalogue.json').read_text(encoding='utf-8'))
    service_forms=json.loads((ROOT/'documents/service-forms.json').read_text(encoding='utf-8'))
    (out/'scripts').mkdir(exist_ok=True)
    publish_documents(ROOT,out,records,service_forms)
    reader=reader_markup(ROOT,records)
    html=(ROOT/'index.html').read_text(encoding='utf-8')
    prefix='window.GIA_APPROVED_KB='
    pos=html.index(prefix)+len(prefix)
    knowledge,length=json.JSONDecoder().raw_decode(html[pos:])
    knowledge['resourceCatalogue']=resources_for_gia(records,knowledge['resourceCatalogue'])
    payload=json.dumps(knowledge,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    html=html[:pos]+payload+html[pos+length:]
    favicon='notice-assets/site-images/78326aac0c092349df10.png'
    html=re.sub(r'<link\b[^>]*\brel\s*=\s*["\'](?:shortcut icon|icon|apple-touch-icon)["\'][^>]*>', '', html, flags=re.I)
    html=html.replace('</head>',f'<link rel="icon" href="/{favicon}"><link rel="apple-touch-icon" href="/{favicon}"><link rel="stylesheet" href="/reader/viewer.css"></head>',1)
    html=html.replace('<body>','<body class="hjpa-multipage">',1)

    pages={
        'index.html': ('Home', ['home']),
        'services.html': ('JP services', ['services']),
        'annual-report.html': ('JP annual report', ['annual-report']),
        'documents.html': ('JP law library', ['library']),
        'jp-listings.html': ('Find a Justice of the Peace', ['jp-listings']),
        'find-services.html': ('Justice services map', ['justice-services']),
        'justice-centre.html': ('Hanover Justice Centre', ['centre']),
        'leadership.html': ('Leadership', ['leadership','milestones']),
        'gallery.html': ('Photo gallery', ['gallery']),
        'memorials.html': ('In memoriam', ['memorials']),
        'media.html': ('Media', ['media']),
        'faq.html': ('Common questions', ['faq']),
    }
    routes={section:'/'+name for name,(_,sections) in pages.items() for section in sections}
    routes.update({'resources':'/documents.html','become-jp':'/services.html#become-jp',
                   'notice-board':'/index.html#notice-board','milestones':'/leadership.html#milestones'})
    for section,url in routes.items():
        html=html.replace(f'href="#{section}"',f'href="{url}"')
    route_data=json.dumps(routes,separators=(',',':'))
    html=html.replace('</head>','<script id="hjpa-section-urls" type="application/json">'+route_data+'</script></head>',1)
    main_tag='<main id="page-content" tabindex="-1">'
    before,rest=html.split(main_tag,1)
    main,after=rest.split('</main>',1)
    marked=re.split(r'<!-- HJPA page: ([\w-]+) -->',main)
    sections=dict(zip(marked[1::2],marked[2::2],strict=True))
    sections['library']=render_library(ROOT,records)
    if marked[0].strip() or set(sections)!={key for _,keys in pages.values() for key in keys}:
        raise ValueError('Each section of the source must belong to a published page')
    for filename,(name,keys) in pages.items():
        content='\n'.join(sections[key].strip() for key in keys)
        head=before
        if filename!='index.html':
            head=re.sub(r'<title>.*?</title>',f'<title>{name} | Hanover Justices of the Peace Association</title>',head,count=1,flags=re.S)
            if filename=='documents.html':
                head=head.replace('</head>','<link rel="stylesheet" href="/reader/library.css"></head>',1)
            else:
                content=re.sub(r'<h2([^>]*)>(.*?)</h2>',r'<h1 class="page-heading"\1>\2</h1>',content,count=1,flags=re.S)
            content=f'<nav aria-label="Breadcrumb" class="page-crumb"><a href="/index.html">Home</a><span aria-hidden="true">/</span><span aria-current="page">{name}</span></nav>\n'+content
        page_forms=[form for form in service_forms if form['servicePage']==filename]
        page_reader=reader_markup(ROOT,[*records,*page_forms]) if page_forms else reader
        page=head+main_tag+content+'</main>'+after.replace('</body>',page_reader+'</body>',1)
        (out/filename).write_text(page,encoding='utf-8')
    # Old Resource Centre bookmarks keep their document and page parameters.
    legacy='''<!doctype html><html lang="en-JM"><head><meta charset="utf-8"><title>JP law library</title>
<link rel="canonical" href="https://hanoverjpa.com/documents.html"><script>location.replace('/documents.html'+location.search+location.hash);</script>
<noscript><meta http-equiv="refresh" content="0;url=/documents.html"></noscript></head>
<body><a href="/documents.html">Open the JP law library</a></body></html>'''
    (out/'resources.html').write_text(legacy,encoding='utf-8')
    # Publish the same install controls and sponsor credit across all visitor pages.
    manifest = {
        'id': '/', 'name': 'Hanover Justices of the Peace Association',
        'short_name': 'Hanover JPA', 'start_url': '/', 'scope': '/',
        'display': 'standalone', 'background_color': '#070707', 'theme_color': '#070707',
        'icons': []
    }
    with Image.open(out/favicon) as source:
        for size in (192, 512):
            name = f'notice-assets/hjpa-{size}.png'
            icon = ImageOps.pad(source.convert('RGBA'), (size, size), color=(0,0,0,0))
            icon.save(out/name)
            manifest['icons'].append({'src': '/'+name, 'sizes': f'{size}x{size}', 'type': 'image/png'})
    (out/'manifest.webmanifest').write_text(json.dumps(manifest))
    shutil.copyfile(ROOT/'sw.js', out/'sw.js')
    sponsor = re.search(r'<a id="bc-sponsor-credit".*?</a>', html, re.S).group()
    controls = ('<div class="hjpa-page-end"><button type="button" class="hjpa-install" hidden>'
                '<img src="/notice-assets/hjpa-192.png" alt="" width="44" height="44"><strong>Hanover JPA</strong>'
                '<span class="install-action">Install app</span></button>'+sponsor+'</div>')
    css_version = hashlib.sha256((out/'notice-assets/app.css').read_bytes()).hexdigest()[:12]
    arcade_revision = hashlib.sha256((out/'arcade/index.html').read_bytes()).hexdigest()[:12]
    nav_file = out/'notice-assets/navigation.js'
    nav_file.write_text(nav_file.read_text().replace('href="/arcade/"', f'href="/arcade/?v={arcade_revision}"'))
    for filename in pages:
        path = out/filename
        page = path.read_text().replace(sponsor, '').replace('/notice-assets/navigation.js"', f'/notice-assets/navigation.js?v={arcade_revision}"').replace('href="/arcade/"', f'href="/arcade/?v={arcade_revision}"')
        page = page.replace('</head>', '<link rel="manifest" href="/manifest.webmanifest">'
                            f'<link rel="stylesheet" href="/notice-assets/app.css?v={css_version}">'
                            '<script defer src="/notice-assets/app.js"></script></head>', 1)
        page = page.replace('<a class="site-menu-home"', '<a class="site-menu-home" href="/documents.html">Law Library</a><a class="site-menu-home"', 1)
        page = page.replace('</footer>', controls+'</footer>', 1)
        path.write_text(page)
    # Fail publishing if key local assets are missing.
    for required in [favicon,'scripts/hjpa-document-reader.js','arcade/index.html']:
        if not (out/required).is_file():
            raise FileNotFoundError('Required published asset missing: '+required)
    (out/'.nojekyll').touch()
    print(f'Built {len(notices)} posters and {len(slides)} slideshow images into _site')
if __name__=='__main__':main()
