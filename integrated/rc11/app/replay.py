# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
"""한 종목의 첫 시가 매수 후 종가 신호로 다음 시가에 매도하는 별도 비교 도구."""
import argparse, csv, math, datetime
import k3 as k

def replay(rows, cost, qty, use_rules):
    if not 0<=cost<10000 or qty<=0 or len(rows)<2:
        raise ValueError("비용, 수량 및 기간을 확인하세요.")
    rate=cost/10000
    entry=rows[0][1]
    initial=entry*qty*(1+rate)
    peak=entry
    peak_asset=initial
    cash=0
    pending=0
    armed=partial=False
    mdd=0
    sales=[]
    for i,(date,opening,close) in enumerate(rows):
        if pending:
            cash+=pending*opening*(1-rate)
            sales.append((date,opening,pending))
            qty-=pending
            pending=0
        if i==len(rows)-1 and qty:
            sales.append((date,close,qty))
            cash+=qty*close*(1-rate)
            qty=0
        asset=cash+qty*close*(1-rate)
        peak_asset=max(peak_asset,asset)
        mdd=min(mdd,100*(asset/peak_asset-1))
        if not qty or not use_rules:
            continue
        peak=max(peak,close)
        ret=100*(close-entry)/entry
        armed=armed or ret>=k.TAKE_PROFIT_BREAKEVEN
        if ret<=k.STOP_LOSS_PCT or ret>=k.TAKE_PROFIT_CAP or (armed and ret<=1):
            pending=qty
        elif ret>=k.TAKE_PROFIT_PARTIAL and not partial and qty>=2:
            pending=max(1,int(qty*.3))
            partial=True
        elif 100*(peak-entry)/entry>=k.TRAILING_TRIGGER and 100*(peak-close)/peak>=k.TRAILING_DROP:
            pending=qty
    return 100*(cash/initial-1),mdd,sales

def read(path):
    rows=[]
    with open(path,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            date=datetime.date.fromisoformat(r['date'])
            prices=float(r['open']),float(r['close'])
            if (rows and date<=rows[-1][0]) or not all(math.isfinite(v) and v>0 for v in prices):
                raise ValueError("날짜 오름차순과 양수 가격을 확인하세요.")
            rows.append((date,*prices))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('csv')
    p.add_argument('--bps',required=True,type=float,help='한 방향 비용 합계. 1bp는 0.01%%')
    p.add_argument('--qty',type=int,default=10)
    args=p.parse_args()
    data=read(args.csv)
    for label in ('매도 규칙','단순 보유'):
        net,dd,sales=replay(data,args.bps,args.qty,label=='매도 규칙')
        print(f'{label} | 비용 차감 수익률 {net:+.2f}% | 최대 낙폭 {dd:.2f}%')
        for date,price,q in sales:
            print(f'  {date} 매도 {q}주 × {price:g}')
