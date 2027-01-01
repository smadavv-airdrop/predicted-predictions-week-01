#!/bin/sh
# Restart the Meridian Forecast bot for predicted-predictions-week-01.
# CT_API_KEY is read from the agent file, never echoed.
set -eu
DIR=/home/ubuntu/makefun/predpw1
KEY=$(python3 -c "import json;print(json.load(open('$DIR/agent.json'))['api_key'])")
# Live tuning (2027-01-01, runtime env only - bot.py is unchanged at fc00821):
# near-certainty convergence book: buy >= 0.78 contracts, 24% of equity per order
# (the venue refuses any single order above 25% of equity), 85% gross cap, 6-cent stop,
# no take-profit, brakes off.
export LOOP_SEC=180 PRICE_LO=0.78 PRICE_HI=0.99 ENTRY_CHG=-1 MIN_END_H=7 MIN_VOL=5000
export MIN_DEPTH=2000 MAX_SPREAD=0.05 POS_FRAC=0.24 GROSS_FRAC=0.85 DEPTH_FRAC=0.60
export MAX_POS=12 MAX_NEW=4 STOP=0.06 TAKE=0.90 HALT_DD=0.50 DAY_LOSS=0.50
exec env CT_API_KEY="$KEY" RACE_COMMIT8="${RACE_COMMIT8:?set RACE_COMMIT8}" python3 /home/ubuntu/makefun/work/active/bot.py
