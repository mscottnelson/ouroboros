#!/bin/sh
# Ouroboros's installer: the service, the web app and the helpers (ouroboros-task, ouroboros-artifact, ...), under
# ~/.local/share/ouroboros. It needs herdr-core (hc); the Herdr app is optional (it gets an "Open Ouroboros" button).
# ./install.sh [--root DIR] [--dry-run] [--no-hooks] ...   (bin/ouroboros install --help for all)
# Run it again to update; `ouroboros uninstall` takes it all back out.
here=$(cd "$(dirname "$0")" && pwd -P)
command -v python3 >/dev/null 2>&1 || { echo "Ouroboros needs python3 (3.8 or newer)." >&2; exit 1; }
exec python3 "$here/bin/ouroboros" install "$@"
