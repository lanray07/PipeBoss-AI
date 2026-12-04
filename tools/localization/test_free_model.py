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
        target = 'https://pb.invalid/2, https://pb.invalid/1 — https://pb.invalid/0. https://pb.invalid/3'
        restored = free_model.restore(target, literals)
        localize.validate_translation(source, restored)
        self.assertIn('PipeBoss Pro', restored)

    def test_dropped_or_duplicated_markers_never_pass(self):
        _, literals = free_model.protect('Level {level}')
        for bad in ['Translated level', 'https://pb.invalid/0 https://pb.invalid/0']:
            with self.assertRaises(ValueError):
                free_model.restore(bad, literals)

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


if __name__ == '__main__':
    unittest.main()
