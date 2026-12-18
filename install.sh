#!/usr/bin/env bash
set -e

APP_DIR="$HOME/.local/share/Deck-Radio-PTT"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"

mkdir -p "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR"
cp -f app.py radio_client.py requirements.txt run.sh "$APP_DIR/"
cp -f README.md "$APP_DIR/"

python3 -m pip install --user -r "$APP_DIR/requirements.txt"

cat > "$BIN_DIR/Deck-Radio-PTT" <<'EOF'
#!/usr/bin/env bash
exec python3 "$HOME/.local/share/Deck-Radio-PTT/app.py"
EOF
chmod +x "$BIN_DIR/Deck-Radio-PTT"

cat > "$DESKTOP_DIR/Deck-Radio-PTT.desktop" <<'EOF'
[Desktop Entry]
Name=Deck Radio PTT
Comment=Rádio PTT Nextel para Steam Deck
Exec=/home/deck/.local/bin/Deck-Radio-PTT
Terminal=false
Type=Application
Categories=AudioVideo;Network;
StartupNotify=true
EOF
chmod +x "$DESKTOP_DIR/Deck-Radio-PTT.desktop"

echo "Deck-Radio-PTT instalado."
