import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import classifier
import engine
import feedback


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        setting = patch.object(feedback, 'DATA', Path(tmp.name) / 'training.json')
        setting.start()
        self.addCleanup(setting.stop)

    def check(self, lang, code, count, **kwargs):
        res = engine.process(code, lang, **kwargs)
        self.assertEqual(res['removed'], count, res)
        if count:
            self.assertEqual(res['status'], 'verified')
            self.assertEqual(engine.restore(res['code'], res['undo']), code)
        else:
            self.assertEqual(res['code'], code)
        return res['code']

    def test_model(self):
        for state in classifier.STATES:
            for byte in range(256):
                label, p = classifier.predict(state, byte)
                self.assertGreater(p, .99)
                self.assertEqual(label, {42:'block', 47:'line'}.get(byte,'code') if state=='code' else 'code')

    def test_rust_literals_docs_and_nested(self):
        code = '''//! crate docs
/// a method
fn f<'a>(s: &'a str) {
 let a = br##" quote " // /* "##; // 😄
 let b = '/'; /* x /* nested */ y */
 let c = 2/1; let d = "https://site";
}'''
        clean = self.check('rust', code, 2, remove_docs=False)
        self.assertIn('//! crate docs', clean)
        self.assertIn('https://site', clean)
        self.assertIn('quote " // /*', clean)
        self.assertIn('2/1', clean)
        self.check('rust', code, 4)

    def test_cpp(self):
        code = r'''const char* s=R"tag(" // /* )tag"; // hi
int/**/main(){return 2'000/2; /* bye */}'''
        self.assertIn('int main', self.check('cpp', code, 3))

    def test_header_newlines_and_strings(self):
        code = '\ufeff#include <stdio.h> // ok\r\nconst char *s="/* not */";/*a\r\nb*/\r\n'
        out = self.check('c', code, 2)
        self.assertEqual(out.count('\r\n'),3)
        self.assertIn('/* not */',out)

    def test_macros(self):
        code = '#define X 3 // ambiguous\nint a=X; // yes\n'
        self.assertIn('// ambiguous', self.check('c',code,1))

    def test_splice(self):
        code = 'int a; // comment' + chr(92) + '\nint b;\n'
        self.check('c', code, 0)

    def test_operators(self):
        self.assertIn('+ +',self.check('c','int f(int a){return a+/**/+a;}',1))
        self.assertEqual(self.check('c','//hello',1),'')

    def test_incorrect_model(self):
        with patch.object(engine,'proposals',return_value=[(0,3,'line')]):
            self.check('c','int n; //hi',0)

    def test_bad_rewrite(self):
        code = 'int x = 1; //ok'
        real = engine.apply_edits
        def broken(src, ranges):
            edited, undo = real(src,ranges)
            return edited.replace(b'1',b'9'),undo
        with patch.object(engine,'apply_edits',broken):
            result = engine.process(code,'c')
            self.assertEqual(result['status'],'rolled_back')
            self.assertEqual(result['code'],code)
            self.assertIsNone(result['undo'])

    def test_malformed(self):
        for lang in ['rust','cpp','c']:
            self.assertEqual(engine.process('/* open',lang)['status'],'rolled_back')

    def test_undo_binding(self):
        r = engine.process('int x;//abc','c')
        with self.assertRaises(ValueError):
            engine.restore('int y;',r['undo'])
        r['undo']['edits'][0][2] = '//oops'
        with self.assertRaises(ValueError):
            engine.restore(r['code'],r['undo'])

    def test_feedback(self):
        rev = feedback.load()['revision']
        ex = dict(text='// TODO alpha', language='rust',label='keep')
        data = feedback.save([ex], rev)
        with self.assertRaises(ValueError):
            feedback.save([],rev)
        self.check('rust','// TODO beta',0)
        self.check('rust','// TODO alpha',1,decisions={'0':'remove'})
        self.check('c','// TODO alpha',1)
        self.check('rust','/// API',0,remove_docs=False,decisions={'0':'remove'})
        feedback.save([dict(ex,label='remove')],data['revision'])
        self.check('rust','// TODO beta',1)
        self.check('rust','// TODO alpha',1)

    def test_cli(self):
        path = feedback.DATA.parent
        src = path / 'input.c'
        src.write_bytes(b'int a; // one\r\n')
        base = [sys.executable,'-B',str(Path(__file__).with_name('crt.py'))]
        out,undo = path/'clean.c',path/'changes.json'
        subprocess.run(base+['remove',src,'-o',out,'--undo',undo],check=True,capture_output=True)
        self.assertEqual(subprocess.check_output(base+['restore',out,'--undo',undo]),src.read_bytes())
        self.assertNotEqual(subprocess.run(base+['remove',src,'-o',src],capture_output=True).returncode,0)
        self.assertEqual(src.read_bytes(),b'int a; // one\r\n')


if __name__=='__main__':
    unittest.main()
