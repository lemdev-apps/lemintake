#!/bin/bash
# LemIntake — double-click starter for Mac.
# Starts the app and opens it in your browser. Keep the little
# window this opens while you work; close it to stop LemIntake.
cd "$(dirname "$0")" || exit 1
echo "Starting LemIntake..."
if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "Python 3 is not on this Mac yet, and LemIntake needs it."
  echo "It is a free download from python.org — install it, then"
  echo "double-click this file again."
  echo ""
  echo "Press any key to close this window."
  read -n 1 -s
  exit 1
fi
python3 app.py 8790 &
APP_PID=$!
sleep 2
open "http://127.0.0.1:8790/" 2>/dev/null || \
  echo "Now open this in your browser: http://127.0.0.1:8790/"
echo ""
echo "LemIntake is running — your browser should be showing it."
echo "Keep THIS window open while you use LemIntake."
echo "To stop LemIntake, close this window or press Control-C."
wait $APP_PID
