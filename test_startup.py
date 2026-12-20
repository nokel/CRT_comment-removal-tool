"""Optional local Codex startup integration check. No generation or live profile edits."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from policy import BOOTSTRAP


@unittest.skipUnless(shutil.which('codex'), 'Codex CLI is absent')
class Startup(unittest.TestCase):
    def test_precedes_task(self):
        with TemporaryDirectory() as directory:
            home = Path(directory) / 'profile'
            home.mkdir()
            workspace = Path(directory) / 'sample'
            workspace.mkdir()
            settings = home / 'AGENTS.md'
            existing = 'Keep the existing rules.\n'
            settings.write_text(existing, encoding='utf-8')
            env = dict(os.environ, CODEX_HOME=str(home))
            setup = [sys.executable, '-B', str(Path(__file__).resolve().with_name('setup_mcp.py')), 'codex']

            def run(*args):
                return subprocess.check_output(args, cwd=workspace, text=True, env=env, timeout=60)

            run(*setup, '--apply')
            run(*setup, '--apply')
            run(*setup)
            prompt = 'Write a C function named crt_probe for the test.'
            items = json.loads(run('codex', 'debug', 'prompt-input', prompt))
            instruction = [i for i, m in enumerate(items) if BOOTSTRAP in str(m)]
            self.assertEqual(len(instruction), 1)
            self.assertLess(instruction[0], next(i for i, m in enumerate(items) if prompt in str(m)))
            run(*setup, '--remove-instructions')
            self.assertEqual(settings.read_text(encoding='utf-8'), existing)


if __name__ == '__main__':
    unittest.main()
