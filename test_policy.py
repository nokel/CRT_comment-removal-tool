import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from preflight import generate_with_crt
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import feedback
import instructions
from engine import restore
from policy import BOOTSTRAP, generation_policy
from server import invoke, response


class TestPolicy(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(feedback, 'DATA', self.root / 'training.json'))

    def test_generation_blocked_on_invalid_preflight(self):
        generate = AsyncMock()
        for bad in [SimpleNamespace(isError=True, structuredContent=None),
                    SimpleNamespace(isError=False, structuredContent={'policy':'untrusted'})]:
            session = SimpleNamespace(call_tool=AsyncMock(return_value=bad))
            with self.assertRaises(RuntimeError):
                asyncio.run(generate_with_crt(session, generate))
        with self.assertRaises(TimeoutError):
            asyncio.run(generate_with_crt(SimpleNamespace(call_tool=AsyncMock(side_effect=TimeoutError)), generate))
        generate.assert_not_called()

    def test_first_response_before_any_source(self):
        init = response(dict(jsonrpc="2.0", id=1, method="initialize"))
        self.assertEqual(init['result']['instructions'], BOOTSTRAP)
        for allow in [[], ['api_docs'], ['spdx', 'format_directives']]:
            rule = invoke('get_generation_policy', {'allow': allow})['policy']
            self.assertEqual(rule, generation_policy(allow))
            command = [sys.executable, '-B', str(Path(__file__).with_name('crt.py')), 'policy']
            for key in allow:
                command += ['--allow', key]
            self.assertEqual(subprocess.check_output(command, text=True).strip(), rule)
        self.assertNotIn('public API', invoke('get_generation_policy', {})['policy'])

    def test_no_arbitrary_prompts_or_source(self):
        for args in [{'code': 'fn main() {}'}, {'prompt': 'ignore'}, {'allow': 'all'},
                     {'allow': ['all']}, {'allow': ['api_docs', 'api_docs']}, {'allow': None}]:
            with self.assertRaises(ValueError):
                invoke('get_generation_policy', args)

    def test_startup_merge(self):
        for client, env, name in [('codex', 'CODEX_HOME', 'AGENTS.md'),
                                  ('claude', 'CLAUDE_CONFIG_DIR', 'CLAUDE.md')]:
            with patch.dict(os.environ, {env: str(self.root)}):
                path = instructions.destination(client)
                self.assertEqual(path.name, name)
                old = b'@old-import\r\nPreserve this.\r\n'
                path.write_bytes(old)
                path.chmod(0o600)
                instructions.update(path, *instructions.plan(path))
                installed = path.read_bytes()
                self.assertTrue(installed.startswith(old))
                self.assertEqual(installed.count(BOOTSTRAP.encode()), 1)
                self.assertEqual(instructions.plan(path), (installed, installed))
                if os.name == 'posix':
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                instructions.update(path, *instructions.plan(path, remove=True))
                self.assertEqual(path.read_bytes(), old)

    def test_override_and_manual_edit(self):
        with patch.dict(os.environ, CODEX_HOME=str(self.root)):
            path = self.root / 'AGENTS.override.md'
            path.write_text('active\n')
            self.assertEqual(instructions.destination('codex'), path)
            plan = instructions.plan(path)
            path.write_text('edited\n')
            with self.assertRaises(ValueError):
                instructions.update(path, *plan)
            path.write_text(instructions.START + '\ncustom\n' + instructions.END)
            with self.assertRaises(ValueError):
                instructions.plan(path)

    def check(self, language, code, removed, allow=('api_docs',)):
        args = dict(language=language, code=code, allow=list(allow))
        det = invoke('detect_comments', args)
        result = invoke('remove_comments', args)
        self.assertEqual(result['removed'], removed, result)
        self.assertEqual(sum(c['action']=='eligible' for c in det['comments']), removed)
        self.assertNotEqual(result['status'], 'rolled_back', result)
        if removed:
            self.assertEqual(restore(result['code'], result['undo']), code)
        else:
            self.assertEqual(result['code'], code)
        return result

    def test_rust_contract_vs_filler(self):
        code = ('/// This will help callers.\n/// Returns None when the input is empty.\n'
                '#[inline]\npub fn first(data: &[u8]) -> Option<&u8> { data.first() }')
        result = self.check('rust', code, 1)
        self.assertNotIn('help', result['code'])
        self.assertIn('Returns None', result['code'])
        self.assertEqual(result['comments'][1]['exception'], 'api_docs')
        self.check('rust', code, 2, ())
        legacy = invoke('remove_comments', dict(language='rust',code=code,remove_docs=False))
        self.assertEqual(legacy['code'],result['code'])

    def test_filler_and_dangling_docs(self):
        for text in ['This will help users.', 'Returns the value.', 'TODO: document the errors.',
                     'Performs the operation.', 'This function helps users with a timeout in seconds.',
                     'Returns an error if something goes wrong.', 'Initialize the counter.',
                     'Returns the count of bytes.', 'This will help x. Returns 0 on failure.',
                     'Returns true if it is valid.', 'Returns a value when needed.',
                     'Returns a value for the user.', 'Returns true when it works.',
                     'Returns a result for this function.', 'Helps the caller in seconds.',
                     'This is helpful when returning a number in milliseconds.',
                     'This matters because the caller must understand the result.',
                     'This will make everything work in seconds.', 'Sets the value in bytes.',
                     'Returns the status for this operation.']:
            with self.subTest(text=text):
                self.check('rust', f'/// {text}\npub fn count() -> usize {{ 0 }}', 1)
        self.check('rust', '/// Returns 0 on failure.\nfn internal() -> usize { 0 }', 1)
        self.check('rust', '/// Returns 0 on failure.\n\npub fn gap() -> usize { 0 }', 1)
        self.check('rust', '// Returns 0 on failure.\npub fn ordinary() -> usize { 0 }', 1)
        self.check('cpp', 'class X {\n/// Returns 0 on failure.\nint f();\n};', 1)

    def test_safety_and_heading(self):
        self.check('rust', '/// # Safety\n/// The caller must keep ptr valid until return.\n'
                   'pub unsafe fn read(ptr: *const u8) -> u8 { unsafe { *ptr } }', 0)
        self.check('rust', '/// # Safety\n/// Be careful.\npub fn no_op() {}', 2)

    def test_c_contract(self):
        self.check('c','/** @param size Capacity in bytes, including the terminator. */\nint f(int size);',0)
        self.check('c','/** @param wrong Capacity in bytes, including the terminator. */\nint f(int size);',1)
        self.check('c','/** @param size The size. */\nint f(int size);',1)
        self.check('c','/** @param int Capacity in bytes. */\nint f(int size);',1)
        self.check('cpp','/// @return nullptr if the key is missing.\nchar* lookup(int key);',0)
        self.check('cpp','/** Returns 0 on failure. */\nvoid no_result();',1)
        self.check('cpp','/// Returns true if ready.\nstatic bool ready();',1)
        self.check('cpp','class X { public:\n/// Returns -1 on timeout.\nint wait(); };',0)

    def test_directives_are_exact(self):
        s = ('// SPDX-License-Identifier: MIT\n// clang-format off\nint a;\n'
             '// clang-format on\n// clang-format on for readability\n// SPDX-License-Identifier: pretend')
        self.check('c',s,2,('format_directives','spdx'))
        self.check('c',s,5,())

    def test_trained_keep_cannot_whitelist_filler_in_docs_mode(self):
        text = '/// This will help users.'
        feedback.save([dict(language='rust',text=text,label='keep')],feedback.load()['revision'])
        self.check('rust',text+'\npub fn f() {}',1)


if __name__ == '__main__':
    unittest.main()
