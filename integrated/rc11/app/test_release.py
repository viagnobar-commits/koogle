# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
"""No production files, real messages, or remote server are used."""
import contextlib, tempfile, threading, unittest, json, urllib.request, urllib.error, socket
from pathlib import Path
from unittest.mock import patch
import koogle_main as h
import koogle_client_updater as c
import koogle_feedback as mail
import koogle_m4_music as music

class Release(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        root=Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.server=root/'server';self.client=root/'client'
        self.server.mkdir();self.client.mkdir()
        for m,base in [(h,self.server),(c,self.client)]:
            old=m.BASE_DIR
            for k in ['BASE_DIR','RELEASES_DIR','MANIFEST_PATH','STATE_PATH','STAGING_DIR','BACKUP_DIR','VERSIONS_PATH','DEV_MAIL_QUEUE_PATH']:
                if hasattr(m,k):self.stack.enter_context(patch.object(m,k,base/getattr(m,k).relative_to(old)))
        self.stack.enter_context(patch.dict(c.UPDATER_STATE,server_url=''))
        self.stack.enter_context(patch.object(c,'_READY',{}))
        self.stack.enter_context(patch.object(c,'_NAMES',{m['file']:0 for m in h.MODULES}))
        http=h.ThreadingHTTPServer(('127.0.0.1',0),h.HubHandler)
        self.stack.callback(http.server_close)
        self.stack.callback(http.shutdown)
        http.timeout=0.5
        threading.Thread(target=http.serve_forever,kwargs={'poll_interval':0.03},daemon=True).start()
        self.url='http://127.0.0.1:'+str(http.server_port)
        self.put('k19.py')

    def put(self,name,ver='2.0',data=(h.guard.NOTICE.encode()+b'revision=2')):
        (self.server/name).write_bytes(data)
        (self.client/name).write_bytes((h.guard.NOTICE.encode()+b'revision=1'))
        self.assertTrue(h.publish_to_releases(name,ver)['ok'])

    def check(self):
        result=c.check_updates_once(self.url)
        self.assertTrue(result['ok'] and result['update_ready'],result)

    def test_locked_credits(self):
        valid=h.guard.NOTICE+'revision=4'
        changed=valid.replace('Gemini','Other')
        original=(self.server/'k19.py').read_bytes()
        self.assertFalse(h.patch_source('k19.py',changed)['ok'])
        self.assertEqual(original,(self.server/'k19.py').read_bytes())
        self.assertTrue(h.patch_source('k19.py',valid)['ok'])
        data=changed.encode()
        (self.server/'k19.py').write_bytes(data)
        self.assertFalse(h.publish_to_releases('k19.py','5')['ok'])
        with self.assertRaisesRegex(ValueError,h.guard.LOCK_MESSAGE):
            c._validate('k19.py',data,dict(size=len(data),sha256=c.hashlib.sha256(data).hexdigest()))

    def test_http_six(self):
        for m in h.MODULES[1:]:self.put(m['file'])
        self.check()
        r=c.apply_staged_updates(expected=c.UPDATER_STATE['batch'])
        self.assertEqual(len(r['replaced']),6)
        self.assertFalse(c.check_updates_once(self.url)['update_ready'])
        for m in h.MODULES:
            name=m['file']
            self.assertEqual((self.client/name).read_bytes(),(h.guard.NOTICE.encode()+b'revision=2'))
            self.assertTrue(c.rollback_module(name)['ok'])
            self.assertEqual((self.client/name).read_bytes(),(h.guard.NOTICE.encode()+b'revision=1'))
            self.assertEqual(c._load_local_versions()[name],'1.0')

    def test_changed_server(self):
        self.check()
        (h.RELEASES_DIR/'k19.py').write_bytes(b'bad')
        self.assertFalse(c.check_updates_once(self.url)['ok'])
        self.assertFalse(c.UPDATER_STATE['update_ready'])

    def test_changed_stage(self):
        self.check()
        (c.STAGING_DIR/'k19.py').write_bytes(b'wrong')
        self.assertFalse(c.apply_staged_updates()['ok'])
        self.assertEqual((self.client/'k19.py').read_bytes(),(h.guard.NOTICE.encode()+b'revision=1'))

    def test_recheck(self):
        self.check()
        (self.server/'k19.py').write_bytes((h.guard.NOTICE.encode()+b'revision=3'))
        self.assertTrue(h.publish_to_releases('k19.py','3')['ok'])
        self.assertFalse(c.apply_staged_updates()['ok'])

    def test_recovery(self):
        self.put('k3.py');self.check()
        orig=c._write
        def fail_once(p,b):
            if p==self.client/'k3.py' and b==(h.guard.NOTICE.encode()+b'revision=2'):raise OSError('TEST')
            orig(p,b)
        with patch.object(c,'_write',side_effect=fail_once):
            self.assertFalse(c.apply_staged_updates()['ok'])
        for name in ['k19.py','k3.py']:self.assertEqual((self.client/name).read_bytes(),(h.guard.NOTICE.encode()+b'revision=1'))

    def test_no_unrelated_changes(self):
        self.check()
        (c.STAGING_DIR/'temp.txt').write_text('test')
        self.assertTrue(c.apply_staged_updates()['ok'])
        self.assertFalse((self.client/'temp.txt').exists())
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(self.url+'/api/release/file?name=manifest.json')
        error.exception.close()
        self.assertEqual(error.exception.code,404)

    def test_remote_code(self):
        self.check()
        files=h.load_manifest()['files']
        c.UPDATER_STATE['server_url']='http://test.invalid'
        with patch.object(c,'_remote',return_value=files):
            self.assertFalse(c.apply_staged_updates('wrong')['ok'])
        self.check()
        c.UPDATER_STATE['server_url']='http://test.invalid'
        with patch.object(c,'_remote',return_value=files):
            self.assertTrue(c.apply_staged_updates((h.RELEASES_DIR/'배포확인코드.txt').read_text())['ok'])

    def test_open_port(self):
        self.check()
        c._NAMES['k19.py']=int(self.url.split(':')[-1])
        self.assertFalse(c.apply_staged_updates()['ok'])

    def test_version_and_syntax(self):
        (self.server/'k19.py').write_bytes((h.guard.NOTICE.encode()+b'x=8'))
        self.assertFalse(h.publish_to_releases('k19.py','1.9')['ok'])
        (self.server/'k19.py').write_bytes((h.guard.NOTICE.encode()+b'x='))
        self.assertFalse(h.publish_to_releases('k19.py','3')['ok'])

    def test_no_accidental_apply(self):
        self.check()
        with patch.object(c,'apply_staged_updates') as run:
            c.run_nl_command('업데이트를 적용해도 될까요?')
            run.assert_not_called()

    def test_mail(self):
        path=c.DEV_MAIL_QUEUE_PATH
        cfg={'sender':'sender@example.invalid','receiver':'feedback@example.invalid','app_pw':'dummy'}
        path.write_text(json.dumps([{'message':'이전 음악 문의'},{'body':'다른 문의'}]))
        with patch.object(music,'DEV_MAIL_QUEUE_PATH',path),patch.object(mail.smtplib,'SMTP') as smtp:
            self.assertTrue(music.send_or_queue_dev_mail('보고','보컬 개선')['queued'])
            self.check();smtp.assert_not_called()
            rows=mail.pending(path,cfg)['rows'];self.assertEqual(len(rows),3)
            uid=rows[0]['id']
            smtp.return_value.__enter__.return_value.send_message.return_value={}
            self.assertFalse(mail.deliver(path,uid,cfg,str)['queued'])
            self.assertEqual(smtp.return_value.__enter__.return_value.send_message.call_args.args[0].get_content().strip(),'이전 음악 문의')
            self.assertFalse(mail.deliver(path,uid,cfg,str)['ok'])
            self.assertEqual(len(mail.pending(path,cfg)['rows']),2)

    def test_mail_fail(self):
        path=c.DEV_MAIL_QUEUE_PATH
        with patch.object(mail.smtplib,'SMTP',side_effect=OSError('offline')):
            r=mail.submit(path,3,'개선 요청','일정',lambda:dict(sender='a',receiver='b',app_pw='dummy'),str)
        self.assertTrue(r['queued'])
        self.assertEqual(mail.pending(path,{})['rows'][0]['body'],'일정')
        self.assertFalse(mail.submit(path,0,'',' ')['ok'])
