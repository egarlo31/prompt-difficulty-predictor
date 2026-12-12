import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from backend.api.decision_policy import select_class


class DecisionPolicyTests(unittest.TestCase):
    def test_equal_thresholds_reproduce_argmax_and_ties(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / 'modelo.pt'
            model.write_bytes(b'checkpoint')
            config = Path(directory) / 'thresholds.json'
            names = ('Easy', 'Medium', 'Hard', 'Cannot Solve')
            config.write_text(json.dumps({'checkpoint_sha256': hashlib.sha256(b'checkpoint').hexdigest(),
                                          'thresholds': dict.fromkeys(names, 2.0)}))
            for values in ([.1, .3, .4, .2], [.5, .5, 0, 0]):
                kwargs = dict(checkpoint_path=model, config_path=config)
                self.assertEqual(select_class(values, names, 'threshold', **kwargs),
                                 select_class(values, names, 'argmax', **kwargs))

    def test_threshold_selection_and_incompatible_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / 'modelo.pt'
            model.write_bytes(b'checkpoint')
            config = Path(directory) / 'thresholds.json'
            names = ('Easy', 'Medium')
            data = {'checkpoint_sha256': hashlib.sha256(b'checkpoint').hexdigest(),
                    'thresholds': {'Easy': 1, 'Medium': .5}}
            config.write_text(json.dumps(data))
            self.assertEqual(select_class([.6, .4], names, 'threshold', checkpoint_path=model, config_path=config), 1)
            other = Path(directory) / 'other.pt'
            other.write_bytes(b'other')
            with self.assertRaises(ValueError):
                select_class([.6, .4], names, 'threshold', checkpoint_path=other, config_path=config)

    def test_invalid_threshold_and_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / 'modelo.pt'; model.write_bytes(b'model')
            config = Path(directory) / 'config.json'
            config.write_text(json.dumps({'checkpoint_sha256': hashlib.sha256(b'model').hexdigest(),
                                          'thresholds': {'Easy': 0}}))
            with self.assertRaises(ValueError):
                select_class([1], ('Easy',), 'threshold', checkpoint_path=model, config_path=config)
            with self.assertRaises(ValueError):
                select_class([1], ('Easy',), 'invalid', checkpoint_path=model, config_path=config)


if __name__ == '__main__':
    unittest.main()
