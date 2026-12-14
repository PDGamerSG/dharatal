#!/bin/sh
# Rebuild ../Dharatal-Pitch.pptx, then render it for checking: PDF plus one PNG per slide in ../check/.
set -e
cd "$(dirname "$0")"
NODE_PATH="$PWD/node_modules" node deck.js "../Dharatal_Pitch.pptx"
python3 "/Users/admin/.claude/skills/hackathonppt/scripts/render_check.py" "../Dharatal_Pitch.pptx" ../check
