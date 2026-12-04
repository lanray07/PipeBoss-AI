"""Collect completed native capture artifacts without mixing runs or locales."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import uuid

REPO = 'lanray07/PipeBoss-AI'
SCREENS = {'dashboard', 'diagnosis', 'result', 'skills', 'tools', 'learning'}
LANGUAGES = {'en', 'fr', 'es', 'de', 'it', 'pt-BR', 'nl', 'pl', 'ar', 'hi',
             'ja', 'ko', 'zh-Hans', 'zh-Hant', 'tr', 'id', 'sv'}


def gh_json(*args):
    return json.loads(subprocess.check_output(['gh', *args], text=True, encoding='utf-8'))


def collect(run, output, cache, require_complete=False, languages=None, screens=None):
    requested = set(languages or LANGUAGES)
    if not requested or not requested <= LANGUAGES:
        raise ValueError('Unknown requested native language')
    requested_screens = set(screens or SCREENS)
    if not requested_screens or not requested_screens <= SCREENS:
        raise ValueError('Unknown requested capture screen')
    state = gh_json('run', 'view', run, '--repo', REPO, '--json', 'status,conclusion,headSha')
    provenance = output / 'capture-provenance.json'
    if provenance.exists() and json.loads(provenance.read_text())['run'] != run:
        raise ValueError('Use a separate output directory for each capture run')
    listing = gh_json('api', f'repos/{REPO}/actions/runs/{run}/artifacts?per_page=100')
    directories = []
    for artifact in listing['artifacts']:
        if not re.fullmatch(r'localized-native-review-(iPhone|iPad)-[0-5]', artifact['name']):
            continue
        if artifact['expired']:
            raise ValueError('A required capture artifact has expired')
        directory = cache / str(artifact['id'])
        directories.append(directory)
        marker = directory / '.download-complete'
        if not marker.exists():
            directory.mkdir(parents=True, exist_ok=True)
            subprocess.run(['gh', 'run', 'download', run, '--repo', REPO, '--name', artifact['name'], '--dir', str(directory)], check=True)
            marker.touch()
    records = {}
    for image in (image for directory in directories for image in directory.glob('LocalizedReview/*/*/*.png')):
        language, device, screen = image.parts[-3], image.parts[-2], image.stem
        if language not in requested or device not in {'iPhone', 'iPad'} or screen not in requested_screens:
            raise ValueError(f'Unexpected capture location: {image}')
        proof_path = image.with_suffix('.json')
        proof = json.loads(proof_path.read_text(encoding='utf-8'))
        if proof['locale'] != language or proof['screen'] != screen:
            raise ValueError('Native capture proof does not match its image location')
        uuid.UUID(proof['nonce'])
        if language != 'en' and proof['localizedSkillsTitle'] == 'Your Skills':
            raise ValueError('English fallback detected in translated UI capture')
        data = image.read_bytes()
        if data[:8] != b'\x89PNG\r\n\x1a\n':
            raise ValueError('Capture is not a PNG')
        relative = Path(language) / device / image.name
        digest = hashlib.sha256(data).hexdigest()
        if str(relative) in records and records[str(relative)]['sha256'] != digest:
            raise ValueError('Conflicting capture images in one run')
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image, destination)
        shutil.copy2(proof_path, destination.with_suffix('.json'))
        records[str(relative)] = {'sha256': digest, 'nonce': proof['nonce']}
    report = {'run': run, 'sourceCommit': state['headSha'], 'workflowStatus': state['status'],
              'workflowConclusion': state['conclusion'], 'reviewOnly': True,
              'requestedLanguages': sorted(requested),
              'requestedScreens': sorted(requested_screens),
              'nativeCaptures': len(records), 'expectedCaptures': len(requested) * len(requested_screens) * 2,
              'captures': records}
    output.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(report, indent=2), encoding='utf-8')
    if require_complete and (len(records) != report['expectedCaptures'] or state['conclusion'] != 'success'):
        raise ValueError('The complete requested iPhone/iPad capture run has not passed')
    return {key: value for key, value in report.items() if key != 'captures'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--languages', nargs='+')
    parser.add_argument('--screens', nargs='+')
    args = parser.parse_args()
    if not args.run.isdigit():
        raise ValueError('A numeric workflow run is required')
    print(json.dumps(collect(args.run, args.output.resolve(), args.cache.resolve(), args.require_complete, args.languages, args.screens)))
