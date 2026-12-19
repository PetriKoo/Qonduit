#pragma once
// Väliaikainen vianetsintäloki ikkunanhallinnan ja ohjelmien keskustelusta (X11-tapahtumat, ICCCM/EWMH-viestit, koot ja paikat).
// Päällä, kun ympäristömuuttuja PKHOST_WM_TRACE=1; kirjoittaa tiedostoon ~/.cache/pkdesktop/wm-trace.log (tai $PKHOST_WM_TRACE_FILE).
#include <QString>

bool wmTraceOn();
void wmTrace(const QString& line);
