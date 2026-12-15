#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x /usr/bin/python3 ]; then
    exec /usr/bin/python3 -B setup_user.py uninstall "$@"
fi
if command -v python3 >/dev/null 2>&1; then
    exec python3 -B setup_user.py uninstall "$@"
fi
echo 'Python 3.10+ required / Se necesita Python 3.10 o posterior.' >&2
exit 1
