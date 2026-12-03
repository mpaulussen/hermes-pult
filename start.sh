#!/bin/sh
# Startet das Pult mit Hermes' eigenem Python. So hat es denselben Modellzugang, dieselbe Freigabe-Prüfung
# und dasselbe Protokoll wie der Chat. Eigene Pfade gehören in pult.conf (siehe pult.conf.beispiel).
cd "$(dirname "$0")" || exit 1
[ -f pult.conf ] && . ./pult.conf
: "${HERMES_AGENT:=$HOME/.hermes/hermes-agent}"
: "${HERMES_HOME:=$HOME/.hermes/profiles/markus-welt}"
: "${PULT_PLUGINS:=$HERMES_HOME/plugins}"
if [ -z "${HERMES_PYTHON:-}" ]; then
    HERMES_PYTHON=$(ls -d "$HOME"/.hermes/tools/python-*/bin/python3 2>/dev/null | tail -n 1)
fi
if [ ! -x "$HERMES_PYTHON" ]; then
    echo "Hermes' Python nicht gefunden. Trag HERMES_PYTHON in pult.conf ein." >&2
    exit 1
fi
export HERMES_AGENT HERMES_HOME PULT_PLUGINS
exec "$HERMES_PYTHON" -I -c "import os, sys, runpy
sys.path.insert(0, os.environ['HERMES_AGENT'])
try:
    import hermes_bootstrap
except Exception:
    pass
runpy.run_path('server/pult.py', run_name='__main__')"
