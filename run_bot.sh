#!/bin/zsh
# Runs the crossover bot once. The bot writes its own log to logs/bot.log.
# Called every weekday at the market open by launchd (see com.tradingbot.crossover.plist).
cd "$(dirname "$0")" || exit 1
.venv/bin/python bot.py > /dev/null
