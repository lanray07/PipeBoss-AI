#!/usr/bin/env bash
set -euo pipefail
app_path="$1"
output="$2"
locales="$3"
devices="$(python3 tools/select-simulators.py)"
while read -r kind udid; do
  xcrun simctl boot "$udid" || true
  xcrun simctl bootstatus "$udid" -b
  xcrun simctl status_bar "$udid" override --time '9:41' --batteryState charged --batteryLevel 100
  xcrun simctl ui "$udid" appearance light
  xcrun simctl install "$udid" "$app_path"
  for locale in $locales; do
    mkdir -p "$output/$locale/$kind"
    for screen in dashboard diagnosis result skills tools learning; do
      xcrun simctl terminate "$udid" com.pipebossai.app || true
      started="$(date +%s)"
      xcrun simctl launch "$udid" com.pipebossai.app --capture-screen "$screen" --capture-language "$locale"
      sleep 4
      container="$(xcrun simctl get_app_container "$udid" com.pipebossai.app data)"
      python3 - "$container/Documents/capture-proof.json" "$locale" "$screen" "$started" <<'PY'
import json, sys
proof = json.load(open(sys.argv[1]))
assert proof['locale'] == sys.argv[2] and proof['screen'] == sys.argv[3], 'Wrong capture locale/screen'
assert proof['createdAt'] >= int(sys.argv[4]), 'Stale capture proof'
assert sys.argv[2] == 'en' or proof['localizedSkillsTitle'] != 'Your Skills', 'English fallback in localized capture'
PY
      cp "$container/Documents/capture-proof.json" "$output/$locale/$kind/$screen.json"
      xcrun simctl io "$udid" screenshot "$output/$locale/$kind/$screen.png"
    done
  done
  xcrun simctl shutdown "$udid"
done <<< "$devices"
