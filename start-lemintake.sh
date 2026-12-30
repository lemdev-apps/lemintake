#!/bin/bash
# LemIntake — one-step starter for Linux.
# Run:  bash start-lemintake.sh
# Starts the app and opens it in your browser. Press Control-C
# in this terminal to stop LemIntake.
cd "$(dirname "$0")" || exit 1
echo "Starting LemIntake..."
if ! command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "Python 3 is not on this machine yet, and LemIntake needs it."
  echo "Install python3 from your system's package manager, then"
  echo "run this starter again."
  exit 1
fi
python3 app.py 8790 &
APP_PID=$!
sleep 2
xdg-open "http://127.0.0.1:8790/" 2>/dev/null || \
  echo "Now open this in your browser: http://127.0.0.1:8790/"
echo ""
echo "LemIntake is running — your browser should be showing it."
echo "Press Control-C here to stop LemIntake."
wait $APP_PID
