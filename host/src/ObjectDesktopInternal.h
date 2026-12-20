#pragma once
// ObjectDesktop's shared internal definitions: include lines and helper functions.
// Split: ObjectDesktop.cpp (the core: types, objects, dropping, removal, renaming), Scene.cpp (the object model), ObjectDesktopMenus.cpp (menus and the context menu),
// ObjectDesktopOverlays.cpp (ghost, tooltip, status bar, name question), ObjectDesktopIcons.cpp (icons).
#include "ObjectDesktop.h"
#include "QmlView.h"
#include "ShellQml.h"

#include "IconRef.h"
#include "ItemPane.h"
#include "Server.h"
#include "Shell.h"
#include "Theme.h"

#include <QApplication>
#include <QDir>
#include <QFileInfo>
#include <QRegularExpression>
#include <QImageReader>
#include <QBuffer>
#include <QImage>
#include <QDialog>
#include <QGuiApplication>
#include <QMenu>
#include <QQuickItem>
#include <QScreen>
#include <memory>
#include <QInputDialog>
#include <QVBoxLayout>
#include <QJsonArray>
#include <QMdiArea>
#include "FrameWindow.h"
#include <QPainter>
#include <QTimer>

constexpr int kMaxItemsPerClient = 100000;

inline bool validId(const QString& id) { return !id.isEmpty() && id.size() <= 128; }

// Is the icon a single-colored dark one (a black or dark grey symbol on a transparent background)? Then it is lightened for a dark background.
inline bool isDarkMono(const QImage& img) {
    for (int y = 0; y < img.height(); ++y) {
        for (int x = 0; x < img.width(); ++x) {
            const QRgb px = img.pixel(x, y);
            if (qAlpha(px) > 40 && qGray(px) > 90) return false;
            // A colored image (e.g. the module's own) is not a single-colored symbol: the saturation tells
            if (qAlpha(px) > 40 && qMax(qRed(px), qMax(qGreen(px), qBlue(px))) - qMin(qRed(px), qMin(qGreen(px), qBlue(px))) > 40) return false;
        }
    }
    return true;
}
// An icon name: only file name characters, no path; empty = no icon
inline bool validIconName(const QString& n) {
    if (n.isEmpty()) return true;
    static const QRegularExpression re("^[\\p{L}\\p{N}._-]{1,64}$", QRegularExpression::UseUnicodePropertiesOption);
    return re.match(n).hasMatch() && !n.startsWith('.');
}

// An object's or type's icon: the module's own name or an icon reference (theme:, path:)
inline bool validIconRef(const QString& n) { return validIconName(n) || IconRef::valid(n); }
