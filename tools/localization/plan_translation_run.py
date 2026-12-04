"""Validate a dispatch and check its whole Free quota budget before any translation."""
import json
import os
import localize
from release_preflight import fetch


def estimate(locales):
    manifest = localize.read(localize.MANIFEST)['entries']
    catalog = localize.read(localize.CATALOG)['strings']
    if not isinstance(locales, list) or not locales or len(set(locales)) != len(locales):
        raise ValueError('Select a nonempty JSON array of distinct locale codes')
    if any(locale not in localize.TARGETS for locale in locales):
        raise ValueError('Unknown locale in translation dispatch')
    total = 0
    for locale in locales:
        existing = localize.existing_entries(locale)
        total += sum(len(source) for source in manifest
                     if source not in existing and locale not in catalog[source].get('localizations', {}))
    return total


def main():
    locales = json.loads(os.environ['REQUESTED_LOCALES'])
    required = estimate(locales)
    key = os.environ.get('DEEPL_AUTH_KEY', '')
    if not key.endswith(':fx'):
        raise ValueError('Only the existing API Free account is supported')
    supported = {row['language'].upper() for row in fetch('languages?type=target', key)}
    if any(localize.TARGETS[locale] not in supported for locale in locales):
        raise ValueError('One or more requested languages are unavailable on this account')
    usage = fetch('usage', key)
    remaining = usage['character_limit'] - usage['character_count']
    # A margin leaves room for accounting variation and prevents starting an oversized run.
    if required * 1.02 > remaining:
        raise ValueError(f'Insufficient Free quota: {required} source characters; {remaining} available')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        output.write('locales=' + json.dumps(locales) + '\n')
    print(json.dumps({'locales': locales, 'sourceCharacters': required,
                      'remainingFreeCharacters': remaining, 'draftOnly': True}))


if __name__ == '__main__':
    main()
