#pragma once
// Serverin yhteiset sisäiset määritykset: include-rivit ja testikomentojen konteksti (DebugCtx).
// Jako: Server.cpp (palvelin, yhteys, viestien jako), ServerWindows.cpp (ikkunat, näkymät, ikkunanhallinta, viesti- ja kysymysikkunat, oliokomennot),
// ServerDebug.cpp (testikomentojen jako ja yleiset tila- ja valikkokomennot), ServerDebugQml.cpp (QML-näkymien ohjaus), ServerDebugPane.cpp (ikonipaneelin ja syötteiden ohjaus).
#include "Server.h"

#include "ItemPane.h"
#include "QmlView.h"
#include "ObjectDesktop.h"
#include "Screens.h"
#include "Shell.h"
#include "QmlDialog.h"
#include "ShellQml.h"
#include "Theme.h"
#include "WindowFrame.h"
#include "UiBuilder.h"
#include "WindowManager.h"

#include <QApplication>
#include <QDir>
#include <QKeyEvent>
#include <QInputDialog>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QLocalSocket>
#include <QMdiArea>
#include "FrameWindow.h"
#include <QMimeData>
#include <QClipboard>
#include <QUrl>
#include <QUrl>
#include <QDropEvent>
#include <QMenu>
#include <QTimer>
#include <QMouseEvent>
#include <QMessageBox>
#include <QPushButton>
#include <QTableView>
#include <unistd.h>

#include "QmlView.h"
#include "Server.h"

/// Yhden testikomennon konteksti: kohdemoduuli (client_id), olio-työpöytä sekä avainten ja QML-kohteiden haku.
struct DebugCtx {
    ClientConnection* self;
    ClientConnection* tc;
    const QString& action;
    const QJsonObject& m;
    ObjectDesktop* od;
    bool handled = false;

    QString keyOf(const QString& id) const;
    QmlView* qmlTarget(const QJsonObject& msg) const;
    QWidget* targetWidget() const;
};
