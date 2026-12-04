"""Audit candidate integrity and expose untranslated-looking phrases without certifying trade review."""
import argparse
import json
from pathlib import Path
import re
import localize


def audit(directory):
    manifest = localize.read(localize.MANIFEST)['entries']
    shipping = localize.read(localize.CATALOG)['strings']
    result = {'reviewOnly': True, 'qualifiedReviewCompleted': False, 'locales': [],
              'identicalEnglishPhrasesAreReviewFlagsNotAutomaticDefects': True}
    for path in sorted(directory.glob('*.json')):
        draft = localize.read(path)
        locale = draft['locale']
        if locale != path.stem or locale not in localize.TARGETS:
            raise ValueError('Candidate filename or locale mismatch')
        safety = 0
        for source, entry in draft['entries'].items():
            if source not in manifest or entry.get('sourceHash') != localize.signature(source):
                raise ValueError('Stale candidate entry')
            localize.validate_translation(source, entry['translation'])
            if any(type(entry.get(flag)) is not bool for flag in ('reviewed', 'safetyReviewed')):
                raise ValueError('Invalid review flags')
            if entry['requiresSafetyReview'] != manifest[source]['requiresSafetyReview']:
                raise ValueError('Candidate changed its required safety review')
            safety += bool(manifest[source]['requiresSafetyReview'] and not entry['safetyReviewed'])
        present = set(draft['entries']) | {source for source in manifest if locale in shipping[source]['localizations']}
        flags = [source for source, entry in draft['entries'].items()
                 if source == entry['translation'] and len(re.findall(r'[A-Za-z]+', source)) >= 2
                 and not source.startswith(('PipeBoss', 'https:'))]
        result['locales'].append({'locale': locale, 'sourceStrings': len(manifest),
                                 'coveredStrings': len(present & set(manifest)),
                                 'complete': set(manifest) <= present,
                                 'draftEntries': len(draft['entries']),
                                 'safetyEntriesAwaitingReview': safety,
                                 'identicalEnglishPhrasesToReview': flags})
    result['allCandidateIntegrityChecksPassed'] = True
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drafts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.drafts)
    localize.write(args.output, report)
    print(json.dumps({'candidateLocales': len(report['locales']),
                      'complete': sum(row['complete'] for row in report['locales']),
                      'integrityChecksPassed': True, 'qualifiedReviewCompleted': False}))
