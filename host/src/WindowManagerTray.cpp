#include "WindowManagerInternal.h"

// --- The notification area (XEmbed, the system tray specification) ------------------------------------------------

// --- Composite/Damage (ARGB icons): the extensions' header files are not necessarily installed, so the functions are looked up from the libraries at run time ---


void WindowManager::setupComposite() {
    if (compositeOk_) return;
    g_ext.composite = dlopen("libxcb-composite.so.0", RTLD_NOW);
    g_ext.damage = dlopen("libxcb-damage.so.0", RTLD_NOW);
    if (!g_ext.composite || !g_ext.damage) return;
    auto sym = [](void* lib, const char* name) { return dlsym(lib, name); };
    g_ext.compositeQuery = reinterpret_cast<decltype(g_ext.compositeQuery)>(sym(g_ext.composite, "xcb_composite_query_version"));
    g_ext.compositeQueryReply = reinterpret_cast<decltype(g_ext.compositeQueryReply)>(sym(g_ext.composite, "xcb_composite_query_version_reply"));
    g_ext.redirect = reinterpret_cast<decltype(g_ext.redirect)>(sym(g_ext.composite, "xcb_composite_redirect_window"));
    g_ext.compositeId = static_cast<xcb_extension_t*>(sym(g_ext.composite, "xcb_composite_id"));
    g_ext.damageQuery = reinterpret_cast<decltype(g_ext.damageQuery)>(sym(g_ext.damage, "xcb_damage_query_version"));
    g_ext.damageQueryReply = reinterpret_cast<decltype(g_ext.damageQueryReply)>(sym(g_ext.damage, "xcb_damage_query_version_reply"));
    g_ext.damageCreate = reinterpret_cast<decltype(g_ext.damageCreate)>(sym(g_ext.damage, "xcb_damage_create"));
    g_ext.damageSubtract = reinterpret_cast<decltype(g_ext.damageSubtract)>(sym(g_ext.damage, "xcb_damage_subtract"));
    g_ext.damageId = static_cast<xcb_extension_t*>(sym(g_ext.damage, "xcb_damage_id"));
    if (!g_ext.compositeQuery || !g_ext.compositeQueryReply || !g_ext.redirect || !g_ext.compositeId || !g_ext.damageQuery || !g_ext.damageQueryReply
        || !g_ext.damageCreate || !g_ext.damageSubtract || !g_ext.damageId) return;
    const xcb_query_extension_reply_t* ce = xcb_get_extension_data(conn_, g_ext.compositeId);
    const xcb_query_extension_reply_t* de = xcb_get_extension_data(conn_, g_ext.damageId);
    if (!ce || !ce->present || !de || !de->present) return;
    void* cr = g_ext.compositeQueryReply(conn_, g_ext.compositeQuery(conn_, 0, 4), nullptr);
    void* dr = g_ext.damageQueryReply(conn_, g_ext.damageQuery(conn_, 1, 1), nullptr);
    if (!cr || !dr) { free(cr); free(dr); return; }
    free(cr);
    free(dr);
    damageBase_ = de->first_event;
    // A 32-bit ARGB visual: announced to programs (_NET_SYSTEM_TRAY_VISUAL), so they can create transparent icons
    const xcb_screen_t* screen = xcb_setup_roots_iterator(xcb_get_setup(conn_)).data;
    for (xcb_depth_iterator_t di = xcb_screen_allowed_depths_iterator(screen); di.rem; xcb_depth_next(&di)) {
        if (di.data->depth != 32) continue;
        for (xcb_visualtype_iterator_t vi = xcb_depth_visuals_iterator(di.data); vi.rem; xcb_visualtype_next(&vi)) {
            if (vi.data->_class == XCB_VISUAL_CLASS_TRUE_COLOR && vi.data->red_mask == 0xff0000 && vi.data->green_mask == 0xff00 && vi.data->blue_mask == 0xff) {
                argbVisual_ = vi.data->visual_id;
                break;
            }
        }
        if (argbVisual_) break;
    }
    compositeOk_ = argbVisual_ != 0;
}

// An ARGB icon's content: the window's pixels (redirected, so they are not drawn on the screen by themselves) into an image the host draws respecting the alpha
void WindowManager::grabIconImage(xcb_window_t icon) {
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(conn_, xcb_get_geometry(conn_, icon), nullptr);
    if (!g) return;
    const int w = g->width, h = g->height;
    freeReply(g);
    if (w <= 0 || h <= 0 || w > 512 || h > 512) return;
    xcb_get_image_reply_t* img = xcb_get_image_reply(conn_, xcb_get_image(conn_, XCB_IMAGE_FORMAT_Z_PIXMAP, icon, 0, 0, uint16_t(w), uint16_t(h), 0xffffffffu), nullptr);
    if (!img) return;
    if (xcb_get_image_data_length(img) >= w * h * 4) {
        const QImage view(reinterpret_cast<const uchar*>(xcb_get_image_data(img)), w, h, w * 4, QImage::Format_ARGB32_Premultiplied);
        emit trayIconImage(icon, view.copy());
    }
    freeReply(img);
}

bool WindowManager::startTray() {
    if (!conn_ || trayMgr_) return trayMgr_ != 0;
    const xcb_screen_t* screen = xcb_setup_roots_iterator(xcb_get_setup(conn_)).data;
    a_.traySel = atom("_NET_SYSTEM_TRAY_S0");
    xcb_get_selection_owner_reply_t* owner = xcb_get_selection_owner_reply(conn_, xcb_get_selection_owner(conn_, a_.traySel), nullptr);
    const bool taken = owner && owner->owner != XCB_NONE;
    freeReply(owner);
    if (taken) return false;   // another tray already exists
    trayMgr_ = xcb_generate_id(conn_);
    const uint32_t ovr = 1;
    xcb_create_window(conn_, XCB_COPY_FROM_PARENT, trayMgr_, screen->root, -10, -10, 1, 1, 0, XCB_WINDOW_CLASS_INPUT_ONLY, XCB_COPY_FROM_PARENT,
                      XCB_CW_OVERRIDE_REDIRECT, &ovr);
    const uint32_t horizontal = 0;
    xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, trayMgr_, a_.trayOrientation, kAtomCardinal, 32, 1, &horizontal);
    setupComposite();
    if (compositeOk_) {   // programs can create 32-bit (ARGB) icons; the host draws their alpha itself
        const xcb_atom_t visualAtom = atom("_NET_SYSTEM_TRAY_VISUAL");
        xcb_change_property(conn_, XCB_PROP_MODE_REPLACE, trayMgr_, visualAtom, XCB_ATOM_VISUALID, 32, 1, &argbVisual_);
    }
    xcb_set_selection_owner(conn_, trayMgr_, a_.traySel, XCB_CURRENT_TIME);
    // The MANAGER notice to the root: waiting programs can dock
    xcb_client_message_event_t ev{};
    ev.response_type = XCB_CLIENT_MESSAGE;
    ev.format = 32;
    ev.window = screen->root;
    ev.type = a_.manager;
    ev.data.data32[0] = XCB_CURRENT_TIME;
    ev.data.data32[1] = a_.traySel;
    ev.data.data32[2] = trayMgr_;
    xcb_send_event(conn_, 0, screen->root, XCB_EVENT_MASK_STRUCTURE_NOTIFY, reinterpret_cast<const char*>(&ev));
    xcb_flush(conn_);
    return true;
}

void WindowManager::embedTrayIcon(quint32 icon, quint32 parentWinId, int size) {
    if (!conn_ || !trayIcons_.contains(icon)) return;
    xcb_unmap_window(conn_, icon);
    xcb_reparent_window(conn_, icon, parentWinId, 0, 0);
    const uint32_t dims[] = {uint32_t(size), uint32_t(size)};
    xcb_configure_window(conn_, icon, XCB_CONFIG_WINDOW_WIDTH | XCB_CONFIG_WINDOW_HEIGHT, dims);
    // _XEMBED_INFO: version and flags (bit 0 = must be mapped)
    const QByteArray info = property(icon, a_.xembedInfo, a_.xembedInfo, 2);
    uint32_t version = 0, flags = 1;
    if (info.size() >= 8) {
        version = reinterpret_cast<const uint32_t*>(info.constData())[0];
        flags = reinterpret_cast<const uint32_t*>(info.constData())[1];
    }
    xcb_client_message_event_t ev{};
    ev.response_type = XCB_CLIENT_MESSAGE;
    ev.format = 32;
    ev.window = icon;
    ev.type = a_.xembed;
    ev.data.data32[0] = XCB_CURRENT_TIME;
    ev.data.data32[1] = 0;   // XEMBED_EMBEDDED_NOTIFY
    ev.data.data32[2] = 0;
    ev.data.data32[3] = parentWinId;
    ev.data.data32[4] = qMin<uint32_t>(version, 0);
    xcb_send_event(conn_, 0, icon, XCB_EVENT_MASK_NO_EVENT, reinterpret_cast<const char*>(&ev));
    if (flags & 1) xcb_map_window(conn_, icon);
    if (argbIcons_.contains(icon) && compositeOk_) {   // the window's own pixels are not drawn on the screen (manual redirection); Damage tells about changes
        g_ext.redirect(conn_, icon, 1 /* Manual */);
        const uint32_t dmg = xcb_generate_id(conn_);
        g_ext.damageCreate(conn_, dmg, icon, 2 /* BoundingBox */);
        damages_.insert(icon, dmg);
        xcb_flush(conn_);
        QTimer::singleShot(100, this, [this, icon] { if (argbIcons_.contains(icon)) grabIconImage(icon); });   // the first content, if the Damage event came before
    }
    xcb_flush(conn_);
}

void WindowManager::releaseTrayIcon(quint32 icon) {
    if (!conn_ || !trayIcons_.contains(icon)) return;
    xcb_unmap_window(conn_, icon);
    xcb_reparent_window(conn_, icon, root_, 0, 0);
    xcb_flush(conn_);
}

QString WindowManager::trayIconTitle(quint32 icon) const { return conn_ ? readTitle(icon) : QString(); }
