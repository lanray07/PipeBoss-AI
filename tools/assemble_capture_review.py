"""Assemble verified base and targeted correction runs, preserving per-image provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def assemble(sources, output, additional_languages=None, additional_screens=None):
    selected = {}
    runs = []
    for source in sources:
        report = json.loads((source / 'capture-provenance.json').read_text(encoding='utf-8'))
        selected_jobs_passed = (report.get('verificationScope') == 'selected-successful-jobs'
                                and report.get('captureVerification') == 'complete'
                                and bool(report.get('selectedSuccessfulJobs'))
                                and all(job['conclusion'] == 'success' for job in report['selectedSuccessfulJobs']))
        if (report['workflowConclusion'] != 'success' and not selected_jobs_passed) or report['nativeCaptures'] != report['expectedCaptures']:
            raise ValueError('Every input capture run must be complete and successful')
        runs.append({'run': report['run'], 'sourceCommit': report['sourceCommit'],
                     'workflowConclusion': report['workflowConclusion'],
                     'verificationScope': report.get('verificationScope', 'whole-workflow'),
                     'selectedSuccessfulJobs': report.get('selectedSuccessfulJobs', [])})
        for name, record in report['captures'].items():
            relative = Path(name.replace('\\', '/'))
            if len(relative.parts) != 3 or '..' in relative.parts or relative.is_absolute():
                raise ValueError('Unexpected capture path')
            image = source / relative
            if hashlib.sha256(image.read_bytes()).hexdigest() != record['sha256']:
                raise ValueError('Capture changed after collection')
            proof = json.loads(image.with_suffix('.json').read_text(encoding='utf-8'))
            if proof['nonce'] != record['nonce'] or proof['locale'] != relative.parts[0] or proof['screen'] != image.stem:
                raise ValueError('Capture proof changed after collection')
            selected[relative.as_posix()] = {'image': image, 'record': record,
                                           'run': report['run'], 'sourceCommit': report['sourceCommit']}
    # Expansion must name its exact additional language/screen coverage explicitly.
    base = json.loads((sources[0] / 'capture-provenance.json').read_text(encoding='utf-8'))
    expected = {name.replace('\\', '/') for name in base['captures']}
    if additional_languages:
        screens = set(additional_screens or ['dashboard', 'diagnosis', 'tools', 'result'])
        if not screens <= {'dashboard', 'diagnosis', 'tools', 'result', 'skills', 'learning'}:
            raise ValueError('Unknown additional capture screen')
        if any(not language or '/' in language or '\\' in language or language == '..' for language in additional_languages):
            raise ValueError('Invalid additional language')
        expected.update(f'{language}/{device}/{screen}.png' for language in additional_languages
                        for device in ['iPhone', 'iPad'] for screen in screens)
    if set(selected) != expected:
        raise ValueError('Correction run added captures outside the base language/screen coverage')
    proof_manifest = {}
    for name, row in selected.items():
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists() or hashlib.sha256(destination.read_bytes()).hexdigest() != row['record']['sha256']:
            shutil.copy2(row['image'], destination)
        shutil.copy2(row['image'].with_suffix('.json'), destination.with_suffix('.json'))
        proof_manifest[name] = {**row['record'], 'run': row['run'], 'sourceCommit': row['sourceCommit']}
    result = {'reviewOnly': True, 'runsInReplacementOrder': runs,
              'nativeCaptures': len(selected), 'captures': proof_manifest}
    (output / 'assembled-provenance.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return len(selected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', nargs='+', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--additional-languages', nargs='+')
    parser.add_argument('--additional-screens', nargs='+')
    args = parser.parse_args()
    print(f'Assembled {assemble([p.resolve() for p in args.sources], args.output.resolve(), args.additional_languages, args.additional_screens)} verified native captures')
