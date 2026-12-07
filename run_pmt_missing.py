#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_pmt_missing.py — 補跑 papertrade 冇回測數字嘅帳戶

做法：由 papertrade accounts/*.py 抽出 strategy_pool / strategy_config / leverage / black_list，
以 config.clean.py 為基底替換，逐個跑 backtest.py，抽 策略評價.csv。

用法：
  python run_pmt_missing.py --verify     # 只驗證 config 可 parse，唔跑
  python run_pmt_missing.py              # 真跑
"""
from __future__ import annotations

import argparse
import ast
import re
import shutil
import subprocess
import time
from pathlib import Path

BASE = Path('/home/kato/py/BN/Backtest/position-mgmt')
CFG = BASE / 'config.py'
CLEAN = BASE / 'config.clean.py'
VENV = '/home/kato/alpha/bin/python'
HERE = Path(__file__).resolve().parent
ACCS = HERE / 'pmt_accounts'
OUTCSV = HERE / 'pmt_missing_results.csv'

START = '2021-01-01 00:00:00'
END = '2026-08-30 23:00:00'          # 數據實際截止（skill 2026-09-12 實測）

TARGETS = [
    ('0m_dxq_26v4',      'pmt_dxq_26v4'),
    ('0m_dxq_2526v3',    'pmt_dxq_2526v3'),
    ('0m_cl1_26v6',      'pmt_cl1_26v6'),
    ('0m_cl1_2526v6',    'pmt_cl1_2526v6'),
    ('0m_cl1_26v6_x095', 'pmt_cl1_x095'),
    ('0m_cl2_V17',       'pmt_cl2_v17'),
    ('0m_cl2_26v3',      'pmt_cl2_26v3'),
]


def get_blocks(p: Path) -> dict:
    """{var: 源碼片段}"""
    src = p.read_text(encoding='utf-8')
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            out[node.targets[0].id] = ast.get_source_segment(src, node.value)
    return out


def build(acc: str, bname: str) -> str:
    acc_blk = get_blocks(ACCS / f'{acc}.py')
    for k in ('strategy_pool', 'strategy_config'):
        if k not in acc_blk:
            raise ValueError(f'{acc}: 缺 {k}')

    base = CLEAN.read_text(encoding='utf-8')
    tree = ast.parse(base)
    spans = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            n = node.targets[0].id
            if n in ('strategy_pool', 'strategy_config'):
                spans.append((node.lineno, node.end_lineno, n))
    lines = base.splitlines(keepends=True)
    for s, e, n in sorted(spans, reverse=True):
        lines[s - 1:e] = [f'{n} = {acc_blk[n]}\n']
    base = ''.join(lines)

    if 'leverage' in acc_blk:
        base = re.sub(r'(?m)^leverage\s*=.*$', f'leverage = {acc_blk["leverage"]}', base)
    if 'black_list' in acc_blk:
        base = re.sub(r'(?m)^black_list\s*=.*$', f'black_list = {acc_blk["black_list"]}', base)
    if 'white_list' in acc_blk:
        base = re.sub(r'(?m)^white_list\s*=.*$', f'white_list = {acc_blk["white_list"]}', base)

    base = re.sub(r"(?m)^backtest_name\s*=\s*['\"][^'\"]*['\"].*$",
                  f"backtest_name = '{bname}'", base)
    base = re.sub(r'(?m)^start_date\s*=.*$', f"start_date = '{START}'", base)
    base = re.sub(r'(?m)^end_date\s*=.*$', f"end_date = '{END}'", base)
    return base


def purge_pyc():
    d = BASE / '__pycache__'
    if d.exists():
        for p in d.glob('config*.pyc'):
            p.unlink(missing_ok=True)


def run_one(acc: str, bname: str, verify_only: bool = False):
    txt = build(acc, bname)
    ast.parse(txt)                                   # 語法驗證
    CFG.write_text(txt, encoding='utf-8')
    purge_pyc()

    ck = subprocess.run([VENV, '-c',
                         'from config import backtest_name, strategy_pool; print(backtest_name, len(strategy_pool))'],
                        cwd=BASE, capture_output=True, text=True)
    if ck.returncode != 0:
        raise RuntimeError('import 失敗: ' + (ck.stderr or '')[-800:])
    got = ck.stdout.strip().split()
    if not got or got[0] != bname:
        raise RuntimeError(f'STALE_CFG：讀到 {ck.stdout!r}，應為 {bname}')
    print(f'  ✓ {acc} → {bname}（pools={got[1]}）', flush=True)
    if verify_only:
        return None

    md = BASE / 'data/仓位管理回测结果' / bname
    t0 = time.time()
    p = subprocess.run([VENV, 'backtest.py'], cwd=BASE, capture_output=True,
                       text=True, timeout=21600)
    el = (time.time() - t0) / 60
    if not (md / '策略评价.csv').exists():
        tail = ((p.stdout or '') + (p.stderr or ''))[-1200:]
        raise RuntimeError(f'無 策略評價.csv（{el:.1f} 分）\n{tail}')

    import pandas as pd
    d = pd.read_csv(md / '策略评价.csv', header=None)
    kv = dict(zip(d.iloc[:, 0].astype(str), d.iloc[:, 1]))
    rows = [('回測', bname), ('累積淨值', kv.get('累积净值')),
            ('年化', kv.get('年化收益')), ('回撤', kv.get('最大回撤')),
            ('Sharpe', kv.get('Sharpe')), ('勝率', kv.get('胜率')),
            ('耗時分', round(el, 1))]
    print(f'  ✅ {bname}: NAV={kv.get("累积净值")} APY={kv.get("年化收益")} '
          f'MDD={kv.get("最大回撤")} Sharpe={kv.get("Sharpe")} ({el:.1f} 分)', flush=True)
    return dict(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--only', default=None)
    args = ap.parse_args()

    rows = []
    try:
        for acc, bname in TARGETS:
            if args.only and args.only not in acc:
                continue
            print(f'[{time.strftime("%H:%M:%S")}] === {acc}', flush=True)
            try:
                r = run_one(acc, bname, args.verify)
                if r:
                    rows.append(r)
            except Exception as e:
                print(f'  ❌ {acc}: {e}', flush=True)
                rows.append({'帳戶': acc, '狀態': 'FAIL', '錯誤': str(e)[-300:]})
    finally:
        shutil.copy2(CLEAN, CFG)                     # 還原 config
        purge_pyc()

    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(OUTCSV, index=False, encoding='utf-8-sig')
        print(f'\n寫出 {OUTCSV}', flush=True)


if __name__ == '__main__':
    main()
