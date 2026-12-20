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
    shutil.copytree(ASSETS,out/'notice-assets')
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
    (out/'scripts').mkdir(exist_ok=True)
    publish_documents(ROOT,out,records)
    reader=reader_markup(ROOT,records)
    homepage=out/'index.html'
    html=homepage.read_text(encoding='utf-8')
    html=html.replace('${r.description} ${r.source}', '${r.description} ${r.keywords||""} ${r.source}')
    html=html.replace('View the Second Schedule in the supplied JP Act, PDF page 24.', 'Open the official one-page annual report form from the Second Schedule.')
    decoder=json.JSONDecoder()
    for prefix in ['window.GIA_APPROVED_KB=','const GIA_KNOWLEDGE_V2=']:
        start=html.find(prefix)
        if start<0:
            raise ValueError('Expected Gia knowledge dataset missing: '+prefix)
        pos=start+len(prefix)
        data,end=decoder.raw_decode(html[pos:])
        def restricted_entry(item):
            if not isinstance(item,dict):return False
            return ('jp qualifying training manual' in str(item.get('title','')).lower()
                    or 'jp qualifying training manual' in str(item.get('document','')).lower()
                    or 'jp-training-manual' in str(item.get('resourceId','')).lower()
                    or 'manual.pdf' in str(item.get('url','')).lower()
                    or str(item.get('documentId','')).lower()=='jp-training-manual')
        if isinstance(data,dict):
            for key,value in list(data.items()):
                if isinstance(value,list):data[key]=[item for item in value if not restricted_entry(item)]
            # Remove manual document metadata and all page excerpts from Gia.
            for key in ['documents','resourceCatalogue','sources','evidence']:
                if isinstance(data.get(key),list):
                    data[key]=[item for item in data[key] if not restricted_entry(item)]
            if prefix=='window.GIA_APPROVED_KB=':
                data['resourceCatalogue']=resources_for_gia(records,data.get('resourceCatalogue',[]))
        elif isinstance(data,list):
            data=[item for item in data if not restricted_entry(item)]
        html=html[:pos]+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\\\u003c')+html[pos+end:]
    # Remove manual promotional controls and references from the public UI.
    html=re.sub(r'<button[^>]*jp-training-manual[^>]*>.*?</button>','',html,flags=re.I|re.S)
    html=html.replace('Ask plain-language questions across the 200-page JP Qualifying Training Manual and the core JP Act, Jurisdiction Act, Official Seals Regulations and Bail Act. Gia cites the document and page used.','Ask questions about publicly available JP legislation and official resources. Always check current amendments with the issuing authority.')
    html=html.replace('JP Qualifying Training Manual','JP legal resources')
    homepage.write_text(html,encoding='utf-8')
    # Restore the HJPA logo in browser tabs using the same verified local image as the header.
    favicon='notice-assets/site-images/78326aac0c092349df10.png'
    homepage=out/'index.html'
    html=homepage.read_text(encoding='utf-8')
    icon_tags='<link rel="icon" type="image/png" href="/'+favicon+'?v=hjpa-20261122"><link rel="shortcut icon" href="/'+favicon+'?v=hjpa-20261122"><link rel="apple-touch-icon" href="/'+favicon+'?v=hjpa-20261122">'
    # Replace old icon declarations so browsers do not select a stale favicon.
    html=re.sub(r'<link\\b[^>]*\\brel\\s*=\\s*["\\\'](?:shortcut icon|icon|apple-touch-icon)["\\\'][^>]*>', '', html, flags=re.I)
    html=html.replace('</head>',icon_tags+'</head>',1)
    html=html.replace('</head>','<link rel="stylesheet" href="/reader/viewer.css"></head>',1)
    html=html.replace('</body>',reader+'</body>',1)
    homepage.write_text(html,encoding='utf-8')
    render_library(ROOT,out,records,reader)
    # Direct Beginning Concepts service enquiries to its business email, not WhatsApp.
    from urllib.parse import urlencode
    business_email='beginningconcepts.org@gmail.com'
    contact_links={
      'https://wa.me/18765029756?text=I%20would%20like%20to%20report%20an%20issue%20with%20the%20HJPA%20website.': 'mailto:'+business_email+'?'+urlencode({'subject':'HJPA website — report an issue','body':'Hello Beginning Concepts,\\n\\nI would like to report the following issue on the Hanover JPA website:\\n\\nPage/link:\\nIssue:\\n\\nThank you.'}),
      'https://wa.me/18765029756?text=Hi%2C%20I%20would%20like%20a%20website%20like%20the%20HJPA%20website.': 'mailto:'+business_email+'?'+urlencode({'subject':'Website enquiry — Beginning Concepts','body':'Hello Beginning Concepts,\\n\\nI would like to enquire about a website similar to the Hanover JPA website for my organisation.\\n\\nOrganisation:\\nContact details:\\nRequirements:\\n\\nThank you.'}),
    }
    current=homepage.read_text(encoding='utf-8')
    for old,new in contact_links.items():
        current=current.replace(old,new.replace('&','&amp;'))
        current=current.replace(old.replace('&','&amp;'),new.replace('&','&amp;'))
    homepage.write_text(current,encoding='utf-8')
    # Add a nonfloating navigation link without changing existing page structure.
    homepage.write_text(homepage.read_text(encoding='utf-8').replace('</body>','<div style="text-align:center;padding:18px 12px 95px;background:#0c1c32"><a href="/documents.html" style="color:#f2d789;font:700 15px system-ui;text-decoration:underline">Browse Laws, Forms &amp; PDF Library</a></div></body>',1),encoding='utf-8')
    # Publish real, directly addressable pages instead of one giant scroll.
    # Each page retains the original design, interactive scripts and Gia.
    page_sections={
      'index.html':[],
      'leadership.html':['leadership','milestones'],
      'services.html':['services'],
      'annual-report.html':['annual-report'],
      'resources.html':['resources'],
      'find-services.html':['justice-services'],
      'gallery.html':['gallery'],
      'memorials.html':['memorials'],
      'media.html':['media'],
      'justice-centre.html':['centre'],
      'faq.html':['faq'],
    }
    anchor_pages={'home':'index.html','become-jp':'services.html','notice-board':'index.html',
      'leadership':'leadership.html','milestones':'leadership.html','services':'services.html',
      'annual-report':'annual-report.html','resources':'resources.html','justice-services':'find-services.html',
      'gallery':'gallery.html','memorials':'memorials.html','media':'media.html',
      'centre':'justice-centre.html','faq':'faq.html'}
    base_html=homepage.read_text(encoding='utf-8')
    for filename,visible in page_sections.items():
        page=base_html
        for anchor,target in anchor_pages.items():
            page=page.replace('href="#'+anchor+'"','href="/'+target+('#'+anchor if anchor in {'become-jp','notice-board','milestones'} else '')+'"')
        # Hide every other main section while keeping all interactive widgets loaded.
        # The homepage displays its hero and quick-access content only.
        selectors=['main > section.section','main > section.justice-directory','main > section.memorial-section','main > section.navy-section']
        css='main > section:not(.hero){display:none!important}'
        if filename!='index.html':css+='main > section.hero{display:none!important}'
        for section_id in visible:
            css+='main > section#'+section_id+'{display:block!important}'
        # Only show the original main content of this page; header/footer remain.
        page=page.replace('</head>','<style id="hjpa-multipage">'+css+'</style></head>',1)
        if filename!='index.html':
            page=page.replace('<main id="home">','<main id="home"><div style="padding:22px max(16px,5vw);background:#10243e;color:#e8d486;font:700 14px system-ui"><a href="/" style="color:inherit">← Home</a> / '+filename.replace('.html','').replace('-',' ').title()+'</div>',1)
        (out/filename).write_text(page,encoding='utf-8')
    # Make document library a first-class page in the existing navigation.
    for filename in page_sections:
        p=out/filename
        markup=p.read_text(encoding='utf-8')
        markup=markup.replace('</nav>','<a href="/documents.html">Laws &amp; Forms</a></nav>',1)
        p.write_text(markup,encoding='utf-8')
    # Do not repeat the resource library promotional footer on every page.
    for filename in page_sections:
        if filename=='index.html':continue
        p=out/filename
        markup=p.read_text(encoding='utf-8')
        markup=re.sub(r'<div style="text-align:center;padding:18px 12px 95px;background:#0c1c32"><a href="/documents.html".*?</div>','',markup,flags=re.S)
        p.write_text(markup,encoding='utf-8')
    # Responsive safeguards: no viewport overflow and clear focus indicators.
    responsive='''<style id="hjpa-responsive-guard">html,body{max-width:100%;overflow-x:clip}img,video,iframe,svg{max-width:100%}img{height:auto}a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #e8d486;outline-offset:3px}@media(max-width:767px){.wrap{max-width:100%;padding-left:16px;padding-right:16px}.section{padding-top:45px;padding-bottom:45px}.section-head{min-width:0}h1,h2,h3,p{overflow-wrap:break-word}.menu.open{max-height:calc(100dvh - 80px);overflow-y:auto;overscroll-behavior:contain}}@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto!important}*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important}}</style>'''
    for filename in page_sections:
        p=out/filename
        markup=p.read_text(encoding='utf-8').replace('</head>',responsive+'</head>',1)
        p.write_text(markup,encoding='utf-8')
    # Fail publishing if key local assets are missing.
    for required in [favicon,'scripts/hjpa-document-reader.js']:
        if not (out/required).is_file():
            raise FileNotFoundError('Required published asset missing: '+required)
    (out/'.nojekyll').touch()
    print(f'Built {len(notices)} posters and {len(slides)} slideshow images into _site')
if __name__=='__main__':main()
