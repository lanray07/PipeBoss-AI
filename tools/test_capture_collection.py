import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
from collect_localized_captures import collect


class CaptureCollectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache = self.root / 'cache'
        self.output = self.root / 'output'
        self.artifacts = []
        self.proofs = []
        for index, device in enumerate(['iPhone', 'iPad']):
            directory = self.cache / str(index)
            image = directory / 'LocalizedReview/fr' / device / 'tools.png'
            image.parent.mkdir(parents=True)
            image.write_bytes(b'\x89PNG\r\n\x1a\nexample')
            proof = image.with_suffix('.json')
            proof.write_text(json.dumps({'locale': 'fr', 'screen': 'tools', 'nonce': str(uuid.uuid4()), 'localizedSkillsTitle': 'Vos compétences'}))
            self.proofs.append(proof)
            (directory / '.download-complete').touch()
            self.artifacts.append({'id': index, 'name': f'localized-native-review-{device}-{index}', 'expired': False})

    def invoke(self, complete=True):
        with patch('collect_localized_captures.gh_json', side_effect=[
                {'status': 'completed', 'conclusion': 'success', 'headSha': 'source'},
                {'artifacts': self.artifacts}]):
            return collect('123', self.output, self.cache, complete, ['fr'], ['tools'])

    def test_complete_partial_screen_run_tracks_both_devices_and_ignores_other_cache(self):
        other = self.cache / 'unlisted/LocalizedReview/en/iPhone'
        other.mkdir(parents=True)
        (other / 'tools.png').write_bytes(b'unrelated')
        result = self.invoke()
        self.assertEqual(result['nativeCaptures'], 2)
        self.assertEqual(result['expectedCaptures'], 2)
        self.assertFalse((self.output / 'en').exists())

    def test_wrong_locale_and_english_fallback_are_rejected(self):
        proof = json.loads(self.proofs[0].read_text())
        proof['locale'] = 'en'
        self.proofs[0].write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.invoke()
        proof['locale'] = 'fr'
        proof['localizedSkillsTitle'] = 'Your Skills'
        self.proofs[0].write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, 'English fallback'):
            self.invoke()

    def test_missing_device_cannot_pass_complete_gate(self):
        self.artifacts.pop()
        with self.assertRaisesRegex(ValueError, 'has not passed'):
            self.invoke()

    def test_custom_batch_matrix_verifies_actual_successful_job_names(self):
        jobs = [{'name': f'review ({device}, fr)', 'databaseId': index, 'conclusion': 'success'}
                for index, device in enumerate(['iPhone', 'iPad'])]
        with patch('collect_localized_captures.gh_json', side_effect=[
                {'status': 'completed', 'conclusion': 'success', 'headSha': 'source', 'jobs': jobs},
                {'artifacts': self.artifacts}]):
            result = collect('123', self.output, self.cache, True, ['fr'], ['tools'], [0, 1], ['fr'])
        self.assertEqual(result['nativeCaptures'], 2)
        self.assertEqual(len(result['selectedSuccessfulJobs']), 2)

    def test_ipad_only_recovery_keeps_matrix_index_zero_bound_to_ipad(self):
        artifact = {**self.artifacts[1], 'name': 'localized-native-review-iPad-0'}
        state = {'status': 'completed', 'conclusion': 'success', 'headSha': 'source',
                 'jobs': [{'name': 'review (iPad, fr)', 'databaseId': 91, 'conclusion': 'success'}]}
        with patch('collect_localized_captures.gh_json', side_effect=[state, {'artifacts': [artifact]}]):
            result = collect('123', self.output, self.cache, True, ['fr'], ['tools'], [0], ['fr'], ['iPad'])
        self.assertEqual(result['nativeCaptures'], 1)
        self.assertEqual(result['requestedDevices'], ['iPad'])
        self.assertFalse((self.output / 'fr/iPhone').exists())

    def test_previous_output_cannot_be_reused_for_different_run(self):
        self.output.mkdir()
        (self.output / 'capture-provenance.json').write_text(json.dumps({'run': 'other'}))
        with self.assertRaisesRegex(ValueError, 'separate output directory'):
            self.invoke()

    def test_language_subset_checks_other_batch_proofs_before_omitting_them(self):
        image = self.cache / '0/LocalizedReview/ca/iPhone/tools.png'
        image.parent.mkdir(parents=True)
        image.write_bytes(b'\x89PNG\r\n\x1a\nexample')
        proof = {'locale': 'ca', 'screen': 'tools', 'nonce': str(uuid.uuid4()),
                 'localizedSkillsTitle': 'Habilitats'}
        image.with_suffix('.json').write_text(json.dumps(proof))
        state = {'status': 'completed', 'conclusion': 'failure', 'headSha': 'source', 'jobs': [
            {'name': 'review (iPhone, fr ca)', 'databaseId': 42, 'conclusion': 'success'}]}
        def subset():
            with patch('collect_localized_captures.gh_json', side_effect=[state, {'artifacts': self.artifacts}]):
                return collect('123', self.output, self.cache, True, ['fr'], ['tools'], [0], ['fr ca'])
        self.assertEqual(subset()['nativeCaptures'], 1)
        self.assertFalse((self.output / 'ca').exists())
        proof['locale'] = 'en'
        image.with_suffix('.json').write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, 'does not match'):
            subset()

    def test_successful_selected_job_can_be_collected_without_hiding_other_workflow_failure(self):
        state = {'status': 'completed', 'conclusion': 'failure', 'headSha': 'source', 'jobs': [
            {'name': 'review (iPhone, en fr es de it pt-BR)', 'databaseId': 42, 'conclusion': 'success'}]}
        with patch('collect_localized_captures.gh_json', side_effect=[state, {'artifacts': self.artifacts}]):
            result = collect('123', self.output, self.cache, True, ['fr'], ['tools'], [0])
        self.assertEqual(result['nativeCaptures'], 1)
        self.assertEqual(result['workflowConclusion'], 'failure')
        self.assertEqual(result['captureVerification'], 'complete')
        self.assertEqual(result['selectedSuccessfulJobs'][0]['id'], 42)

    def test_selected_job_must_actually_have_passed(self):
        state = {'status': 'completed', 'conclusion': 'failure', 'headSha': 'source', 'jobs': [
            {'name': 'review (iPhone, en fr es de it pt-BR)', 'conclusion': 'failure'}]}
        with patch('collect_localized_captures.gh_json', return_value=state):
            with self.assertRaisesRegex(ValueError, 'Selected capture job has not passed'):
                collect('123', self.output, self.cache, True, ['fr'], ['tools'], [0])


if __name__ == '__main__':
    unittest.main()
