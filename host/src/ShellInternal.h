#pragma once
// Shell.cpp:n osien (Desktop, Splash, TaskBar, Shell) yhteiset include-rivit.
// Jako: Desktop.cpp (taustakuva ja MDI-alue), Splash.cpp, TaskBar.cpp (palkki, tehtävät, kello, QML-sync), TaskBarTray.cpp (ilmoitusalue),
// TaskBarStartMenu.cpp (Käynnistä-valikko), Shell.cpp (kuori, ikkunat, sammutus, väylät).
#include "Shell.h"

#include "ItemPane.h"
#include "QmlView.h"
#include "Screens.h"
#include "Server.h"
#include "ObjectDesktop.h"
#include "Theme.h"
#include "QmlDialog.h"
#include "ShellQml.h"
#include "TrayHost.h"
#include "WindowManager.h"
#include "WindowFrame.h"

#include <QApplication>
#include <QBuffer>
#include <QQuickItem>
#include <memory>
#include <QDialog>
#include <QFile>
#include <QCloseEvent>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QKeyEvent>
#include <QLocale>
#include <QLabel>
#include <QMdiArea>
#include "FrameWindow.h"
#include <QMenu>
#include <QMessageBox>
#include <QPainter>
#include <QPointer>
#include <QProcess>
#include <QPushButton>
#include <QStandardPaths>
#include <QTimer>
#include <QToolButton>
#include <QWheelEvent>
#include <QVBoxLayout>

