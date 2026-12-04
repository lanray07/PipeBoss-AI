"""Create a portable offline gallery for the verified CPP screenshot review plan."""
import argparse
import json
from pathlib import Path


def make_gallery(root):
    plan = json.loads((root / 'custom-product-pages-plan.json').read_text(encoding='utf-8-sig'))
    prepared = []
    for locale in plan['locales']:
        if not locale['pages']:
            continue
        for page in locale['pages']:
            for rows in page['assets'].values():
                for row in rows:
                    row['path'] = Path(row['path']).relative_to(root).as_posix()
        prepared.append(locale)
    payload = json.dumps(prepared, ensure_ascii=False).replace('<', '\\u003c')
    document = '''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PipeBoss AI — localized screenshot review</title>
<style>
:root{font-family:system-ui,sans-serif;color:#10283f;background:#edf5fc;color-scheme:light}
body{max-width:1480px;margin:auto;padding:28px}header{border-top:5px solid #f97316;padding-top:14px}
h1{font-size:clamp(24px,4vw,40px);margin:0}p{line-height:1.5}.notice{border-left:4px solid #f97316;padding:12px;background:white}
.controls{display:flex;gap:18px;flex-wrap:wrap;margin:24px 0}label{display:grid;gap:6px;font-weight:650}
select{font:inherit;padding:10px;border:1px solid #afc6da;border-radius:7px;background:white;max-width:94vw}
#screens{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}figure{margin:0;background:white;border:1px solid #d3e2ee;border-radius:9px;overflow:hidden}
figcaption{padding:12px;font-weight:650}img{display:block;width:100%;height:auto}a{color:#175c9d}#status{font-weight:650}
@media(max-width:720px){body{padding:16px}#screens{grid-template-columns:1fr}}
</style><header><h1>PipeBoss AI</h1><p>Localized screenshots · custom product page review</p></header>
<p class="notice">Review assets only. Technically verified non-Duo images may be staged in unsubmitted custom-page drafts. Translated interfaces require language and plumbing-safety review and inclusion in the app release before submission. This gallery does not submit or publish anything.</p>
<p>__COVERAGE__</p>
<div class="controls"><label for="locale">Store locale<select id="locale" aria-label="Store locale"></select></label><label for="page">Page intent<select id="page" aria-label="Page intent"></select></label><label for="display">Display<select id="display" aria-label="Display"></select></label></div>
<p id="status" role="status"></p><main id="screens"></main>
<h2>Promotional text draft</h2><p id="promo" dir="auto"></p>
<script>
const data=__DATA__;
const locale=document.getElementById('locale'),page=document.getElementById('page'),display=document.getElementById('display');
const labels={APP_IPHONE_65:'iPhone 6.5-inch',APP_IPHONE_67:'iPhone 6.7-inch',APP_IPAD_PRO_3GEN_129:'iPad 12.9-inch',APP_IPHONE_DUO:'Duo composition — iPhone/iPad sources'};
function options(control,values){control.replaceChildren(...values.map(([value,label])=>{const o=document.createElement('option');o.value=value;o.textContent=label;return o}));}
function populate(){const old=page.value;options(page,data[+locale.value].pages.map((p,i)=>[String(i),p.name]));if(old)page.value=old;showDisplays();}
function showDisplays(){const old=display.value;options(display,Object.keys(data[+locale.value].pages[+page.value].assets).map(x=>[x,labels[x]||x]));if(old)display.value=old;render();}
function render(){const l=data[+locale.value],p=l.pages[+page.value];document.getElementById('status').textContent=l.locale+' · '+l.status.replaceAll('-',' ')+' · sequence '+p.screenshotOrder.join(' → ');document.getElementById('promo').textContent=p.promotionalText||'Promotional text awaits a current rendered footer.';const cards=p.assets[display.value].map((asset,i)=>{const f=document.createElement('figure'),c=document.createElement('figcaption'),a=document.createElement('a'),img=document.createElement('img');c.textContent=(i+1)+'. '+asset.fileName;img.src=asset.path;img.alt=p.name+' — '+l.locale+' — '+asset.fileName;img.loading='lazy';a.href=asset.path;a.target='_blank';a.rel='noopener';a.append(img);f.append(c,a);return f});document.getElementById('screens').replaceChildren(...cards);}
options(locale,data.map((l,i)=>[String(i),l.locale]));locale.addEventListener('change',populate);page.addEventListener('change',showDisplays);display.addEventListener('change',render);if(data.length)populate();
</script></html>'''.replace('__DATA__', payload).replace('__COVERAGE__', f'{len(prepared)} of {len(plan["locales"])} requested store locales have native screenshot review sets.')
    (root / 'index.html').write_text(document, encoding='utf-8')
    return len(prepared)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets', type=Path)
    args = parser.parse_args()
    print(f'{make_gallery(args.assets.resolve())} locales in offline review gallery')
