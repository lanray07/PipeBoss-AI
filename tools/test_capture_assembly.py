import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from assemble_capture_review import assemble


class CaptureAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_fixture(self, run, captures, locale='fr', device='iPhone'):
        root = self.root / run
        records = {}
        for screen, content in captures.items():
            image = root / locale / device / f'{screen}.png'
            image.parent.mkdir(parents=True, exist_ok=True)
            image.write_bytes(content)
            proof = {'nonce': run + screen, 'locale': locale, 'screen': screen}
            image.with_suffix('.json').write_text(json.dumps(proof))
            records[f'{locale}/{device}/{screen}.png'] = {'sha256': hashlib.sha256(content).hexdigest(), 'nonce': proof['nonce']}
        (root / 'capture-provenance.json').write_text(json.dumps({
            'run': run, 'sourceCommit': run, 'workflowConclusion': 'success',
            'nativeCaptures': len(records), 'expectedCaptures': len(records), 'captures': records}))
        return root

    def test_explicit_language_expansion_requires_both_devices(self):
        base = self.run_fixture('base', {'tools': b'base'})
        phone = self.run_fixture('phone', {'tools': b'new phone'}, 'cs', 'iPhone')
        tablet = self.run_fixture('tablet', {'tools': b'new tablet'}, 'cs', 'iPad')
        with self.assertRaisesRegex(ValueError, 'outside the base'):
            assemble([base, phone], self.root / 'missing-tablet', ['cs'], ['tools'])
        self.assertEqual(assemble([base, phone, tablet], self.root / 'complete', ['cs'], ['tools']), 3)

    def test_overlay_replaces_only_targeted_screen_and_preserves_provenance(self):
        base = self.run_fixture('base', {'dashboard': b'original dashboard', 'tools': b'original tools'})
        correction = self.run_fixture('correction', {'tools': b'corrected tools'})
        output = self.root / 'assembled'
        self.assertEqual(assemble([base, correction], output), 2)
        self.assertEqual((output / 'fr/iPhone/dashboard.png').read_bytes(), b'original dashboard')
        self.assertEqual((output / 'fr/iPhone/tools.png').read_bytes(), b'corrected tools')
        proof = json.loads((output / 'assembled-provenance.json').read_text())
        self.assertEqual(proof['captures']['fr/iPhone/tools.png']['run'], 'correction')

    def test_modified_image_or_proof_is_rejected_before_copy(self):
        base = self.run_fixture('base', {'tools': b'original'})
        (base / 'fr/iPhone/tools.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed after collection'):
            assemble([base], self.root / 'assembled')

    def test_extra_screen_and_incomplete_run_are_rejected(self):
        base = self.run_fixture('base', {'tools': b'original'})
        extra = self.run_fixture('extra', {'dashboard': b'unexpected'})
        with self.assertRaisesRegex(ValueError, 'outside the base'):
            assemble([base, extra], self.root / 'assembled')
        report_path = base / 'capture-provenance.json'
        report = json.loads(report_path.read_text())
        report['workflowConclusion'] = 'failure'
        report_path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'complete and successful'):
            assemble([base], self.root / 'assembled')

    def test_job_scoped_collection_preserves_infrastructure_failure_and_requires_passed_jobs(self):
        source = self.run_fixture('selected', {'tools': b'corrected'})
        report_path = source / 'capture-provenance.json'
        report = json.loads(report_path.read_text())
        report.update({'workflowConclusion': 'failure', 'verificationScope': 'selected-successful-jobs',
                       'captureVerification': 'complete', 'selectedSuccessfulJobs': [{'id': 42, 'conclusion': 'success'}]})
        report_path.write_text(json.dumps(report))
        output = self.root / 'assembled'
        assemble([source], output)
        provenance = json.loads((output / 'assembled-provenance.json').read_text())
        self.assertEqual(provenance['runsInReplacementOrder'][0]['workflowConclusion'], 'failure')
        report['selectedSuccessfulJobs'][0]['conclusion'] = 'failure'
        report_path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'complete and successful'):
            assemble([source], self.root / 'rejected')


if __name__ == '__main__':
    unittest.main()
