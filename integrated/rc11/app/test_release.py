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

    def test_music_natural_language_settings(self):
        root=self.client
        with patch.object(music,"STATE_PATH",root/"music.json"), patch.object(music,"OUT_MUSIC_DIR",root/"music_out"), patch.object(music,"generate_and_save_song") as generate:
            self.assertTrue(music.run_nl_command("트로트 여성 110 BPM 8마디 설정")["ok"])
            st=music._load_state()
            self.assertEqual((st["bpm"],st["bars"],st["singer_preset"]),(110,8,"trot_queen"))
            self.assertTrue(music.run_nl_command("코러스 0% 설정")["ok"])
            self.assertEqual(music._load_state()["vocal_chorus"],0)
            self.assertIn("설정을 찾지 못했습니다",music.run_nl_command("모르는말")["reply"])
            generate.assert_not_called()

    def test_music_question_and_lyrics_do_not_generate(self):
        root=self.client
        with patch.object(music,"STATE_PATH",root/"music.json"),patch.object(music,"generate_and_save_song") as gen:
            for query in ("작곡하지 마","작곡할 수 있니?","가사: 우리 노래를 불러줘"):
                self.assertTrue(music.run_nl_command(query)["ok"])
            self.assertEqual(music._load_state()["lyrics"],"우리 노래를 불러줘")
            self.assertTrue(music.run_nl_command("EQ OFF")["ok"])
            self.assertFalse(music._load_state()["vocal_eq"])
            gen.assert_not_called()

    def test_music_zero_chorus_and_resample(self):
        import array,io,wave
        root=self.client
        # A preset with built-in harmony must also obey 0% chorus.
        note=dict(start=0,dur=0.15,pitch=60,vowel="아",vel=100,is_chorus=True)
        preset=music.SINGER_PRESETS["choir_harmony"]
        a,b=music._render_vocal_pure_python([note],1200,8000,preset,0)
        self.assertEqual(a,b)
        c,d=music._render_vocal_pure_python([note],1200,8000,preset,1)
        self.assertNotEqual(c,d)
        def pcm(rate):
            buf=io.BytesIO()
            with wave.open(buf,"wb") as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate)
                w.writeframes(array.array("h",[1000]*rate).tobytes())
            return buf.getvalue()
        mr=root/"mr.wav";mr.write_bytes(pcm(8000))
        mixed=root/"mixed.wav"
        music.mix_mr_and_vocal_wav(mr,pcm(16000),mixed,offset_ms=100,chorus_amt=0)
        with wave.open(str(mixed),"rb") as w:
            self.assertEqual((w.getframerate(),w.getnchannels(),w.getnframes()),(8000,2,8800))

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
