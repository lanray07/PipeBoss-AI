import contextlib
import io
import unittest
from unittest.mock import patch
import collect_free_drafts
import free_model
import localize


class FreeTranslationTests(unittest.TestCase):
    def test_reordered_repeated_literals_and_brands_roundtrip(self):
        source = 'PipeBoss Pro: {item} and {item}. https://example.com/legal'
        masked, literals = free_model.protect(source)
        target = '991003, 991002 — 991001. 991004'
        restored = free_model.restore(target, literals)
        localize.validate_translation(source, restored)
        self.assertIn('PipeBoss Pro', restored)

    def test_dropped_or_duplicated_markers_never_pass(self):
        _, literals = free_model.protect('Level {level}')
        for bad in ['Translated level', '991001 991001']:
            with self.assertRaises(ValueError):
                free_model.restore(bad, literals)

    def test_localized_digits_and_grouping_restore_the_original_token(self):
        _, literals = free_model.protect('Level {level}')
        self.assertEqual(free_model.restore('স্তর ৯৯১,০০১', literals), 'স্তর {level}')
        self.assertEqual(free_model.restore('Razina 991.001', literals), 'Razina {level}')

    def test_dynamic_price_and_counter_templates_keep_every_value(self):
        for locale in free_model.LOCALES:
            for source, target in free_model.TEMPLATES[locale].items():
                localize.validate_translation(source, target)

    def test_model_literal_failure_composes_all_prose_without_english_fallback(self):
        class SP:
            def encode(self, text, out_type): return [text]
            def decode(self, tokens): return tokens[0]
        class Translator:
            def translate_batch(self, tokens, **kwargs):
                from types import SimpleNamespace
                values=[]
                for row in tokens:
                    text=row[0].split('> ',1)[1]
                    value='Koulutus' if text=='is for training.' else 'Koulutus Pro Pro'
                    values.append(SimpleNamespace(hypotheses=[[value]]))
                return values
        engine=free_model.Engine.__new__(free_model.Engine)
        engine.sp=SP();engine.translator=Translator();engine.vocabulary={'<2fi>'}
        self.assertEqual(engine.translate(['PipeBoss AI is for training.'],'fi'),
                         ['PipeBoss AI Koulutus'])

    def test_logs_roundtrip_and_tamper_detection(self):
        source = 'Level {level}'
        draft = {'locale': 'kn', 'entries': {source: {
            'sourceHash': localize.signature(source), 'translation': 'ಮಟ್ಟ {level}',
            'reviewed': False, 'safetyReviewed': False, 'requiresSafetyReview': False}}}
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            free_model.emit_draft(draft)
        with patch.object(localize, 'read', return_value={'entries': {source: {'requiresSafetyReview': False}}}):
            self.assertEqual(collect_free_drafts.extract(stream.getvalue(), 'kn'), draft)
            with self.assertRaises(ValueError):
                collect_free_drafts.extract(stream.getvalue().replace('FREE_DRAFT_DATA ', 'FREE_DRAFT_DATA x', 1), 'kn')

    def test_required_indic_language_tokens_are_in_supported_plan(self):
        self.assertIn('kn', free_model.LOCALES)
        self.assertIn('or', free_model.LOCALES)
        self.assertEqual(len(free_model.LOCALES), 22)

    def test_unreliable_languages_are_blocked_before_model_download(self):
        for locale in ['mr', 'ml']:
            with patch('sys.argv', ['free_model.py', '--model-dir', 'unused', '--locale', locale]), \
                 patch.object(free_model, 'download_model', side_effect=AssertionError('Unexpected download')), \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    free_model.main()

    def test_a_translated_footer_cannot_approve_itself(self):
        draft = {'locale': 'kn', 'entries': {}, 'marketing': {'footer': {
            'source': free_model.FOOTER, 'sourceHash': localize.signature(free_model.FOOTER),
            'translation': 'Pro', 'reviewed': True}}}
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            free_model.emit_draft(draft)
        with patch.object(localize, 'read', return_value={'entries': {}}):
            with self.assertRaises(ValueError):
                collect_free_drafts.extract(stream.getvalue(), 'kn')


if __name__ == '__main__':
    unittest.main()
