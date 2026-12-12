"""Regression tests: purge must not trust inherited Docker Compose labels."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PurgeSafetyTests(unittest.TestCase):
    def make_unstarted_installation(self, base):
        bindir = base / 'bin'
        bindir.mkdir()
        trace = base / 'docker-called'
        docker = bindir / 'docker'
        docker.write_text(f'#!/bin/sh\nprintf called > "{trace}"\nexit 1\n')
        docker.chmod(0o755)
        env = os.environ.copy()
        env.update(PATH=str(bindir) + os.pathsep + env['PATH'],
                   HOME=str(base), PDP_BIN_DIR=str(bindir),
                   PDP_REPO_DIR=str(base / 'never-started'),
                   PDP_COMPOSE_PROJECT='test-unstarted')
        subprocess.run([str(ROOT / 'install.sh')], env=env, cwd=base,
                       check=True, capture_output=True, text=True)
        return bindir / 'predictor', trace, env

    def test_uninstall_before_first_start_does_not_invoke_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            cli, trace, env = self.make_unstarted_installation(base)
            result = subprocess.run([str(cli), 'uninstall'], env=env, cwd=base,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('No managed checkout exists', result.stdout)
            self.assertIn('Docker resources, if any, were not inspected or removed', result.stdout)
            self.assertFalse(cli.exists())
            self.assertFalse(trace.exists())
            self.assertFalse(Path(env['PDP_REPO_DIR']).exists())

    def test_purge_before_first_start_requires_confirmation_without_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            cli, trace, env = self.make_unstarted_installation(base)
            for answer in ('no\n', ''):
                result = subprocess.run([str(cli), 'uninstall', '--purge'], input=answer,
                                        env=env, cwd=base, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(cli.exists())
                self.assertFalse(trace.exists())
            result = subprocess.run([str(cli), 'uninstall', '--purge'], input='yes\n',
                                    env=env, cwd=base, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('No managed checkout exists', result.stdout)
            self.assertIn('Docker resources', result.stdout)
            self.assertFalse(cli.exists())
            self.assertFalse(trace.exists())

    def test_unstarted_uninstall_requests_sudo_for_protected_install_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            cli, trace, env = self.make_unstarted_installation(base)
            bindir = cli.parent
            sudo_log = base / 'sudo-called'
            sudo = bindir / 'sudo'
            sudo.write_text(f'''#!/bin/sh
printf called > "{sudo_log}"
chmod u+w "$(dirname "$3")"
"$@"
''')
            sudo.chmod(0o755)
            bindir.chmod(0o555)
            try:
                if os.access(bindir, os.W_OK):
                    self.skipTest('current user can write protected directories')
                result = subprocess.run([str(cli), 'uninstall'], env=env, cwd=base,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('Administrator access is required', result.stdout)
                self.assertTrue(sudo_log.exists())
                self.assertFalse(cli.exists())
                self.assertFalse(trace.exists())
            finally:
                bindir.chmod(0o755)

    def test_existing_directory_or_dangling_symlink_is_not_treated_as_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            cli, trace, env = self.make_unstarted_installation(base)
            repo = Path(env['PDP_REPO_DIR'])
            for path_type in ('directory', 'dangling symlink'):
                with self.subTest(path_type=path_type):
                    if path_type == 'directory':
                        repo.mkdir()
                    else:
                        repo.symlink_to(base / 'missing-target')
                    result = subprocess.run([str(cli), 'uninstall'], env=env, cwd=base,
                                            capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertTrue(cli.exists())
                    self.assertTrue(trace.exists())
                    trace.unlink()
                    if repo.is_symlink():
                        repo.unlink()
                    else:
                        repo.rmdir()

    def test_source_launcher_is_not_removed_if_checkout_is_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            _, trace, env = self.make_unstarted_installation(base)
            result = subprocess.run([str(ROOT / 'bin/predictor'), 'uninstall'], env=env,
                                    cwd=base, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('installed launcher', result.stderr)
            self.assertTrue((ROOT / 'bin/predictor').exists())
            self.assertFalse(trace.exists())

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
