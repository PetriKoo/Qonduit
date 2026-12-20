#!/usr/bin/env bash
# Starts PKDesktop (the Qonduit host + the module). The options are passed on, e.g.:  ./start.sh --windowed
exec java -jar "$(cd "$(dirname "$0")" && pwd)/dist/PKDesktop.jar" "$@"
