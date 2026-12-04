"""Quota-free, offline MADLAD review drafts. No text translation API or publication."""
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import time
import unicodedata
from urllib import request
import localize

MODEL = localize.read(Path(__file__).with_name('free-model-manifest.json'))
LOCALES = ['bn', 'ca', 'hr', 'da', 'fi', 'el', 'gu', 'he', 'hu', 'kn', 'ms',
           'ml', 'mr', 'nb', 'or', 'pa', 'ro', 'sk', 'sl', 'ta', 'te', 'ur']
UNRELIABLE_DRAFT_LOCALES = {'mr', 'ml'}
PROTECTED = re.compile(localize.PROTECTED.pattern + r'|\bPipeBoss\b|\bPro\b')
NORMALIZATIONS = {
    'Owned': 'Already acquired',
    'Plunger': 'Plumbing suction plunger',
    'Radiator Key': 'Radiator bleed key',
    'Next recommended job': 'Next recommended plumbing repair task',
    'The nut and olive are not sealing correctly.':
        'The compression fitting nut and compression ring are not sealing correctly.',
    '{correct} of {count} decisions correct': 'Correct decisions: {correct} out of {count}.',
}
FOOTER = 'Educational simulation. Pro shown; subscription required.'
NORMALIZATIONS[FOOTER] = 'Educational simulation. Pro subscription version shown. Requires a subscription.'
TEMPLATE_SOURCES = ['{correct} of {count} decisions correct',
                    '{count} {unit} free, then {price}. Auto-renews until cancelled.']
TEMPLATES = {locale: dict(zip(TEMPLATE_SOURCES, values)) for locale, values in
             localize.read(Path(__file__).with_name('free-template-drafts.json')).items()}


def download_model(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in MODEL['files'].items():
        path = directory / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            continue
        temporary = path.with_suffix(path.suffix + '.partial')
        url = f"https://huggingface.co/{MODEL['repository']}/resolve/{MODEL['revision']}/{name}?download=true"
        digest = hashlib.sha256()
        with request.urlopen(url, timeout=120) as response, temporary.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError('Downloaded model checksum mismatch')
        temporary.replace(path)
        print(f'Verified model data: {name}', flush=True)


def protect(source):
    literals = []
    base = 991000
    while str(base)[:3] in source:
        base += 1000
    def replace(match):
        literal = match.group()
        marker = str(base + len(literals) + 1)
        literals.append((marker, literal))
        return marker
    return PROTECTED.sub(replace, source), literals


def restore(target, literals):
    for marker, literal in literals:
        matches = []
        for match in re.finditer(r'(?<!\d)\d(?:[\s,.\u066c\u2009\u00a0]*\d){5}(?!\d)', target):
            digits = ''.join(str(unicodedata.decimal(c)) for c in match.group() if c.isdecimal())
            if digits == marker:
                matches.append(match)
        if len(matches) != 1:
            raise ValueError('Translation changed a protected marker')
        match = matches[0]
        target = target[:match.start()] + literal + target[match.end():]
    return target


class Engine:
    def __init__(self, directory):
        import ctranslate2
        import sentencepiece
        self.sp = sentencepiece.SentencePieceProcessor(model_file=str(directory / 'spiece.model'))
        self.translator = ctranslate2.Translator(str(directory), device='cpu', compute_type='int8',
                                               inter_threads=1, intra_threads=4)
        self.vocabulary = set(localize.read(directory / 'shared_vocabulary.json'))

    def translate(self, sources, locale, masked=True):
        code = 'no' if locale == 'nb' else locale
        if locale not in LOCALES or f'<2{code}>' not in self.vocabulary:
            raise ValueError('Unsupported offline translation language')
        # These are structural templates: translating variable values as prose loses fields.
        special = {}
        active = []
        for index, source in enumerate(sources):
            if source in TEMPLATES[locale]:
                special[index] = TEMPLATES[locale][source]
            elif source == '{career} - Level {level}':
                special[index] = '{career} - ' + self.translate(['Level {level}'], locale, masked)[0]
            elif source == '{count} recorded attempts. This is simulation practice, not proof of professional competence.':
                special[index] = self.translate(['Recorded attempts: {count}'], locale, masked)[0] + ' ' + self.translate(['This is simulation practice, not proof of professional competence.'], locale, masked)[0]
            elif source == '{message}\nSupport reference: {code}':
                special[index] = '{message}\n' + self.translate(['Support reference: {code}'], locale, masked)[0]
            elif not re.search(r'[A-Za-z]', PROTECTED.sub('', source)):
                special[index] = source
            else:
                active.append(index)
        if special:
            values = self.translate([sources[index] for index in active], locale, masked) if active else []
            result = [special.get(index) for index in range(len(sources))]
            for index, value in zip(active, values): result[index] = value
            for source, target in zip(sources, result): localize.validate_translation(source, target)
            return result
        prepared = [protect(NORMALIZATIONS.get(source, source)) if masked else
                    (NORMALIZATIONS.get(source, source), []) for source in sources]
        tokens = [self.sp.encode(f'<2{code}> ' + text, out_type=str) + ['</s>'] for text, _ in prepared]
        outputs = self.translator.translate_batch(tokens, beam_size=4, max_batch_size=16,
                                                  max_decoding_length=256, return_scores=True)
        self.last_raw_pairs = dict(zip(sources, [self.sp.decode(output.hypotheses[0]) for output in outputs]))
        result = []
        for source, output, (input_text, literals) in zip(sources, outputs, prepared):
            if len(output.hypotheses[0]) >= 255:
                retry_tokens = self.sp.encode(f'<2{code}> ' + input_text, out_type=str) + ['</s>']
                output = self.translator.translate_batch([retry_tokens], beam_size=2,
                    repetition_penalty=1.2, no_repeat_ngram_size=3,
                    max_decoding_length=512, return_scores=True)[0]
                if len(output.hypotheses[0]) >= 511:
                    raise ValueError(f'{locale}: translation reached its length limit for {source!r}')
            target = self.sp.decode(output.hypotheses[0])
            if 'Name' not in source and target.strip() != 'Name':
                target = re.sub(r'\s*Name\s*$', '', target)
            try:
                target = restore(target, literals)
                localize.validate_translation(source, target)
                for literal in PROTECTED.findall(source):
                    if source.count(literal) != target.count(literal):
                        raise ValueError('Translation changed protected branding')
            except ValueError:
                if masked:
                    try:
                        target = self.translate([source], locale, masked=False)[0]
                    except ValueError:
                        # Last-resort draft composition preserves every literal and all prose.
                        # It may need grammatical editing; it never implies qualified review.
                        pieces = re.split('(' + PROTECTED.pattern + ')', source)
                        if not PROTECTED.search(source):
                            raise
                        prose = [piece.strip() for piece in pieces
                                 if piece.strip() and not PROTECTED.fullmatch(piece)
                                 and re.search(r'[A-Za-z]', piece)]
                        translated = iter(self.translate(prose, locale))
                        composed = []
                        for piece in pieces:
                            if piece.strip() in prose:
                                value = next(translated)
                                composed.append(piece[:len(piece)-len(piece.lstrip())] + value +
                                                piece[len(piece.rstrip()):])
                            else:
                                composed.append(piece)
                        target = ''.join(composed)
                        localize.validate_translation(source, target)
                else:
                    raise ValueError(f'{locale}: protected values were lost in {source!r}') from None
            for literal in PROTECTED.findall(source):
                if source.count(literal) != target.count(literal):
                    raise ValueError('Translation changed protected branding')
            result.append(target)
        return result


def emit_draft(draft):
    packed = gzip.compress(json.dumps(draft, ensure_ascii=False).encode('utf-8'), mtime=0)
    encoded = base64.b64encode(packed).decode('ascii')
    print(f"BEGIN_FREE_DRAFT {draft['locale']}", flush=True)
    for offset in range(0, len(encoded), 12000):
        print('FREE_DRAFT_DATA ' + encoded[offset:offset + 12000], flush=True)
    print(f"END_FREE_DRAFT {draft['locale']} {hashlib.sha256(packed).hexdigest()}", flush=True)


def generate(engine, locale):
    manifest = localize.read(localize.MANIFEST)['entries']
    catalog = localize.read(localize.CATALOG)['strings']
    entries = {source: row for source, row in localize.existing_entries(locale).items() if source in manifest}
    pending = [source for source in manifest if source not in entries and locale not in catalog[source]['localizations']]
    started = time.monotonic()
    draft = {'locale': locale, 'entries': entries, 'provider': MODEL,
             'reusedEntryCount': len(entries), 'qualifiedReviewCompleted': False}
    path = localize.ROOT / f'tools/localization/drafts/{locale}.json'
    for offset in range(0, len(pending), 16):
        batch = pending[offset:offset + 16]
        for source, target in zip(batch, engine.translate(batch, locale)):
            entries[source] = {'translation': target, 'sourceHash': localize.signature(source),
                               'reviewed': False, 'safetyReviewed': False,
                               'requiresSafetyReview': manifest[source]['requiresSafetyReview'],
                               'translationEngine': 'Codex unreviewed template draft' if source in TEMPLATES[locale] else 'MADLAD-400-3B-MT-int8'}
            if source in NORMALIZATIONS:
                entries[source]['normalizedEnglishInput'] = NORMALIZATIONS[source]
        localize.write(path, draft)
        print(f'{locale}: {min(offset + 16, len(pending))}/{len(pending)} generated', flush=True)
    footer = engine.translate([FOOTER], locale)[0]
    draft['marketing'] = {'footer': {'source': FOOTER, 'sourceHash': localize.signature(FOOTER),
                                    'translation': footer, 'reviewed': False}}
    draft['elapsedSeconds'] = round(time.monotonic() - started, 1)
    localize.write(path, draft)
    emit_draft(draft)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--locale', choices=LOCALES)
    parser.add_argument('--benchmark', action='store_true')
    args = parser.parse_args()
    if args.locale in UNRELIABLE_DRAFT_LOCALES:
        parser.error('This engine produced unrelated Marathi/Malayalam text. Use the free web translation workflow and validate every row instead.')
    download_model(args.model_dir)
    engine = Engine(args.model_dir)
    if args.benchmark:
        samples = ['Owned', 'Plunger', 'Next recommended job', 'The nut and olive are not sealing correctly.',
                   'Level {level}', '{career} - Level {level}', '{correct} of {count} decisions correct',
                   'PipeBoss Pro', 'Read https://example.com/privacy.',
                   'Isolate the water supply before repair.', FOOTER]
        for locale in ['kn', 'or', 'he']:
            for masked in [False, True]:
                started = time.monotonic()
                try:
                    result = engine.translate(samples, locale, masked)
                    print(json.dumps({'locale': locale, 'masked': masked, 'seconds': time.monotonic() - started,
                                      'pairs': dict(zip(samples, result))}, ensure_ascii=False), flush=True)
                except ValueError as exc:
                    print(json.dumps({'locale': locale, 'masked': masked, 'validationError': str(exc),
                                      'rawPairs': engine.last_raw_pairs}, ensure_ascii=False), flush=True)
    else:
        generate(engine, args.locale)


if __name__ == '__main__':
    main()
