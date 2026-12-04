"""Prepare intent-specific CPP review plans from verified native screenshot manifests.

No Apple writes or translation promotion. Missing native locales stay explicitly pending.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    ('Apprentice Plumbing Training', [1, 2, 4], ['apprentice', 'trade', 'training', 'quiz']),
    ('Plumbing Fault Diagnosis', [2, 4, 3], ['plumbing', 'plumber', 'drain', 'DIY']),
    ('Plumbing Tools and Heating', [3, 2, 4], ['tools', 'pipe', 'heating', 'boiler']),
]
NATIVE = {
    **dict.fromkeys(['en-GB', 'en-US', 'en-AU', 'en-CA'], 'en'),
    **dict.fromkeys(['fr-FR', 'fr-CA'], 'fr'),
    **dict.fromkeys(['es-ES', 'es-MX'], 'es'),
    'de-DE': 'de', 'it': 'it', 'pt-BR': 'pt-BR', 'nl-NL': 'nl', 'pl': 'pl',
    'ar-SA': 'ar', 'hi': 'hi', 'ja': 'ja', 'ko': 'ko', 'zh-Hans': 'zh-Hans',
    'zh-Hant': 'zh-Hant', 'tr': 'tr', 'id': 'id', 'sv': 'sv',
}
NATIVE.update({key: value['nativeLanguage'] for key, value in
               json.loads((ROOT / 'tools/additional-store-locales.json').read_text(encoding='utf-8')).items()})
SCREENS = ['dashboard', 'diagnosis', 'tools', 'result']
STORE_ALIASES = {'bn': 'bn-BD', 'gu': 'gu-IN', 'kn': 'kn-IN', 'ml': 'ml-IN',
                 'mr': 'mr-IN', 'or': 'or-IN', 'pa': 'pa-IN', 'sl': 'sl-SI',
                 'ta': 'ta-IN', 'te': 'te-IN', 'ur': 'ur-PK'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def verify_assets(items, language):
    groups = {}
    for item in items:
        asset = Path(item['path'])
        data = asset.read_bytes()
        dimensions = {'APP_IPHONE_65': (1242, 2688), 'APP_IPHONE_67': (1290, 2796),
                      'APP_IPAD_PRO_3GEN_129': (2048, 2732),
                      'APP_IPHONE_DUO': (1398, 2034) if '-outer-' in item['fileName'] else (2007, 2853)}
        if dimensions.get(item['displayType']) != (item['width'], item['height']):
            raise ValueError(f'Unsupported store dimensions: {asset}')
        if (data[:8] != b'\x89PNG\r\n\x1a\n' or
                int.from_bytes(data[16:20], 'big') != item['width'] or
                int.from_bytes(data[20:24], 'big') != item['height'] or
                hashlib.sha256(data).hexdigest() != item['sha256']):
            raise ValueError(f'Invalid dimensions or checksum: {asset}')
        index = int(item['fileName'][:2])
        source = Path(item['source'])
        proof = read(source.with_suffix('.json'))
        if proof['locale'] != language or proof['screen'] != SCREENS[index - 1]:
            raise ValueError(f'Mismatched native proof: {source}')
        groups.setdefault(item['displayType'], []).append(item)
    expected = {'APP_IPHONE_65': 4, 'APP_IPHONE_67': 4,
                'APP_IPAD_PRO_3GEN_129': 4, 'APP_IPHONE_DUO': 8}
    if {key: len(value) for key, value in groups.items()} != expected:
        raise ValueError('A complete four-screen set for every intended display is required')
    for display, rows in groups.items():
        suffixes = ['-outer-', '-inner-'] if display == 'APP_IPHONE_DUO' else ['']
        for suffix in suffixes:
            selected = [row for row in rows if not suffix or suffix in row['fileName']]
            if sorted(int(row['fileName'][:2]) for row in selected) != [1, 2, 3, 4]:
                raise ValueError('Duplicate or missing screenshot in display sequence')
    return groups


def build_plan(captions, asset_root):
    result = {'draftOnly': True, 'submitted': False,
              'keywordBasis': 'Intent hypotheses; assignment requires approved keywords for the same locale.',
              'locales': []}
    for locale, copy in captions.items():
        language = NATIVE.get(locale)
        has_translation = language == 'en' or (ROOT / 'AppStoreAssets/LocalizationCandidates/2026-12-04' / f'{language}.json').exists()
        manifest = asset_root / f'manifest-{locale}.json'
        entry = {'locale': STORE_ALIASES.get(locale, locale), 'nativeLanguage': language,
                 'status': 'native-captures-pending' if language and has_translation else 'app-localization-not-yet-prepared',
                 'uploadEligible': False, 'pages': []}
        if manifest.exists():
            if not language:
                raise ValueError('No native language mapping for screenshot manifest')
            groups = verify_assets(read(manifest), language)
            entry['status'] = 'visual-review-ready' if language == 'en' else 'translation-and-visual-review-required'
            for name, order, keywords in PAGES:
                shots = copy['shots']
                lead = next(item for rows in groups.values() for item in rows if int(item['fileName'][:2]) == order[0])
                headline = lead.get('headline', shots[order[0] - 1]['title'])
                subtitle = lead.get('subtitle', shots[order[0] - 1]['subtitle'])
                footer = lead.get('footer')
                promo = None
                if footer:
                    options = [f'{headline}. {subtitle} {footer}', f'{subtitle} {footer}', f'{headline}. {footer}']
                    promo = next((text for text in options if len(text) <= 170), None)
                    if promo is None:
                        raise ValueError('Localized promotional text exceeds 170 characters')
                entry['pages'].append({
                    'name': name, 'screenshotOrder': order,
                    'leadHeadline': headline, 'leadSubtitle': subtitle,
                    'promotionalText': promo, 'promotionalTextReviewed': False,
                    'englishKeywordIntent': keywords,
                    'assets': {display: [item for number in order for item in sorted(rows, key=lambda x: x['fileName'])
                                        if int(item['fileName'][:2]) == number]
                               for display, rows in groups.items()},
                })
        result['locales'].append(entry)
    result['summary'] = {'requestedStoreLocales': len(result['locales']),
                         'nativeScreenshotLocalesPrepared': sum(bool(x['pages']) for x in result['locales']),
                         'pageVariantsPrepared': sum(len(x['pages']) for x in result['locales'])}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = build_plan(read(ROOT / 'tools/duo-captions.json'), args.assets.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report['summary']))
