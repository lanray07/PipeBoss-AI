#!/usr/bin/env bash
set -euo pipefail
app_path="$1"
output="$2"
locales="$3"
screens="${CAPTURE_SCREENS:-all}"
if [ "$screens" = all ]; then screens='dashboard diagnosis result skills tools learning'; fi
for screen in $screens; do
  case "$screen" in dashboard|diagnosis|result|skills|tools|learning|pack-light|pack-dark|pack-large) ;; *) echo 'Unknown capture screen' >&2; exit 1;; esac
done
devices="$(python3 tools/select-simulators.py)"
while read -r kind udid; do
  if [ -n "${CAPTURE_DEVICE_KIND:-}" ] && [ "$kind" != "$CAPTURE_DEVICE_KIND" ]; then continue; fi
  xcrun simctl boot "$udid" || true
  xcrun simctl bootstatus "$udid" -b
  xcrun simctl status_bar "$udid" override --time '9:41' --batteryState charged --batteryLevel 100
  xcrun simctl ui "$udid" appearance light
  xcrun simctl install "$udid" "$app_path"
  for locale in $locales; do
    mkdir -p "$output/$locale/$kind"
    for screen in $screens; do
      case "$screen" in
        pack-dark|pack-large) xcrun simctl ui "$udid" appearance dark ;;
        *) xcrun simctl ui "$udid" appearance light ;;
      esac
      nonce="$(uuidgen)"
      # A fresh process reliably applies the requested fixture and locale.
      # URL delivery left the previous screen active on the CI simulator.
      xcrun simctl terminate "$udid" com.pipebossai.app >/dev/null 2>&1 || true
      xcrun simctl launch "$udid" com.pipebossai.app --capture-screen "$screen" --capture-language "$locale" --capture-nonce "$nonce"
      container="$(xcrun simctl get_app_container "$udid" com.pipebossai.app data)"
      python3 - "$container/Documents/capture-proof.json" "$locale" "$screen" "$nonce" <<'PY'
import json, sys, time
deadline = time.monotonic() + 25
while True:
    try:
        proof = json.load(open(sys.argv[1]))
        if proof['locale'] == sys.argv[2] and proof['screen'] == sys.argv[3] and proof.get('nonce') == sys.argv[4]:
            break
    except (OSError, ValueError):
        pass
    if time.monotonic() >= deadline:
        print('Expected capture:', sys.argv[2:])
        print('Observed capture:', proof if 'proof' in locals() else 'missing')
        raise RuntimeError('Capture did not render the requested locale and screen')
    time.sleep(0.25)
assert sys.argv[2] == 'en' or proof['localizedSkillsTitle'] != 'Your Skills', 'English fallback in localized capture'
PY
      sleep 1
      cp "$container/Documents/capture-proof.json" "$output/$locale/$kind/$screen.json"
      xcrun simctl io "$udid" screenshot "$output/$locale/$kind/$screen.png"
    done
  done
  xcrun simctl shutdown "$udid"
done <<< "$devices"
