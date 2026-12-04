"""Verify rendered review files against native capture provenance; no release certification."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image
from prepare_localized_product_pages import read, verify_assets, PAGES


def verify(assets, captures):
    provenance = read(captures / 'assembled-provenance.json')
    for name, record in provenance['captures'].items():
        source = captures / name
        if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError('Native capture no longer matches its provenance')
        if read(source.with_suffix('.json'))['nonce'] != record['nonce']:
            raise ValueError('Native capture nonce changed')
        with Image.open(source) as image:
            image.load()
    plan = read(assets / 'custom-product-pages-plan.json')
    prepared, pending, compositions = [], [], 0
    for locale in plan['locales']:
        if not locale['pages']:
            pending.append(locale['locale'])
            continue
        # Asset paths retain the filename's catalog locale even where ASC uses an alias.
        rows = [asset for page in locale['pages'] for group in page['assets'].values() for asset in group]
        unique = {row['path']: row for row in rows}
        verify_assets(list(unique.values()), locale['nativeLanguage'])
        for asset in unique.values():
            source = Path(asset['source']).resolve()
            relative = source.relative_to(captures.resolve()).as_posix()
            if relative not in provenance['captures']:
                raise ValueError('Composition source has no verified native provenance')
            with Image.open(asset['path']) as image:
                image.load()
                if image.mode != 'RGB' or image.size != (asset['width'], asset['height']):
                    raise ValueError('Composition RGB decode or dimensions failed')
        for page, (name, order, _) in zip(locale['pages'], PAGES):
            if page['name'] != name or len(page['promotionalText']) > 170:
                raise ValueError('Invalid custom-page intent or promotional text')
            for display, group in page['assets'].items():
                actual = [int(asset['fileName'][:2]) for asset in group]
                expected = [index for index in order for _ in range(2)] if display == 'APP_IPHONE_DUO' else order
                if actual != expected:
                    raise ValueError('Wrong custom-page screenshot order')
        prepared.append(locale['locale'])
        compositions += len(unique)
    # CPP plans use three screenshots; verify the fourth image in each complete manifest too.
    all_compositions = 0
    for manifest in assets.glob('manifest-*.json'):
        for asset in read(manifest):
            with Image.open(asset['path']) as image:
                image.load()
                if image.mode != 'RGB':
                    raise ValueError('Non-RGB composition')
            all_compositions += 1
    return {'date': '2026-12-04', 'reviewOnly': True, 'nativePNGsDecoded': len(provenance['captures']),
            'RGBCompositionsDecoded': all_compositions, 'checksumsAndDimensionsPassed': True,
            'preparedStoreLocales': prepared, 'pendingStoreLocales': pending,
            'requestedStoreLocales': len(plan['locales']), 'pageVariants': len(prepared) * 3,
            'allPromotionalTextWithin170Characters': True,
            'translationsProfessionallyReviewed': False, 'nativeDuoVerified': False,
            'translatedScreenshotsUploadedToApple': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', required=True, type=Path)
    parser.add_argument('--captures', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = verify(args.assets, args.captures)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
