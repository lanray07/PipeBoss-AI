"""Check draft store copy against its matching artwork without publishing."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


class StoreCopyTests(unittest.TestCase):
    def test_all_version_fields(self):
        draft = read("AppStoreAssets/Metadata/store-copy-1.0.2-review.json")
        captions = read("tools/duo-captions.json")
        regional = read("tools/additional-store-locales.json")
        source = read("AppStoreAssets/Metadata/localizations.json")
        entries = draft["localizations"]
        self.assertEqual(draft["publicationMode"], "draft-only")
        self.assertEqual(len(entries), 50)
        for key, copy in captions.items():
            locale = regional.get(key, {}).get("storeLocale", key)
            with self.subTest(locale=locale):
                entry = entries[locale]
                self.assertIs(entry["releaseReady"], False)
                for field, limit in (("promotionalText", 170), ("description", 4000), ("whatsNew", 4000)):
                    text = entry[field]
                    self.assertTrue(0 < len(text.strip()) <= limit)
                    self.assertNotIn("\ufffd", text)
                words = entry["keywords"].casefold().split(",")
                self.assertTrue(all(w and w.strip() == w for w in words))
                self.assertEqual(len(words), len(set(words)))
                self.assertLessEqual(len(entry["keywords"].encode("utf-8")), 100)
                for field in ("privacyPolicyURL", "termsOfUseURL", "standardEULAURL"):
                    self.assertIn(source[field], entry["description"])
                self.assertIn("pipeboss pro", entry["description"].casefold())
                if not locale.startswith("en-"):
                    self.assertIn(copy["footer"], entry["description"])
                    self.assertIn(copy["footer"], entry["promotionalText"])
                    self.assertNotEqual(entry["whatsNew"], entries["en-GB"]["whatsNew"])
