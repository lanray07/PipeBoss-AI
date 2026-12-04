"""Export native asset packages for unsubmitted CPP drafts; never certifies a release."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from prepare_localized_product_pages import read, verify_assets, PAGES, STORE_ALIASES


def export(source, destination, translated_drafts=False, upload_directory=None):
    destination.mkdir(parents=True, exist_ok=True)
    plan = read(source / 'custom-product-pages-plan.json')
    locales = [row for row in plan['locales'] if row['pages'] and row['locale'].startswith('en-') != translated_drafts]
    if translated_drafts and upload_directory is None:
        raise ValueError('Translated review assets require a separate temporary upload directory')
    selected = {}
    for locale in locales:
        manifest = next(path for path in source.glob('manifest-*.json')
                        if STORE_ALIASES.get(read(path)[0]['locale'], read(path)[0]['locale']) == locale['locale'])
        rows = read(manifest)
        verify_assets(rows, locale['nativeLanguage'])
        for row in rows:
            if row['displayType'] == 'APP_IPHONE_DUO':
                continue
            relative = Path('native-review-' + row['sha256'] + '.png') if translated_drafts else Path('images') / (row['sha256'] + '.png')
            target = (upload_directory if translated_drafts else destination) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            # File inputs may still be uploading an earlier export; keep hash-named files immutable.
            if not target.exists():
                shutil.copy2(row['path'], target)
            if hashlib.sha256(target.read_bytes()).hexdigest() != row['sha256']:
                raise ValueError('Export changed an approved image')
            selected.setdefault(row['sha256'], {key: row[key] for key in ('width', 'height', 'sha256', 'displayType', 'fileName')}
                                | {'path': relative.as_posix(), 'fileName': relative.name if translated_drafts else row['fileName'],
                                   'nativeLanguage': locale['nativeLanguage'], 'fileSize': target.stat().st_size,
                                   'screenshotIndex': int(row['fileName'][:2]),
                                   'locales': []})['locales'].append(locale['locale'])
    package = {'draftOnly': True, 'reviewOnly': translated_drafts, 'libraryOnly': translated_drafts,
               'releaseEligible': False, 'nativeLanguage': 'multiple' if translated_drafts else 'en', 'duoIncluded': False,
               'assets': list(selected.values()), 'locales': [row['locale'] for row in locales],
               'pages': [{'name': name, 'order': order,
                          'promotionalTextByLocale': {row['locale']: next(page['promotionalText'] for page in row['pages'] if page['name'] == name) for row in locales}}
                         for name, order, _ in PAGES]}
    (destination / 'package.json').write_text(json.dumps(package, indent=2) + '\n', encoding='utf-8')
    if translated_drafts:
        (upload_directory / 'upload-files.json').write_text(json.dumps([str((upload_directory / row['path']).resolve()) for row in selected.values()], indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--translated-drafts', action='store_true')
    parser.add_argument('--upload-directory', type=Path)
    args = parser.parse_args()
    export(args.source, args.destination, args.translated_drafts, args.upload_directory)
