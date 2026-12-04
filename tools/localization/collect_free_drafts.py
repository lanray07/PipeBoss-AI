"""Collect checksum-verified offline translation drafts from their completed CI job logs."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import localize
from free_model import FOOTER


def extract(log, locale):
    begin = f'BEGIN_FREE_DRAFT {locale}'
    end = f'END_FREE_DRAFT {locale} '
    active = False
    parts = []
    expected = None
    for line in log.splitlines():
        if begin in line:
            active, parts, expected = True, [], None
        elif active and 'FREE_DRAFT_DATA ' in line:
            parts.append(line.split('FREE_DRAFT_DATA ', 1)[1].strip())
        elif active and end in line:
            expected = line.split(end, 1)[1].strip()
            active = False
    if not expected or not parts:
        raise ValueError('No complete draft envelope in job log')
    packed = base64.b64decode(''.join(parts), validate=True)
    if hashlib.sha256(packed).hexdigest() != expected:
        raise ValueError('Draft log checksum mismatch')
    draft = json.loads(gzip.decompress(packed))
    if draft['locale'] != locale:
        raise ValueError('Wrong draft locale')
    manifest = localize.read(localize.MANIFEST)['entries']
    for source, row in draft['entries'].items():
        if source not in manifest or row.get('sourceHash') != localize.signature(source):
            raise ValueError('Draft is stale')
        if row.get('reviewed') is not False or row.get('safetyReviewed') is not False:
            raise ValueError('Automatic translation cannot approve review flags')
        if row.get('requiresSafetyReview') != manifest[source]['requiresSafetyReview']:
            raise ValueError('Safety classification changed')
        localize.validate_translation(source, row['translation'])
    if draft.get('marketing'):
        footer = draft['marketing'].get('footer', {})
        if (footer.get('source') != FOOTER or footer.get('sourceHash') != localize.signature(FOOTER)
                or footer.get('reviewed') is not False or not footer.get('translation', '').strip()
                or footer['translation'].count('Pro') != 1):
            raise ValueError('Invalid unreviewed subscription disclosure')
    return draft


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--locales', nargs='+', help='Collect only named completed locale jobs')
    args = parser.parse_args()
    state = json.loads(subprocess.check_output(['gh', 'run', 'view', args.run, '--json', 'headSha,jobs,status,conclusion'], encoding='utf-8'))
    results = []
    for job in state['jobs']:
        if not job['name'].startswith('translate (') or job['status'] != 'completed':
            continue
        locale = job['name'][len('translate ('):-1]
        if args.locales and locale not in args.locales:
            continue
        log = subprocess.check_output(['gh', 'api', f"repos/lanray07/PipeBoss-AI/actions/jobs/{job['databaseId']}/logs"], encoding='utf-8')
        try:
            draft = extract(log, locale)
        except ValueError:
            if job['conclusion'] == 'success': raise
            results.append({'locale': locale, 'entries': 0, 'complete': False, 'jobConclusion': job['conclusion']})
            continue
        complete = len(draft['entries']) == len(localize.read(localize.MANIFEST)['entries']) and bool(draft.get('marketing'))
        if complete and job['conclusion'] != 'success':
            raise ValueError('A failed job cannot certify a complete translation run')
        draft['provenance'] = {'workflowRun': args.run, 'job': job['databaseId'],
                               'sourceCommit': state['headSha'], 'jobConclusion': job['conclusion']}
        directory = args.output / ('complete' if complete else 'partial')
        localize.write(directory / f'{locale}.json', draft)
        results.append({'locale': locale, 'entries': len(draft['entries']), 'complete': complete})
    print(json.dumps(results))


if __name__ == '__main__':
    main()
