#pragma once
// The server's shared internal definitions: include lines and the test commands' context (DebugCtx).
// Split: Server.cpp (the server, the connection, dispatching messages), ServerWindows.cpp (windows, views, window management, message and question windows, object commands),
// ServerDebug.cpp (dispatching test commands and the general state and menu commands), ServerDebugQml.cpp (controlling QML views), ServerDebugPane.cpp (controlling the icon pane and input).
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

/// The context of one test command: the target module (client_id), the object desktop and looking up keys and QML items.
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
