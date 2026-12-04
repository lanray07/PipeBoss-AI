import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from prepare_localized_product_pages import build_plan


class ProductPagePlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.items = []
        for display in ['APP_IPHONE_65', 'APP_IPHONE_67', 'APP_IPAD_PRO_3GEN_129', 'APP_IPHONE_DUO']:
            for suffix in (['-outer-', '-inner-'] if display == 'APP_IPHONE_DUO' else ['-']):
                for index, screen in enumerate(['dashboard', 'diagnosis', 'tools', 'result'], 1):
                    name = f'{index:02}{suffix}native.png'
                    asset = self.root / display / name
                    asset.parent.mkdir(exist_ok=True)
                    width, height = {'APP_IPHONE_65': (1242, 2688), 'APP_IPHONE_67': (1290, 2796),
                                     'APP_IPAD_PRO_3GEN_129': (2048, 2732),
                                     'APP_IPHONE_DUO': (1398, 2034) if suffix == '-outer-' else (2007, 2853)}[display]
                    data = b'\x89PNG\r\n\x1a\n' + b'\x00' * 8 + width.to_bytes(4, 'big') + height.to_bytes(4, 'big')
                    asset.write_bytes(data)
                    source = self.root / f'{screen}.png'
                    source.with_suffix('.json').write_text(json.dumps({'locale': 'fr', 'screen': screen}))
                    self.items.append({'path': str(asset), 'fileName': name, 'source': str(source),
                                       'displayType': display, 'width': width, 'height': height,
                                       'footer': 'Simulation éducative. Pro affiché ; abonnement requis.',
                                       'sha256': hashlib.sha256(data).hexdigest()})
        self.captions = {'fr-FR': {'shots': [{'title': str(i), 'subtitle': str(i)} for i in range(1, 5)]},
                         'da': {'shots': []}}

    def plan(self, items=None):
        (self.root / 'manifest-fr-FR.json').write_text(json.dumps(self.items if items is None else items))
        with patch('prepare_localized_product_pages.ROOT', self.root):
            return build_plan(self.captions, self.root)

    def test_distinct_intent_orders_and_explicit_unavailable_locale(self):
        plan = self.plan()
        french = plan['locales'][0]
        self.assertFalse(french['uploadEligible'])
        self.assertTrue(all(len(page['promotionalText']) <= 170 and 'Pro' in page['promotionalText'] for page in french['pages']))
        self.assertEqual([page['leadHeadline'] for page in french['pages']], ['1', '2', '3'])
        self.assertEqual([int(x['fileName'][:2]) for x in french['pages'][1]['assets']['APP_IPHONE_65']], [2, 4, 3])
        self.assertEqual(plan['locales'][1]['status'], 'app-localization-not-yet-prepared')

    def test_complete_translation_still_requires_native_captures(self):
        draft = self.root / 'AppStoreAssets/LocalizationCandidates/2026-12-04/da.json'
        draft.parent.mkdir(parents=True)
        draft.write_text('{}')
        pending = self.plan()['locales'][1]
        self.assertEqual(pending['status'], 'native-captures-pending')
        self.assertEqual(pending['pages'], [])
        self.assertFalse(pending['uploadEligible'])

    def test_wrong_native_language_is_rejected(self):
        Path(self.items[0]['source']).with_suffix('.json').write_text(json.dumps({'locale': 'en', 'screen': 'dashboard'}))
        with self.assertRaisesRegex(ValueError, 'Mismatched native proof'):
            self.plan()

    def test_modified_asset_and_duplicate_sequence_are_rejected(self):
        altered = copy.deepcopy(self.items)
        altered[0]['sha256'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.plan(altered)
        duplicate = copy.deepcopy(self.items)
        duplicate[1] = copy.deepcopy(duplicate[0])
        with self.assertRaisesRegex(ValueError, 'Duplicate or missing'):
            self.plan(duplicate)

    def test_invalid_store_dimensions_fail_even_with_matching_checksum(self):
        self.items[0]['width'] = 1000
        with self.assertRaisesRegex(ValueError, 'Unsupported store dimensions'):
            self.plan()


if __name__ == '__main__':
    unittest.main()
