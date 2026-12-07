#!/bin/bash
# 等 bn300 批次 worker 完成後，自動補跑 papertrade 缺回測嘅 7 個帳戶
# 啟動：setsid nohup bash run_pmt_after_batch.sh > /dev/null 2>&1 < /dev/null & disown
# 停：kill $(cat pmt_after_batch.pid) 或 pkill -f "run_pmt_after_batch[.]sh"
cd /home/kato/py/BN/Task || exit 1
LOG=/home/kato/py/BN/Task/pmt_after_batch.log
echo $$ > /home/kato/py/BN/Task/pmt_after_batch.pid
echo "[$(date '+%F %T')] 排隊開始，等 run_batch worker 完成…" >> "$LOG"

# 不自匹配 regex：run_batch[.]py 唔會匹配到本腳本
while pgrep -f "run_batch[.]py --mode worker" > /dev/null; do
    sleep 300
done

echo "[$(date '+%F %T')] ✅ batch 完成，開始補跑 papertrade 回測" >> "$LOG"
/home/kato/alpha/bin/python -u /home/kato/py/BN/Task/run_pmt_missing.py >> "$LOG" 2>&1
echo "[$(date '+%F %T')] 🏁 補跑結束（見 pmt_missing_results.csv）" >> "$LOG"
