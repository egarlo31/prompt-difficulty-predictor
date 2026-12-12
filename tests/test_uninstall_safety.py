"""Regression tests: purge must not trust inherited Docker Compose labels."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PurgeSafetyTests(unittest.TestCase):
    def test_shared_volume_with_inherited_project_label_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            bindir, repo = base / 'bin', base / 'checkout'
            bindir.mkdir(); (repo / '.git').mkdir(parents=True)
            (repo / 'compose.yaml').write_text('services: {}\n')
            (repo / '.git/pdp-managed-project').write_text('testproject\n')
            cli = bindir / 'predictor'
            cli.write_text((ROOT / 'bin/predictor').read_text() + '\n# PDP_INSTALLED_LAUNCHER\n')
            cli.chmod(0o755)
            docker = bindir / 'docker'
            docker.write_text('''#!/bin/sh
case "$*" in
  "compose version"|"info") exit 0 ;;
  "volume ls"*) echo shared-cache ;;
  "ps -aq --filter label="*) exit 0 ;;
  "ps -aq --filter volume="*) echo foreign-container ;;
  "inspect -f"*Config.Labels*) echo testproject ;;
  "inspect -f"*State.Running*) echo true ;;
  "inspect -f"*) echo /foreign-container ;;
  *down*) echo 'ERROR: destructive compose down executed' >&2; exit 70 ;;
  *) exit 0 ;;
esac
''')
            docker.chmod(0o755)
            git = bindir / 'git'
            git.write_text('#!/bin/sh\nexit 0\n'); git.chmod(0o755)
            env = os.environ.copy()
            env.update(PATH=str(bindir) + os.pathsep + env['PATH'], PDP_REPO_DIR=str(repo),
                       PDP_COMPOSE_PROJECT='testproject')
            result = subprocess.run([str(cli), 'uninstall', '--purge'], input='yes\n',
                                    capture_output=True, text=True, env=env, cwd=base)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('used by an unrelated container', result.stderr)
            self.assertNotIn('destructive compose down executed', result.stderr)
            self.assertTrue(repo.exists())
            self.assertTrue(cli.exists())


if __name__ == '__main__':
    unittest.main()
