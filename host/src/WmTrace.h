#pragma once
// A temporary debugging log of the conversation between window management and programs (X11 events, ICCCM/EWMH messages, sizes and positions).
// On when the environment variable QONDUIT_WM_TRACE=1; writes to the file ~/.cache/pkdesktop/wm-trace.log (or $QONDUIT_WM_TRACE_FILE).
#include <QString>

bool wmTraceOn();
void wmTrace(const QString& line);
