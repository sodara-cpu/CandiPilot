#!/bin/bash
# CandiPilot : installe l'extension dans ~/CandiPilot/extension et la tient à jour toute seule (toutes les 30 min).
# Usage : curl -fsSL __BASE__/install/mac.sh | bash
set -euo pipefail
DIR="$HOME/CandiPilot"
mkdir -p "$DIR"
echo "__BASE__" > "$DIR/base_url"

cat > "$DIR/update.sh" <<'EOS'
#!/bin/bash
# Télécharge la dernière extension CandiPilot si elle a changé. Le manifeste est copié en dernier :
# l'extension ne se recharge qu'une fois tous les fichiers en place.
set -euo pipefail
DIR="$HOME/CandiPilot"; BASE="$(cat "$DIR/base_url")"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
curl -fsSL --max-time 120 "$BASE/extension.zip" -o "$TMP/e.zip"
unzip -q "$TMP/e.zip" -d "$TMP"
SRC="$TMP/candipilot-extension"; DST="$DIR/extension"
ver() { sed -n 's/.*"version": *"\([0-9.]*\)".*/\1/p' "$1" 2>/dev/null | head -1; }
NEW="$(ver "$SRC/manifest.json")"; OLD="$(ver "$DST/manifest.json" || true)"
if [ -n "$NEW" ] && [ "$NEW" != "$OLD" ]; then
  mkdir -p "$DST"
  find "$DST" -mindepth 1 -maxdepth 1 ! -name manifest.json -exec rm -rf {} +
  for f in "$SRC"/*; do [ "$(basename "$f")" = manifest.json ] || cp -R "$f" "$DST/"; done
  cp "$SRC/manifest.json" "$DST/manifest.json"
  echo "$(date '+%Y-%m-%d %H:%M:%S') extension ${OLD:-absente} -> $NEW" >> "$DIR/update.log"
fi
EOS
chmod +x "$DIR/update.sh"
"$DIR/update.sh"

if [ "${CANDIPILOT_NO_SCHEDULER:-0}" != "1" ]; then
  PLIST="$HOME/Library/LaunchAgents/app.candipilot.update.plist"
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$PLIST" <<EOP
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>app.candipilot.update</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/update.sh</string></array>
  <key>StartInterval</key><integer>1800</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardErrorPath</key><string>$DIR/update.err</string>
</dict></plist>
EOP
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
fi

echo ""
echo "CandiPilot est installé dans : $DIR/extension (version $(sed -n 's/.*"version": *"\([0-9.]*\)".*/\1/p' "$DIR/extension/manifest.json" | head -1))"
echo "Mises à jour automatiques : toutes les 30 minutes."
echo ""
echo "Dernière étape, une seule fois : dans Chrome, ouvre chrome://extensions, active le Mode développeur,"
echo "retire l'ancienne CandiPilot si elle existe, clique « Charger l'extension non empaquetée » et choisis ce dossier."
open "$DIR" 2>/dev/null || true
