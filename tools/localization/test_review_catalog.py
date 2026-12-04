import copy
import unittest
import localize
from review_catalog import build_catalog


class ReviewCatalogTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {'Read aloud': {'requiresSafetyReview': False}}
        self.shipping = {'strings': {'Read aloud': {'localizations': {'en': {'stringUnit': {'state': 'translated', 'value': 'Read aloud'}}}}}}
        self.draft = {'locale': 'fr', 'entries': {'Read aloud': {'translation': 'Lire à voix haute', 'sourceHash': localize.signature('Read aloud'), 'reviewed': False, 'safetyReviewed': False}}}

    def test_review_does_not_promote_or_mutate_shipping_content(self):
        original = copy.deepcopy(self.shipping)
        candidate, report = build_catalog(self.manifest, self.shipping, [self.draft])
        self.assertEqual(self.shipping, original)
        self.assertFalse(report['publishable'])
        self.assertEqual(candidate['strings']['Read aloud']['localizations']['fr']['stringUnit']['state'], 'needs_review')
        self.assertFalse(self.draft['entries']['Read aloud']['reviewed'])

    def test_incomplete_and_stale_drafts_fail(self):
        with self.assertRaises(ValueError):
            build_catalog(self.manifest, self.shipping, [{'locale': 'fr', 'entries': {}}])
        self.draft['entries']['Read aloud']['sourceHash'] = 'old'
        with self.assertRaises(ValueError):
            build_catalog(self.manifest, self.shipping, [self.draft])

    def test_duplicates_fail(self):
        with self.assertRaises(ValueError):
            build_catalog(self.manifest, self.shipping, [self.draft, self.draft])
