# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
import unittest, tempfile,sqlite3,json,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import k3 as k

class TestStock(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for key in ('DB_PATH','STATE_PATH','VAULT_KEY_PATH'):
            m=patch.object(k,key,Path(temp.name)/key)
            m.start()
            self.addCleanup(m.stop)
        k.init_db()
        self.db=k._db_conn()
        self.addCleanup(self.db.close)
        self.db.execute("UPDATE universe_100 SET price=10000")
        self.db.commit()

    def metric(self):
        return k._portfolio_metrics(self.db,k._load_cfg())

    def buy(self,n=10):
        self.assertTrue(k.buy_stock("005930",custom_qty=n)["ok"])

    def test_broker_guide_is_read_only(self):
        self.buy()
        before = self.metric()
        with patch.object(k, "_explicit_order") as order, patch.object(k, "_call_gemini_advisor") as ai:
            for query in k._BROKER_GUIDE_COMMANDS:
                result = k.run_nl_command(query)
                self.assertTrue(result["ok"])
                self.assertIn("모의투자 전용", result["reply"])
                self.assertIn("토스증권", result["reply"])
                self.assertEqual(before, self.metric())
            order.assert_not_called()
            ai.assert_not_called()

    def test_kis_check_does_not_claim_remote_connection(self):
        cfg=k._load_cfg()
        cfg.update(kis_app_key=k.vault_encrypt("dummy-key"),kis_app_secret=k.vault_encrypt("dummy-secret"),kis_account=k.vault_encrypt("12345678-01"))
        k._save_cfg(cfg)
        with patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            r=k.check_kis_connection()
        self.assertTrue(r["ok"])
        self.assertIn("원격" if "원격" in r["message"] else "실제 증권사",r["message"])
        self.assertIn("검증되지 않았습니다",r["message"])
        self.assertNotIn("12345678",r["message"])

    def test_sell_sequence(self):
        self.buy(400)
        for pct,qty in [(15,340),(30,238),(50,119),(100,0)]:
            self.assertTrue(k.manual_sell(code_or_name="005930",sell_pct=pct)["ok"])
            self.assertEqual(self.metric()["stock_val"],qty*10000)

    def test_sell_buttons(self):
        import re
        self.assertEqual(re.findall(r'onclick="manualSellPct[(]([0-9]+)[)]"',k.HTML_STOCK),["15","30","50","100"])

    def test_keep_last_share(self):
        self.buy(1)
        for pct in [15,30,50]:
            self.assertFalse(k.manual_sell(code_or_name="005930",sell_pct=pct)["ok"])
        self.assertTrue(k.manual_sell(code_or_name="005930",sell_pct=100)["ok"])

    def test_quantity(self):
        self.buy(10)
        self.assertFalse(k.manual_sell(code_or_name="005930",custom_qty=11)["ok"])
        self.assertTrue(k.manual_sell(code_or_name="005930",custom_qty=3)["ok"])
        self.assertEqual(self.metric()["stock_val"],70000)

    def price(self,value):
        self.db.execute("UPDATE positions SET cur_price=?",(value,))
        self.db.commit()

    def test_questions(self):
        self.buy()
        with patch.dict(k.AUTO_STATE,auto_full_on=False),patch.object(k,'_call_gemini_advisor') as gem:
            for s in ("삼성전자 5주 매도해도 될까?", "자동매매 켜도 돼?", "전량 청산해야 할까?", "삼성전자 3주 매수해도 될까?"):
                self.assertIn('10주',k.run_nl_command(s)['reply'])
                self.assertEqual(self.metric()['stock_val'],100000)
            self.assertFalse(k.AUTO_STATE['auto_full_on'])
            gem.assert_not_called()

    def test_explicit_order(self):
        self.buy()
        self.assertIn('[모의 주문]',k.run_nl_command("삼성전자 3주 매도")['reply'])
        self.assertEqual(self.metric()['stock_val'],70000)

    def test_labels(self):
        self.buy()
        for price,tag in [(9600,"위험"),(9900,"관망"),(10000,"보유"),(11600,"분할 매도"),(15000,"전량 매도")]:
            self.price(price)
            self.assertIn("["+tag+"] 삼성전자",k._advice("삼성전자 매도 시점"))

    def test_watch(self):
        self.buy()
        with patch.object(k,"_last_signals",{}):
            self.assertTrue(k.watch_holdings())
            self.assertFalse(k.watch_holdings())
            self.price(9700)
            self.assertIn("[위험]",k.watch_holdings()[0])
            self.assertFalse(k.watch_holdings())

    def test_no_execution(self):
        self.buy()
        self.price(9600)
        self.assertFalse(k.run_minute_adjustment(False,execute=False)['events'])
        self.assertEqual(self.metric()['stock_val'],96000)

    def test_matching(self):
        self.buy()
        self.price(11600)
        self.assertIn('3주를',k._advice("삼성전자"))
        self.assertIn('[분할 매도]',k.run_minute_adjustment(False,execute=True)['events'][0])
        self.assertEqual(self.metric()['stock_val'],81200)

    def test_full_exit_priority(self):
        self.buy()
        self.price(15000)
        self.assertIn('[전량 매도]',k.run_minute_adjustment(False,execute=True)['events'][0])
        self.assertEqual(self.metric()['stock_val'],0)

    def test_single_worker(self):
        self.buy()
        self.price(9600)
        with patch.dict(k.AUTO_STATE,auto_minute_on=True,auto_full_on=True),patch.object(k.time,"sleep",side_effect=[None,StopIteration]),patch.object(k.random.Random,'uniform',return_value=0),patch.object(k,'auto_buy_top_candidates',return_value={'ok':False}) as buy,patch.object(k,'run_daily_settlement'):
            with self.assertRaises(StopIteration):k._minute_worker()
            buy.assert_called_once_with(1,exclude={'005930'})
            self.assertEqual(self.metric()['stock_val'],0)

    def test_all_series(self):
        for row in self.db.execute("SELECT code FROM universe_100 WHERE is_active=1 LIMIT 5").fetchall():
            self.assertTrue(k.buy_stock(row[0],custom_qty=2,is_manual=True)['ok'])
        self.assertEqual(len(k.holding_trends()['series']),5)
        self.assertEqual(len({s['code'] for s in k.holding_trends()['series']}),5)

    def test_observations(self):
        self.buy()
        with patch.object(k.time,'time',return_value=3000):
            k.holding_trends()
            self.price(9700)
            self.assertEqual(len(k.holding_trends()['series'][0]['points']),1)
        with patch.object(k.time,'time',return_value=3030):
            self.price(10500)
            self.assertEqual([p['price'] for p in k.holding_trends()['series'][0]['points']],[9700,10500])
        with patch.object(k.time,'time',return_value=5000):
            self.assertEqual(len(k.holding_trends()['series'][0]['points']),1)

    def test_repurchase(self):
        self.buy()
        old=k.holding_trends()['series'][0]['id']
        k.manual_sell(code_or_name='005930',sell_pct=100)
        self.assertEqual(k.holding_trends()['series'],[])
        self.buy()
        self.assertNotEqual(old,k.holding_trends()['series'][0]['id'])

    def test_transfer(self):
        from import_sim import transfer
        self.buy()
        dest=k.DB_PATH.with_name('imported.db')
        self.assertEqual(transfer(k.DB_PATH,dest),1)
        with self.assertRaises(FileExistsError):transfer(k.DB_PATH,dest)
        with patch.object(k,'DB_PATH',dest):
            k.init_db()
            self.assertEqual(k.holding_trends()['series'][0]['qty'],10)

    def test_portal_intent(self):
        import k19
        with patch.object(k19,'_append_chat'),patch.object(k19,'run_slot_logic',return_value={'explanation':'ok'}) as run:
            k19.run_nl_command('A와 B의 차이점은?')
            run.assert_called_once_with(['A','B'],'EOR')

    def test_exit(self):
        self.buy()
        self.db.execute("UPDATE positions SET cur_price=9700")
        self.db.commit()
        with patch.object(k.random.Random,"uniform",return_value=-.02):
            k.run_minute_adjustment()
        self.assertEqual(self.metric()['cash'],99995060)
        self.assertEqual(self.metric()['today_realized_won'],-4940)
        self.assertEqual(self.metric()['holding_count'],0)

    def test_partial(self):
        self.buy()
        self.db.execute("UPDATE positions SET cur_price=11600")
        self.db.commit()
        k.run_minute_adjustment(False)
        k.run_minute_adjustment(False)
        self.assertEqual(self.metric()['today_realized_won'],4800)
        self.assertEqual(self.metric()['stock_val'],81200)

    def test_emergency(self):
        self.buy(5000)
        self.db.execute("UPDATE positions SET cur_price=9600")
        self.db.commit()
        k.emergency_liquidate_all()
        self.assertTrue(self.metric()['daily_loss_halted'])
        self.assertFalse(k.auto_buy_top_candidates()['ok'])

    def test_rollback(self):
        self.db.execute("CREATE TRIGGER fail BEFORE INSERT ON trade_logs BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            k.buy_stock("005930",custom_qty=5)
        self.assertEqual(self.metric()['cash'],100000000)
        self.assertEqual(self.metric()['holding_count'],0)

    def test_sector(self):
        self.buy()
        self.assertTrue(k.buy_stock('000660',custom_qty=1)['ok'])
        self.db.execute("UPDATE universe_100 SET is_active=0")
        self.db.execute("UPDATE universe_100 SET is_active=1,ma20=2,ma60=1,momentum_score=100,sector='반도체' WHERE code='NVDA'")
        self.db.execute("UPDATE universe_100 SET is_active=1,ma20=2,ma60=1,momentum_score=1,sector='기타' WHERE code='MSFT'")
        self.db.commit()
        self.assertTrue(k.auto_buy_top_candidates()['ok'])
        self.assertEqual(self.db.execute("SELECT count(*) FROM positions WHERE code='MSFT'").fetchone()[0],1)

    def test_concurrent(self):
        with ThreadPoolExecutor(6) as t:
            self.assertEqual(sum(x['ok'] for x in t.map(lambda _: k.buy_stock("005930"),range(6))),1)

    def test_invalid(self):
        self.buy()
        for q in ("","%","_"):
            self.assertFalse(k.manual_sell(code_or_name=q)['ok'])
        for n in (-1,0,1.5):
            self.assertFalse(k.manual_sell(code_or_name="005930",custom_qty=n)['ok'])
        self.assertFalse(k.buy_stock("삼성")['ok'])

    def test_reload(self):
        self.buy()
        k.init_db()
        self.assertEqual(self.metric()['cash'],99900000)
        self.assertEqual(k._load_cfg()['mode'],'sim')

    def test_old_wallet(self):
        self.db.execute("DROP TABLE sim_wallet")
        self.db.commit()
        k.STATE_PATH.write_text(json.dumps({'cash':3500000,'mode':'real','real_unlock':True}))
        k.init_db()
        self.assertEqual(self.metric()['cash'],3500000)
        self.assertFalse(k._load_cfg()['real_unlock'])

if __name__=='__main__':
    unittest.main(verbosity=2)
