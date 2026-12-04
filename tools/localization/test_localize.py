import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import localize
from validate_metadata import validate_metadata, PATH


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.manifest = self.root / "source.json"
        self.catalog = self.root / "Localizable.xcstrings"
        self.patches = [patch.object(localize, "ROOT", self.root), patch.object(localize, "MANIFEST", self.manifest), patch.object(localize, "CATALOG", self.catalog)]
        for item in self.patches:
            item.start()
        localize.write(self.manifest, {"entries": {
            "Level {level}": {"contexts": ["copy.format.level"], "requiresSafetyReview": False},
            "Isolate before repair.": {"contexts": ["jobs.0.safetyWarning"], "requiresSafetyReview": True},
        }})
        localize.sync_catalog()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def draft(self, source="Level {level}", **flags):
        value = {"translation": "Nivel {level}", "sourceHash": localize.signature(source), "reviewed": True, "safetyReviewed": False}
        value.update(flags)
        path = self.root / "draft.json"
        localize.write(path, {"locale": "es", "entries": {source: value}})
        return path

    def test_placeholder_validation(self):
        localize.validate_translation("Save {percent}%", "Ahorra {percent}%")
        with self.assertRaises(ValueError):
            localize.validate_translation("{item} {item}", "{item}")
        with self.assertRaises(ValueError):
            localize.validate_translation("Level {level}", "Nivel {nivel}")

    def test_committed_editorial_correction_wins_over_cached_draft(self):
        source = 'Level {level}'
        row = {'sourceHash': localize.signature(source), 'translation': 'Cached {level}',
               'reviewed': False, 'safetyReviewed': False}
        localize.write(self.root / 'tools/localization/drafts/fr.json', {'locale': 'fr', 'entries': {source: row}})
        corrected = {**row, 'translation': 'Niveau {level}'}
        localize.write(self.root / localize.CANDIDATE_DIRECTORY / 'fr.json', {'locale': 'fr', 'entries': {source: corrected}})
        self.assertEqual(localize.existing_entries('fr')[source]['translation'], 'Niveau {level}')

    def test_remaining_run_budget_skips_committed_candidates(self):
        from plan_translation_run import estimate
        source = 'Level {level}'
        row = {'sourceHash': localize.signature(source), 'translation': 'Niveau {level}',
               'reviewed': False, 'safetyReviewed': False}
        localize.write(self.root / localize.CANDIDATE_DIRECTORY / 'fr.json', {'locale': 'fr', 'entries': {source: row}})
        self.assertEqual(estimate(['fr']), len('Isolate before repair.'))
        with self.assertRaises(ValueError):
            estimate(['fr', 'fr'])

    def test_candidate_audit_detects_missing_coverage_without_claiming_review(self):
        from audit_review_candidates import audit
        source = 'Level {level}'
        directory = self.root / 'candidates'
        localize.write(directory / 'fr.json', {'locale': 'fr', 'entries': {source: {
            'translation': 'Niveau {level}', 'sourceHash': localize.signature(source),
            'reviewed': False, 'safetyReviewed': False, 'requiresSafetyReview': False}}})
        report = audit(directory)
        self.assertFalse(report['qualifiedReviewCompleted'])
        self.assertFalse(report['locales'][0]['complete'])
        self.assertEqual(report['locales'][0]['coveredStrings'], 1)

    def test_candidate_audit_rejects_relaxed_safety_requirement(self):
        from audit_review_candidates import audit
        source = 'Isolate before repair.'
        directory = self.root / 'candidates'
        localize.write(directory / 'fr.json', {'locale': 'fr', 'entries': {source: {
            'translation': 'Isoler avant la réparation.', 'sourceHash': localize.signature(source),
            'reviewed': False, 'safetyReviewed': False, 'requiresSafetyReview': False}}})
        with self.assertRaisesRegex(ValueError, 'required safety review'):
            audit(directory)

    def test_brand_and_links(self):
        with self.assertRaises(ValueError):
            localize.validate_translation("PipeBoss Pro", "Otro producto")
        with self.assertRaises(ValueError):
            localize.validate_translation("Read https://example.com/privacy", "Lee https://example.com/terms")

    def test_protected_xml_roundtrip(self):
        source = "PipeBoss Pro & <tools> for {price}. https://example.com/legal"
        root = ET.fromstring(localize.protected_xml(source))
        self.assertEqual("".join(root.itertext()), source)
        self.assertEqual([e.text for e in root.findall("keep")], ["PipeBoss Pro", "{price}", "https://example.com/legal"])

    def test_unreviewed_drafts_never_ship(self):
        localize.publish(self.draft(reviewed=False))
        self.assertNotIn("es", localize.read(self.catalog)["strings"]["Level {level}"]["localizations"])

    def test_string_review_flag_never_publishes(self):
        localize.publish(self.draft(reviewed="false"))
        self.assertNotIn("es", localize.read(self.catalog)["strings"]["Level {level}"]["localizations"])

    def test_draft_validation_checks_flags_and_tokens(self):
        localize.validate_draft(self.draft())
        with self.assertRaises(ValueError):
            localize.validate_draft(self.draft(reviewed="false"))
        with self.assertRaises(ValueError):
            localize.validate_draft(self.draft(translation="Nivel {nivel}"))

    def test_draft_validation_rejects_stale_source(self):
        with self.assertRaises(ValueError):
            localize.validate_draft(self.draft(sourceHash="stale"))

    def test_translation_prunes_obsolete_cached_copy(self):
        path = self.root / "tools/localization/drafts/fr.json"
        localize.write(path, {"locale": "fr", "entries": {"Obsolete copy": {"sourceHash": "old"}}})
        with patch.dict(localize.os.environ, {"DEEPL_AUTH_KEY": "test-only"}), patch.object(localize, "request_translations", side_effect=lambda sources, *_: sources):
            localize.translate("fr")
        self.assertNotIn("Obsolete copy", localize.read(path)["entries"])
        localize.validate_draft(path)

    def test_reviewed_translation_publishes(self):
        localize.publish(self.draft())
        self.assertEqual(localize.read(self.catalog)["strings"]["Level {level}"]["localizations"]["es"]["stringUnit"]["value"], "Nivel {level}")

    def test_stale_source_rejected(self):
        with self.assertRaises(ValueError):
            localize.publish(self.draft(sourceHash="stale"))

    def test_safety_review_required(self):
        with self.assertRaises(ValueError):
            localize.publish(self.draft("Isolate before repair.", translation="Corta el suministro antes de reparar."))

    def test_reviewed_safety_translation(self):
        localize.publish(self.draft("Isolate before repair.", translation="Corta el suministro antes de reparar.", safetyReviewed=True))
        localize.validate()

    def test_dry_run_never_calls_provider(self):
        with patch.object(localize, "request_translations") as provider:
            localize.translate("fr", dry_run=True)
            provider.assert_not_called()

    def test_release_requires_complete_language(self):
        localize.publish(self.draft())
        with self.assertRaises(ValueError):
            localize.validate(release=True)

    def test_release_rejects_missing_priority_languages_even_with_complete_english(self):
        with self.assertRaisesRegex(ValueError, 'Incomplete required interface languages'):
            localize.validate(release=True)

    def test_changed_content_drops_stale_catalogue(self):
        localize.publish(self.draft())
        localize.write(self.manifest, {"entries": {"New copy": {"contexts": ["copy.new"], "requiresSafetyReview": False}}})
        localize.sync_catalog()
        self.assertEqual(set(localize.read(self.catalog)["strings"]), {"New copy"})

    def test_missing_credentials_fail_before_network(self):
        with patch.dict(localize.os.environ, {}, clear=True), patch.object(localize, "request_translations") as provider:
            with self.assertRaises(ValueError):
                localize.translate("fr")
            provider.assert_not_called()

    def test_paid_provider_key_is_rejected_before_network(self):
        with patch.object(localize.request, "urlopen") as network:
            with self.assertRaisesRegex(ValueError, "API Free"):
                localize.request_translations(["Level {level}"], "fr", "test-only-paid")
            network.assert_not_called()

    def test_free_provider_uses_only_free_endpoint(self):
        response = io.StringIO(json.dumps({"translations": [{"text": "<text>Niveau <keep>{level}</keep></text>"}]}))
        with patch.object(localize.request, "urlopen", return_value=response) as network:
            self.assertEqual(localize.request_translations(["Level {level}"], "fr", "test-only:fx"), ["Niveau {level}"])
            req = network.call_args.args[0]
            self.assertEqual(req.full_url, "https://api-free.deepl.com/v2/translate")
            self.assertEqual(network.call_args.kwargs["timeout"], 45)


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.metadata = json.loads(PATH.read_text(encoding="utf-8"))

    def test_all_draft_metadata_limits_and_links(self):
        validate_metadata(self.metadata)

    def test_multibyte_keyword_limit(self):
        data = copy.deepcopy(self.metadata)
        data["localizations"]["es-ES"]["keywords"] = "é" * 51
        with self.assertRaises(ValueError):
            validate_metadata(data)

    def test_required_privacy_link(self):
        data = copy.deepcopy(self.metadata)
        data["localizations"]["en-GB"]["description"] = "Missing legal links"
        with self.assertRaises(ValueError):
            validate_metadata(data)

    def test_release_gate_requires_boolean(self):
        data = copy.deepcopy(self.metadata)
        data["localizations"]["es-ES"]["releaseReady"] = "false"
        with self.assertRaises(ValueError):
            validate_metadata(data)


if __name__ == "__main__":
    unittest.main()
