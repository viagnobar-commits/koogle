# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
"""RC5 오류 재현. 모든 쓰기는 임시 폴더에서 수행한다."""
import errno, io, json, sqlite3, tempfile, unittest, contextlib
from email.message import Message
from pathlib import Path
from unittest.mock import patch,Mock
import koogle_errors as g
import koogle_main as hub
import k3

class Recovery(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.object(g,'LOG_DIR',self.root/'logs'))
        self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def test_invalid_body(self):
        for raw in (b'{',b'[]',b'{"v":NaN}',b'{"v":1e900}',b'\xff'):
            h=Message()
            h['Content-Length']=str(len(raw))
            with self.assertRaisesRegex(g.Fault,'K101'):
                g.body(Mock(headers=h,rfile=io.BytesIO(raw)),200)

    def test_length(self):
        for n,c in [('-1','K101'),('3','K102'),('2','K101')]:
            h=Message()
            h['Content-Length']=n
            with self.assertRaisesRegex(g.Fault,c):
                g.body(Mock(headers=h,rfile=io.BytesIO(b'')),2)

    def test_preserve_key(self):
        path=self.root/'koogle_vault.key'
        path.write_bytes(b'broken')
        with self.assertRaisesRegex(g.Fault,'K305'):g.vault(path)
        self.assertEqual(path.read_bytes(),b'broken')

    def test_missing_key(self):
        (self.root/'koogle_test.json').write_bytes(b'{"field":"ENC1:sample"}')
        path=self.root/'koogle_vault.key'
        with self.assertRaisesRegex(g.Fault,'K305'):g.vault(path)
        self.assertFalse(path.exists())

    def test_bad_config(self):
        path=self.root/'state.json'
        path.write_bytes(b'[')
        with patch.object(k3,'STATE_PATH',path), self.assertRaisesRegex(g.Fault,'K304'):
            k3._load_cfg()
        self.assertEqual(path.read_bytes(),b'[')

    def test_write_failure(self):
        path=self.root/'sample.json'
        g.write_json(path,{'ok':True})
        with patch.object(g.os,'replace',side_effect=PermissionError()),self.assertRaises(PermissionError):
            g.write_json(path,{})
        self.assertTrue(json.loads(path.read_text())['ok'])
        self.assertEqual(list(self.root.iterdir()),[path])

    def test_classify(self):
        for e,c in [(sqlite3.OperationalError('database is locked'),'K401'),
                    (sqlite3.DatabaseError(),'K402'),(PermissionError(),'K301'),
                    (OSError(errno.ENOSPC,'test'),'K302'),(OSError(errno.EADDRINUSE,'test'),'K201')]:
            self.assertEqual(g.classify(e),c)

    def test_privacy_rotation(self):
        g.LOG_DIR.mkdir()
        p=g.LOG_DIR/(g.MODULE+'.log')
        p.write_bytes(b'x'*524288)
        _,obj=g.report(RuntimeError('SENSITIVE-EXAMPLE'),'unit')
        self.assertTrue(p.with_suffix('.log.1').exists())
        self.assertNotIn('SENSITIVE-EXAMPLE',p.read_text()+str(obj))

    def test_log_unavailable(self):
        g.LOG_DIR.touch()
        self.assertEqual(g.report(RuntimeError(),'unit')[1]['code'],'K900')

    def test_stop_auto(self):
        self.stack.enter_context(patch.object(k3,'DB_PATH',self.root/'worker.db'))
        self.stack.enter_context(patch.object(k3,'STATE_PATH',self.root/'cfg'))
        k3.init_db()
        with patch.dict(k3.AUTO_STATE,auto_full_on=True,auto_minute_on=True), patch.object(k3.time,'sleep',side_effect=[None,StopIteration]), patch.object(k3,'run_minute_adjustment',side_effect=sqlite3.DatabaseError()),patch.object(k3,'auto_buy_top_candidates') as buy:
            with self.assertRaises(StopIteration):k3._minute_worker()
            self.assertFalse(k3.AUTO_STATE['auto_full_on'] or k3.AUTO_STATE['auto_minute_on'])
            buy.assert_not_called()

    def test_port(self):
        with patch.object(hub,'_port_open',return_value=True),patch.object(hub.subprocess,'Popen') as launch:
            self.assertIn('K201',hub.start_module('m1')['message'])
            launch.assert_not_called()

    def test_partial_start(self):
        with patch.object(hub,'PROCS',{}),patch.object(hub,'_port_open',side_effect=[False,False,True,True]),patch.object(hub,'MODULES',hub.MODULES[:2]),patch.object(hub.subprocess,'Popen',side_effect=[PermissionError(),Mock(**{'poll.return_value':None})]):
            result=hub.start_module('all')
            self.assertEqual(len(result['started']),1)
            self.assertIn('K301',result['message'])

if __name__=='__main__':unittest.main(verbosity=2)
