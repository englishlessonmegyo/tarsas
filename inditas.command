#!/bin/bash
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "Karácsonyi Kígyós-Létrás szerver és online alagút indítása..."
python3 inditas.py
