#pragma once
// WindowManagerin yhteiset sisäiset määritykset (ei julkista rajapintaa): include-rivit, atomivakiot, xcb-apufunktiot ja Composite/Damage-laajennusten ajonaikaiset funktiot.
// WindowManager on jaettu tiedostoihin: WindowManager.cpp (ydin: tapahtumat ja ikkunoiden hallinta), WindowManagerHints.cpp (kokovihjeet, koko ruutu, telakat, huomiopyynnöt),
// WindowManagerApi.cpp (komennot, säännöt ja kuvaukset), WindowManagerWorkspaces.cpp, WindowManagerKeys.cpp ja WindowManagerTray.cpp (XEmbed, ARGB-kuvakkeet).
#include "WindowManager.h"

#include "Shell.h"
#include "WindowFrame.h"

#include <QEvent>
#include <QGuiApplication>
#include <QJsonObject>
#include <QMdiArea>
#include "FrameWindow.h"
#include <QHash>
#include <QPair>
#include <QPoint>
#include <QSet>
#include <QRect>
#include <QRegularExpression>
#include <QScrollArea>
#include <QSocketNotifier>
#include <dlfcn.h>
#include <QTimer>
#include <QVBoxLayout>
#include <QWindow>
#include <cstdlib>
#include <unistd.h>

namespace wmext {
struct XcbCookie { unsigned int sequence; };   // sama ABI kuin xcb:n evästeet (yksi unsigned int)
struct DamageNotifyEvent {   // xcb_damage_notify_event_t
    uint8_t response_type, level;
    uint16_t sequence;
    uint32_t drawable, damage, timestamp;
    int16_t ax, ay;
    uint16_t aw, ah;
    int16_t gx, gy;
    uint16_t gw, gh;
};
struct XExt {
    void* composite = nullptr;
    void* damage = nullptr;
    XcbCookie (*compositeQuery)(xcb_connection_t*, uint32_t, uint32_t) = nullptr;
    void* (*compositeQueryReply)(xcb_connection_t*, XcbCookie, xcb_generic_error_t**) = nullptr;
    xcb_void_cookie_t (*redirect)(xcb_connection_t*, xcb_window_t, uint8_t) = nullptr;
    XcbCookie (*damageQuery)(xcb_connection_t*, uint32_t, uint32_t) = nullptr;
    void* (*damageQueryReply)(xcb_connection_t*, XcbCookie, xcb_generic_error_t**) = nullptr;
    xcb_void_cookie_t (*damageCreate)(xcb_connection_t*, uint32_t, xcb_drawable_t, uint8_t) = nullptr;
    xcb_void_cookie_t (*damageSubtract)(xcb_connection_t*, uint32_t, uint32_t, uint32_t) = nullptr;
    xcb_extension_t* compositeId = nullptr;
    xcb_extension_t* damageId = nullptr;
};
}  // namespace wmext

// Yksi jaettu esiintymä kaikille käännösyksiköille (ei nimetöntä nimiavaruutta: setupComposite ja tapahtumien käsittely ovat eri tiedostoissa)
inline wmext::XExt g_ext;
using wmext::XcbCookie;
using wmext::DamageNotifyEvent;

namespace {
constexpr xcb_atom_t kAtomAtom = 4, kAtomCardinal = 6, kAtomString = 31, kAtomWindow = 33;

template <typename T> void freeReply(T* p) { std::free(p); }
}  // namespace

