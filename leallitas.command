#!/bin/bash
cd "$(dirname "$0")"
if [ -f .running_pids ]; then
  while read -r pid; do
    if [ -n "$pid" ]; then
      kill "$pid" 2>/dev/null || true
    fi
  done < .running_pids
  rm -f .running_pids
fi
rm -f tunnel_url.txt
echo "A Karácsonyi Kígyós-Létrás szerver leállítva."
