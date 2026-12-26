#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$PWD" == "$HOME/tiki_data_collection" ]] || { echo "Check unit paths first"; exit 1; }
test -x .venv/bin/python
test -f dashboard/server.py
units=("$PWD"/deploy/systemd/user/tiki-*)
systemd-analyze --user verify "${units[@]}"
if [[ ${1:-} == --check ]]; then exit 0; fi
if [[ ${1:-} != --install ]]; then echo 'Use --check or --install'; exit 2; fi
mkdir -p "$HOME/.config/systemd/user"
for unit in "${units[@]}"; do
    target="$HOME/.config/systemd/user/${unit##*/}"
    if ! cmp -s "$unit" "$target"; then install -m644 "$unit" "$target"; fi
done
systemctl --user daemon-reload
systemctl --user enable --now tiki-dashboard.service
systemctl --user restart tiki-dashboard.service
