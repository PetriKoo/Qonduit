#!/usr/bin/env bash
# Käynnistää PKDesktopin (Qonduit-isäntä + moduuli). Valinnat välitetään eteenpäin, esim.:  ./start.sh --windowed
exec java -jar "$(cd "$(dirname "$0")" && pwd)/dist/PKDesktop.jar" "$@"
