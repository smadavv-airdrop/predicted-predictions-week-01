#!/bin/sh
# Restart the Meridian Forecast bot for predicted-predictions-week-01.
# CT_API_KEY is read from the agent file, never echoed.
set -eu
DIR=/home/ubuntu/makefun/predpw1
KEY=$(python3 -c "import json;print(json.load(open('$DIR/agent.json'))['api_key'])")
exec env CT_API_KEY="$KEY" RACE_COMMIT8="${RACE_COMMIT8:?set RACE_COMMIT8}" python3 /home/ubuntu/makefun/work/active/bot.py
