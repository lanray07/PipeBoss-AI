"""Collect completed native capture artifacts without mixing runs or locales."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import uuid
from localization.localize import TARGETS

REPO = 'lanray07/PipeBoss-AI'
SCREENS = {'dashboard', 'diagnosis', 'result', 'skills', 'tools', 'learning'}
LANGUAGES = {'en', 'fr', 'es', 'de', 'it', 'pt-BR', 'nl', 'pl', 'ar', 'hi',
             'ja', 'ko', 'zh-Hans', 'zh-Hant', 'tr', 'id', 'sv'}
LANGUAGES.update(TARGETS)
BATCHES = ['en fr es de it pt-BR', 'nl pl ar hi ja ko', 'zh-Hans zh-Hant tr id sv']


def gh_json(*args):
    return json.loads(subprocess.check_output(['gh', *args], text=True, encoding='utf-8'))


def collect(run, output, cache, require_complete=False, languages=None, screens=None, job_indices=None, batches=None, devices=None):
    devices = devices or ['iPhone', 'iPad']
    if len(set(devices)) != len(devices) or not set(devices) <= {'iPhone', 'iPad'}:
        raise ValueError('Unknown or duplicate capture device')
    batches = batches or BATCHES
    if not batches or any(not batch.split() or not set(batch.split()) <= LANGUAGES for batch in batches):
        raise ValueError('Unknown or empty capture batch')
    requested = set(languages or LANGUAGES)
    if not requested or not requested <= LANGUAGES:
        raise ValueError('Unknown requested native language')
    requested_screens = set(screens or SCREENS)
    if not requested_screens or not requested_screens <= SCREENS:
        raise ValueError('Unknown requested capture screen')
    state = gh_json('run', 'view', run, '--repo', REPO, '--json', 'status,conclusion,headSha,jobs')
    selected_jobs = []
    expected_paths = None
    selected_paths = None
    indices = set(job_indices) if job_indices is not None else None
    if indices is not None:
        if not indices or not indices <= set(range(len(batches) * len(devices))):
            raise ValueError('Unknown capture matrix job index')
        expected_paths = set()
        selected_paths = set()
        for index in sorted(indices):
            device = devices[index // len(batches)]
            batch = batches[index % len(batches)]
            name = f'review ({device}, {batch})'
            job = next((job for job in state.get('jobs', []) if job['name'] == name), None)
            if not job or job['conclusion'] != 'success':
                raise ValueError(f'Selected capture job has not passed: {name}')
            selected_jobs.append({'id': job.get('databaseId'), 'name': name, 'conclusion': job['conclusion']})
            selected_paths.update(f'{language}/{device}/{screen}.png'
                                  for language in batch.split() for screen in requested_screens)
            expected_paths.update(f'{language}/{device}/{screen}.png'
                                  for language in batch.split() if language in requested
                                  for screen in requested_screens)
        if not expected_paths:
            raise ValueError('Selected capture jobs do not cover the requested languages')
    provenance = output / 'capture-provenance.json'
    if provenance.exists() and json.loads(provenance.read_text())['run'] != run:
        raise ValueError('Use a separate output directory for each capture run')
    listing = gh_json('api', f'repos/{REPO}/actions/runs/{run}/artifacts?per_page=100')
    directories = []
    for artifact in listing['artifacts']:
        match = re.fullmatch(r'localized-native-review-(iPhone|iPad)-(\d+)', artifact['name'])
        if not match:
            continue
        if indices is not None and int(match[2]) not in indices:
            continue
        if indices is not None and match[1] != devices[int(match[2]) // len(batches)]:
            raise ValueError('Capture artifact device does not match its matrix job')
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
        relative = Path(language) / device / image.name
        if (language not in LANGUAGES or device not in devices or screen not in requested_screens
                or selected_paths is None and language not in requested):
            raise ValueError(f'Unexpected capture location: {image}')
        if selected_paths is not None and relative.as_posix() not in selected_paths:
            raise ValueError('Image lies outside selected successful capture jobs')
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
        if language not in requested:
            continue
        digest = hashlib.sha256(data).hexdigest()
        if str(relative) in records and records[str(relative)]['sha256'] != digest:
            raise ValueError('Conflicting capture images in one run')
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image, destination)
        shutil.copy2(proof_path, destination.with_suffix('.json'))
        records[str(relative)] = {'sha256': digest, 'nonce': proof['nonce']}
    report = {'run': run, 'collectedAt': datetime.now(timezone.utc).isoformat(),
              'sourceCommit': state['headSha'], 'workflowStatus': state['status'],
              'workflowConclusion': state['conclusion'], 'reviewOnly': True,
              'requestedLanguages': sorted(requested),
              'requestedScreens': sorted(requested_screens),
              'requestedDevices': devices,
              'verificationScope': 'selected-successful-jobs' if indices is not None else 'whole-workflow',
              'selectedSuccessfulJobs': selected_jobs,
              'nativeCaptures': len(records), 'expectedCaptures': len(expected_paths) if expected_paths is not None else len(requested) * len(requested_screens) * len(devices),
              'captures': records}
    frames_complete = ({Path(name).as_posix() for name in records} == expected_paths
                       if expected_paths is not None else len(records) == report['expectedCaptures'])
    passed = frames_complete and (bool(selected_jobs) if indices is not None else state['conclusion'] == 'success')
    report['captureVerification'] = 'complete' if passed else 'incomplete'
    output.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(report, indent=2), encoding='utf-8')
    if require_complete and not passed:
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
    parser.add_argument('--job-indices', type=int, nargs='+', help='Verify only these successful matrix jobs; preserve the overall workflow status')
    parser.add_argument('--batches', nargs='+', help='Exact space-separated batch strings used by this run; omit for original matrix')
    parser.add_argument('--devices', nargs='+', choices=['iPhone', 'iPad'])
    args = parser.parse_args()
    if not args.run.isdigit():
        raise ValueError('A numeric workflow run is required')
    print(json.dumps(collect(args.run, args.output.resolve(), args.cache.resolve(), args.require_complete, args.languages, args.screens, args.job_indices, args.batches, args.devices)))
