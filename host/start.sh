#!/usr/bin/env bash
# Käynnistää PKDesktopin (isäntä + moduuli). Valinnat välitetään eteenpäin, esim.:  host/start.sh --windowed
exec java -jar "$(cd "$(dirname "$0")/.." && pwd)/dist/PKDesktop.jar" "$@"
