#pragma once
// ObjectDesktopin yhteiset sisäiset määritykset: include-rivit ja apufunktiot.
// Jako: ObjectDesktop.cpp (ydin: tyypit, oliot, pudotus, poisto, nimeäminen), Scene.cpp (olioiden malli), ObjectDesktopMenus.cpp (valikot ja kontekstivalikko),
// ObjectDesktopOverlays.cpp (haamu, vihje, tilarivi, nimikysely), ObjectDesktopIcons.cpp (kuvakkeet).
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

// Onko kuvake yksivärinen tumma (musta tai tumman harmaa symboli läpinäkyvällä taustalla)? Silloin se vaalennetaan tummalle taustalle.
inline bool isDarkMono(const QImage& img) {
    for (int y = 0; y < img.height(); ++y) {
        for (int x = 0; x < img.width(); ++x) {
            const QRgb px = img.pixel(x, y);
            if (qAlpha(px) > 40 && qGray(px) > 90) return false;
            // Värillinen kuva (esim. moduulin oma) ei ole yksivärinen symboli: saturaatio kertoo sen
            if (qAlpha(px) > 40 && qMax(qRed(px), qMax(qGreen(px), qBlue(px))) - qMin(qRed(px), qMin(qGreen(px), qBlue(px))) > 40) return false;
        }
    }
    return true;
}
// Kuvakkeen nimi: vain tiedostonimen merkit, ei polkua; tyhjä = ei kuvaketta
inline bool validIconName(const QString& n) {
    if (n.isEmpty()) return true;
    static const QRegularExpression re("^[\\p{L}\\p{N}._-]{1,64}$", QRegularExpression::UseUnicodePropertiesOption);
    return re.match(n).hasMatch() && !n.startsWith('.');
}

// Olion tai tyypin kuvake: moduulin oma nimi tai kuvakeviite (theme:, path:)
inline bool validIconRef(const QString& n) { return validIconName(n) || IconRef::valid(n); }
