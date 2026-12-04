"""Read-only DeepL Free quota/language check. Never prints credentials or sends app content."""
import json
import os
from pathlib import Path
from urllib import request, error
import localize


def fetch(path, key):
    req = request.Request('https://api-free.deepl.com/v2/' + path,
                          headers={'Authorization': 'DeepL-Auth-Key ' + key})
    try:
        with request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except (error.HTTPError, error.URLError):
        raise RuntimeError('Translation account check failed; verify the existing Free credential.') from None


def main():
    key = os.environ.get('DEEPL_AUTH_KEY', '')
    if not key.endswith(':fx'):
        raise RuntimeError('A DeepL API Free credential is required; paid endpoints are disabled.')
    usage = fetch('usage', key)
    supported = {item['language'].upper() for item in fetch('languages?type=target', key)}
    manifest = localize.read(localize.MANIFEST)['entries']
    catalog = localize.read(localize.CATALOG)['strings']
    estimates = {}
    for locale, target in localize.TARGETS.items():
        existing = localize.existing_entries(locale)
        pending = [s for s in manifest if locale not in catalog[s].get('localizations', {})
                   and s not in existing]
        estimates[locale] = {'strings': len(pending), 'sourceCharacters': sum(map(len, pending)),
                             'providerSupported': target in supported}
    remaining = max(0, usage['character_limit'] - usage['character_count'])
    required = sum(row['sourceCharacters'] for row in estimates.values())
    report = {'readOnly': True, 'provider': 'DeepL API Free', 'remainingCharacters': remaining,
              'characterCount': usage['character_count'], 'characterLimit': usage['character_limit'],
              'numericUsageDetails': {k: v for k, v in usage.items() if type(v) in (int, float)},
              'requiredSourceCharacters': required, 'sufficientQuota': remaining >= required,
              'targets': estimates, 'supportedProviderTargets': sorted(supported),
              'translationsGenerated': False}
    destination = Path('AppStoreAssets/ReleaseProof/translation-preflight.json')
    destination.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
