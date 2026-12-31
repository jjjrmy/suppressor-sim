#!/usr/bin/env bash
# run_modal.sh <big|small|h100|l4> <script>: run one script in one Modal container and keep its log in logs/.
cd "$(dirname "$0")/.."
mkdir -p logs
uvx modal run modal_app.py --where "$1" --script "$2" 2>&1 | tee "logs/${2%.sh}.txt"
