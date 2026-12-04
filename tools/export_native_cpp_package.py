"""Export English native assets for editable CPP drafts; translated UI and Duo remain gated."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from prepare_localized_product_pages import read, verify_assets, PAGES


def export(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    plan = read(source / 'custom-product-pages-plan.json')
    locales = [row for row in plan['locales'] if row['locale'].startswith('en-')]
    selected = {}
    for locale in locales:
        rows = read(source / f"manifest-{locale['locale']}.json")
        verify_assets(rows, 'en')
        for row in rows:
            if row['displayType'] == 'APP_IPHONE_DUO':
                continue
            relative = Path('images') / (row['sha256'] + '.png')
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(row['path'], target)
            if hashlib.sha256(target.read_bytes()).hexdigest() != row['sha256']:
                raise ValueError('Export changed an approved image')
            selected.setdefault(row['sha256'], {key: row[key] for key in ('width', 'height', 'sha256', 'displayType', 'fileName')}
                                | {'path': relative.as_posix(), 'locales': []})['locales'].append(locale['locale'])
    package = {'draftOnly': True, 'nativeLanguage': 'en', 'duoIncluded': False,
               'assets': list(selected.values()), 'locales': [row['locale'] for row in locales],
               'pages': [{'name': name, 'order': order,
                          'promotionalTextByLocale': {row['locale']: next(page['promotionalText'] for page in row['pages'] if page['name'] == name) for row in locales}}
                         for name, order, _ in PAGES]}
    (destination / 'package.json').write_text(json.dumps(package, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    export(args.source, args.destination)
