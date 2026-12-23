# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
import os,unittest,tempfile,contextlib
from pathlib import Path
from unittest.mock import patch,Mock
import koogle_m4_care as care
import koogle_main as hub
import k19

class Integrated(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        d=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(care,'DB_PATH',d/'test.db'))
        care.init_db()

    def assign(self,who,start='',end=''):
        return care.assign_emergency_sub('김영희',who,'2026-12-22','시험',start,end)

    def test_duplicate(self):
        self.assertTrue(self.assign('A','13:00','14:00')['ok'])
        self.assertFalse(self.assign('A','13:30','15:00')['ok'])
        self.assertTrue(self.assign('A','14:00','15:00')['ok'])

    def test_overlap(self):
        a=self.assign('A','13:00','14:00')
        b=self.assign('B','13:15','14:15')
        self.assertNotEqual(a['sub_caregiver'],b['sub_caregiver'])
        self.assertFalse(self.assign('C','13:30','13:45')['ok'])

    def test_day(self):
        self.assertTrue(self.assign('A')['ok'])
        self.assertFalse(self.assign('A','13:00','14:00')['ok'])

    def test_invalid(self):
        self.assertFalse(self.assign('A','14:00','13:00')['ok'])
        self.assertFalse(self.assign('A','14:00','')['ok'])

    def test_hub_only(self):
        with patch.object(hub,'PROCS',{}),patch.object(hub,'_port_open',side_effect=[False,True,True]),patch.object(hub.subprocess,'Popen',return_value=Mock(**{'poll.return_value':None})) as launch:
            hub.start_module('m1')
            self.assertEqual(launch.call_args.kwargs['env']['KOOGLE_NO_BROWSER'],'1')

    def test_portal_rejects_special_ip_ranges(self):
        for address in ("127.0.0.1","10.0.0.1","100.64.0.1","169.254.169.254",
                        "224.0.0.1","0.0.0.0","::1","::ffff:127.0.0.1","ff02::1"):
            with patch.object(k19.socket,"getaddrinfo",return_value=[(None,None,None,None,(address,0))]):
                self.assertFalse(k19._is_safe_public_url("https://example.invalid")[0],address)
        with patch.object(k19.socket,"getaddrinfo",return_value=[]):
            self.assertFalse(k19._is_safe_public_url("https://example.invalid")[0])
        with patch.object(k19.socket,"getaddrinfo",return_value=[(None,None,None,None,("8.8.8.8",0))]):
            self.assertTrue(k19._is_safe_public_url("https://example.invalid")[0])

    def test_portal_title_weighted_ranking(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(k19,"FTS_DB_PATH",Path(tmp)/"fts.sqlite3"):
            k19.init_fts_db()
            k19.fts_upsert("title","테스트 키워드","","일반 정보")
            k19.fts_upsert("body","일반 정보","","테스트 키워드")
            result=k19.fts_search("키워드")
            self.assertEqual(len(result),2)
            self.assertEqual(result[0]["title"],"테스트 키워드")

    def test_portal(self):
        self.assertIn('jumpModule(2,',k19.HTML_PORTAL)
        self.assertIn('jumpModule(5,',k19.HTML_PORTAL)
        self.assertEqual(k19.PAGE_SIZE,12)

if __name__=='__main__':
    unittest.main()
