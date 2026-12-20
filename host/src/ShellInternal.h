#pragma once
// The shared include lines of Shell.cpp's parts (Desktop, Splash, TaskBar, Shell).
// Split: Desktop.cpp (the wallpaper and the MDI area), Splash.cpp, TaskBar.cpp (the bar, tasks, clock, QML sync), TaskBarTray.cpp (the notification area),
// TaskBarStartMenu.cpp (the start menu), Shell.cpp (the shell, windows, shutdown, buses).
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

