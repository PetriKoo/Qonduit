#pragma once
// WindowManager's shared internal definitions (no public interface): include lines, atom constants, xcb helper functions and the run-time functions of the Composite/Damage extensions.
// WindowManager is split into files: WindowManager.cpp (the core: events and managing windows), WindowManagerHints.cpp (size hints, full screen, docks, attention requests),
// WindowManagerApi.cpp (commands, rules and descriptions), WindowManagerWorkspaces.cpp, WindowManagerKeys.cpp and WindowManagerTray.cpp (XEmbed, ARGB icons).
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
struct XcbCookie { unsigned int sequence; };   // the same ABI as xcb's cookies (one unsigned int)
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

// One shared instance for all translation units (no anonymous namespace: setupComposite and the event handling are in different files)
inline wmext::XExt g_ext;
using wmext::XcbCookie;
using wmext::DamageNotifyEvent;

namespace {
constexpr xcb_atom_t kAtomAtom = 4, kAtomCardinal = 6, kAtomString = 31, kAtomWindow = 33;

template <typename T> void freeReply(T* p) { std::free(p); }
}  // namespace

