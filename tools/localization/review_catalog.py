"""Create a separate, complete machine-translation catalog for unsigned Debug visual review.

Does not publish translations, change review flags or modify the shipping catalog.
"""
import argparse
import copy
import json
from pathlib import Path
import localize


def build_catalog(manifest, shipping, drafts):
    candidate = copy.deepcopy(shipping)
    totals = {}
    for draft in drafts:
        locale = draft['locale']
        if locale not in localize.TARGETS or locale in totals:
            raise ValueError('Unknown or duplicate review locale')
        for source, entry in draft['entries'].items():
            if source not in manifest or entry['sourceHash'] != localize.signature(source):
                raise ValueError('Stale translation draft')
            localize.validate_translation(source, entry['translation'])
            candidate['strings'][source].setdefault('localizations', {})[locale] = {
                'stringUnit': {'state': 'needs_review', 'value': entry['translation']}}
        missing = [s for s in manifest if locale not in candidate['strings'][s]['localizations']]
        if missing:
            raise ValueError(f'{locale}: incomplete review catalog ({len(missing)} missing)')
        totals[locale] = len(manifest)
    return candidate, {'reviewOnly': True, 'publishable': False, 'coverage': totals,
                       'safetyAndLanguageReviewStillRequired': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drafts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == localize.CATALOG.resolve():
        raise ValueError('The shipping catalog cannot be the review output')
    drafts = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(args.drafts.rglob('*.json'))]
    candidate, report = build_catalog(localize.read(localize.MANIFEST)['entries'], localize.read(localize.CATALOG), drafts)
    localize.write(args.output, candidate)
    localize.write(args.output.with_suffix('.review.json'), report)
    print(json.dumps(report))


if __name__ == '__main__':
    main()
