// pkprobe: pieni X11-koeohjelma, joka kirjaa omalta kannaltaan, mitä ikkunanhallinta sille kertoo (ConfigureNotify, ReparentNotify, Expose, kohdistus, ominaisuudet)
// ja mitä se itse näkee ja piirtää. Loki: stdout ja ~/.cache/pkdesktop/client-trace.log (aikaleimat samassa muodossa kuin isännän wm-trace.log, joten lokit voi
// yhdistää aikajärjestykseen). Ikkuna on tarkoituksella "tavallinen" ohjelma: se piirtää vain Expose-tapahtumasta, kuten moni oikea ohjelma.
//
// Käyttö: pkprobe [--title T] [--width N] [--height N] [--dialog] [--menu] [--splash-argb] [--exit-after S] [--log TIEDOSTO]
//   --dialog      avaa 1,5 s kuluttua toisen ikkunan (transient_for, _NET_WM_WINDOW_TYPE_DIALOG)
//   --menu        hiiren painallus ikkunassa avaa ponnahdusikkunan (override-redirect) kohtaan, jonka ohjelma laskee ikkunansa juurikoordinaateista (kuten Javan valikot)
#include <xcb/xcb.h>

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <unistd.h>
#include <vector>

namespace {
xcb_connection_t* c = nullptr;
xcb_screen_t* scr = nullptr;
FILE* logf = nullptr;
timespec t0;

std::string stamp() {
    timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    tm lt;
    localtime_r(&ts.tv_sec, &lt);
    char b[40];
    snprintf(b, sizeof b, "%02d:%02d:%02d.%03ld", lt.tm_hour, lt.tm_min, lt.tm_sec, ts.tv_nsec / 1000000);
    return b;
}

void say(const char* fmt, ...) __attribute__((format(printf, 1, 2)));
void say(const char* fmt, ...) {
    char buf[1024];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    std::string line = stamp() + " [OHJELMA pkprobe] " + buf + "\n";
    fputs(line.c_str(), stdout);
    fflush(stdout);
    if (logf) { fputs(line.c_str(), logf); fflush(logf); }
}

xcb_atom_t atom(const char* name) {
    xcb_intern_atom_reply_t* r = xcb_intern_atom_reply(c, xcb_intern_atom(c, 0, strlen(name), name), nullptr);
    xcb_atom_t a = r ? r->atom : 0;
    free(r);
    return a;
}

std::string atomName(xcb_atom_t a) {
    xcb_get_atom_name_reply_t* r = xcb_get_atom_name_reply(c, xcb_get_atom_name(c, a), nullptr);
    std::string s = r ? std::string(xcb_get_atom_name_name(r), xcb_get_atom_name_name_length(r)) : std::to_string(a);
    free(r);
    return s;
}

struct Win {
    xcb_window_t id = 0;
    std::string name;
    int believedW = 0, believedH = 0, believedX = 0, believedY = 0;   // viimeisin ConfigureNotify
    int paints = 0;
    xcb_gcontext_t gc = 0;
    bool menu = false;
};
std::vector<Win> wins;
xcb_atom_t A_protocols, A_delete, A_take, A_pid, A_type, A_dialog, A_extents, A_state, A_utf8, A_netname, A_normal;
bool wantMenu = false;
bool splashArgb = false;   // --splash-argb: läpinäkyvä (ARGB) aloituskuva: vasen puolisko alfa 0, oikea puolisko peittävä punainen
xcb_visualid_t argbVisual = 0;

Win* find(xcb_window_t id) {
    for (Win& w : wins) if (w.id == id) return &w;
    return nullptr;
}

Win& create(const char* name, int w, int h, xcb_window_t transientFor, bool dialog) {
    wins.emplace_back();
    Win& win = wins.back();
    win.id = xcb_generate_id(c);
    win.name = name;
    win.believedW = w;
    win.believedH = h;
    const uint32_t mask = XCB_CW_BACK_PIXEL | XCB_CW_BORDER_PIXEL | XCB_CW_EVENT_MASK | XCB_CW_COLORMAP;
    xcb_colormap_t cmap = 0;
    if (splashArgb) {
        cmap = xcb_generate_id(c);
        xcb_create_colormap(c, XCB_COLORMAP_ALLOC_NONE, cmap, scr->root, argbVisual);
    }
    const uint32_t vals[4] = {0x00000000, 0, XCB_EVENT_MASK_EXPOSURE | XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_PROPERTY_CHANGE | XCB_EVENT_MASK_FOCUS_CHANGE
                                         | XCB_EVENT_MASK_BUTTON_PRESS | XCB_EVENT_MASK_BUTTON_RELEASE | XCB_EVENT_MASK_KEY_PRESS | XCB_EVENT_MASK_ENTER_WINDOW | XCB_EVENT_MASK_VISIBILITY_CHANGE, cmap};
    uint32_t vv[4] = {vals[0], vals[1], vals[2], vals[3]};
    if (!splashArgb) { vv[0] = 0xFFFFFF; vv[3] = scr->default_colormap; }
    xcb_create_window(c, splashArgb ? 32 : XCB_COPY_FROM_PARENT, win.id, scr->root, 100, 100, w, h, 0, XCB_WINDOW_CLASS_INPUT_OUTPUT, splashArgb ? argbVisual : scr->root_visual, mask, vv);
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, XCB_ATOM_WM_NAME, XCB_ATOM_STRING, 8, strlen(name), name);
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, A_netname, A_utf8, 8, strlen(name), name);
    const char cls[] = "pkprobe\0Pkprobe";
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, XCB_ATOM_WM_CLASS, XCB_ATOM_STRING, 8, sizeof cls, cls);
    const xcb_atom_t protos[2] = {A_delete, A_take};
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, A_protocols, XCB_ATOM_ATOM, 32, 2, protos);
    const uint32_t pid = getpid();
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, A_pid, XCB_ATOM_CARDINAL, 32, 1, &pid);
    if (transientFor) xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, XCB_ATOM_WM_TRANSIENT_FOR, XCB_ATOM_WINDOW, 32, 1, &transientFor);
    const xcb_atom_t type = splashArgb ? atom("_NET_WM_WINDOW_TYPE_SPLASH") : dialog ? A_dialog : A_normal;
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, win.id, A_type, XCB_ATOM_ATOM, 32, 1, &type);
    win.gc = xcb_generate_id(c);
    const uint32_t gcv[1] = {0x000000};
    xcb_create_gc(c, win.gc, win.id, XCB_GC_FOREGROUND, gcv);
    say("LUONTI ikkuna 0x%x \"%s\" koko %dx%d paikka 100,100 tyyppi=%s transient_for=0x%x", win.id, name, w, h, dialog ? "DIALOG" : "NORMAL", transientFor);
    xcb_map_window(c, win.id);
    xcb_flush(c);
    say("OHJELMA→X MapWindow 0x%x", win.id);
    return win;
}

void snapshot(Win& w, const char* when) {
    std::string out = std::string("TILA ") + when + " ikkuna 0x" ;
    char b[512];
    snprintf(b, sizeof b, "%x", w.id);
    out += b;
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(c, xcb_get_geometry(c, w.id), nullptr);
    if (g) {
        snprintf(b, sizeof b, ": X:n mukaan %dx%d+%d+%d", g->width, g->height, g->x, g->y);
        out += b;
        if (g->width != w.believedW || g->height != w.believedH) {
            snprintf(b, sizeof b, " | VAROITUS: ohjelman viimeisin tieto (ConfigureNotify) on %dx%d", w.believedW, w.believedH);
            out += b;
        }
        free(g);
    }
    if (xcb_query_tree_reply_t* t = xcb_query_tree_reply(c, xcb_query_tree(c, w.id), nullptr)) {
        snprintf(b, sizeof b, " | vanhempi=0x%x%s", t->parent, t->parent == scr->root ? "(juuri: ikkunaa ei ole siirretty kehykseen)" : "");
        out += b;
        free(t);
    }
    if (xcb_translate_coordinates_reply_t* tr = xcb_translate_coordinates_reply(c, xcb_translate_coordinates(c, w.id, scr->root, 0, 0), nullptr)) {
        snprintf(b, sizeof b, " | sijainti ruudulla %d,%d", tr->dst_x, tr->dst_y);
        out += b;
        free(tr);
    }
    if (xcb_get_property_reply_t* p = xcb_get_property_reply(c, xcb_get_property(c, 0, w.id, A_extents, XCB_ATOM_CARDINAL, 0, 4), nullptr)) {
        if (xcb_get_property_value_length(p) >= 16) {
            const uint32_t* v = static_cast<const uint32_t*>(xcb_get_property_value(p));
            snprintf(b, sizeof b, " | _NET_FRAME_EXTENTS vasen=%u oikea=%u ylä=%u ala=%u", v[0], v[1], v[2], v[3]);
        } else {
            snprintf(b, sizeof b, " | _NET_FRAME_EXTENTS ei asetettu");
        }
        out += b;
        free(p);
    }
    if (xcb_get_window_attributes_reply_t* a = xcb_get_window_attributes_reply(c, xcb_get_window_attributes(c, w.id), nullptr)) {
        snprintf(b, sizeof b, " | kartoitus=%s piirtokertoja=%d", a->map_state == XCB_MAP_STATE_VIEWABLE ? "näkyvä" : a->map_state == XCB_MAP_STATE_UNVIEWABLE ? "ei-näkyvä" : "kartoittamaton", w.paints);
        out += b;
        free(a);
    }
    say("%s", out.c_str());
}

void paint(Win& w, int ex, int ey, int ew, int eh) {
    ++w.paints;
    if (splashArgb) {
        xcb_get_geometry_reply_t* g0 = xcb_get_geometry_reply(c, xcb_get_geometry(c, w.id), nullptr);
        const int aw = g0 ? g0->width : w.believedW, ah = g0 ? g0->height : w.believedH;
        free(g0);
        uint32_t v = 0x00000000;
        xcb_change_gc(c, w.gc, XCB_GC_FOREGROUND, &v);
        xcb_rectangle_t left{0, 0, uint16_t(aw / 2), uint16_t(ah)};
        xcb_poly_fill_rectangle(c, w.id, w.gc, 1, &left);
        v = 0xFFC0392B;
        xcb_change_gc(c, w.gc, XCB_GC_FOREGROUND, &v);
        xcb_rectangle_t right{int16_t(aw / 2), 0, uint16_t(aw - aw / 2), uint16_t(ah)};
        xcb_poly_fill_rectangle(c, w.id, w.gc, 1, &right);
        xcb_flush(c);
        return;
    }
    xcb_get_geometry_reply_t* g = xcb_get_geometry_reply(c, xcb_get_geometry(c, w.id), nullptr);
    const int gw = g ? g->width : w.believedW, gh = g ? g->height : w.believedH;
    free(g);
    const uint32_t colors[] = {0xFFF3B0, 0x2B7BB9, 0xC0392B};
    uint32_t v = colors[0];
    xcb_change_gc(c, w.gc, XCB_GC_FOREGROUND, &v);
    xcb_rectangle_t full{0, 0, uint16_t(gw), uint16_t(gh)};
    xcb_poly_fill_rectangle(c, w.id, w.gc, 1, &full);
    v = colors[1];
    xcb_change_gc(c, w.gc, XCB_GC_FOREGROUND, &v);
    xcb_rectangle_t border{2, 2, uint16_t(gw > 4 ? gw - 5 : 1), uint16_t(gh > 4 ? gh - 5 : 1)};
    xcb_poly_rectangle(c, w.id, w.gc, 1, &border);
    v = colors[2];
    xcb_change_gc(c, w.gc, XCB_GC_FOREGROUND, &v);
    xcb_point_t diag[2] = {{0, 0}, {int16_t(gw), int16_t(gh)}};
    xcb_poly_line(c, XCB_COORD_MODE_ORIGIN, w.id, w.gc, 2, diag);
    xcb_point_t diag2[2] = {{int16_t(gw), 0}, {0, int16_t(gh)}};
    xcb_poly_line(c, XCB_COORD_MODE_ORIGIN, w.id, w.gc, 2, diag2);
    xcb_flush(c);
    say("PIIRTO #%d ikkuna 0x%x piirretty %dx%d (Expose-alue %d,%d %dx%d)", w.paints, w.id, gw, gh, ex, ey, ew, eh);
}

void openMenu(Win& w, int px, int py) {
    // Ohjelma laskee valikon paikan oman ikkunansa juurikoordinaateista (kuten Java): jos ikkunanhallinta kertoo sijainnin väärin, valikko aukeaa väärään paikkaan
    int rx = 0, ry = 0;
    if (xcb_translate_coordinates_reply_t* tr = xcb_translate_coordinates_reply(c, xcb_translate_coordinates(c, w.id, scr->root, 0, 0), nullptr)) { rx = tr->dst_x; ry = tr->dst_y; free(tr); }
    const int believedX = w.believedX, believedY = w.believedY;
    say("VALIKKO painallus ikkunassa kohdassa %d,%d; X:n mukainen ikkunan paikka ruudulla %d,%d; ohjelman oma käsitys (ConfigureNotify) %d,%d", px, py, rx, ry, believedX, believedY);
    wins.emplace_back();
    Win& m = wins.back();
    m.id = xcb_generate_id(c);
    m.name = "valikko";
    m.menu = true;
    const uint32_t mask = XCB_CW_BACK_PIXEL | XCB_CW_OVERRIDE_REDIRECT | XCB_CW_EVENT_MASK;
    const uint32_t vals[3] = {0xE8E8E8, 1, XCB_EVENT_MASK_EXPOSURE | XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_BUTTON_PRESS};
    // paikka ohjelman omasta käsityksestä (kuten Java tekee), ei X:n kyselystä
    const int mx = believedX + px, my = believedY + py;
    xcb_create_window(c, XCB_COPY_FROM_PARENT, m.id, scr->root, mx, my, 120, 90, 1, XCB_WINDOW_CLASS_INPUT_OUTPUT, scr->root_visual, mask, vals);
    m.gc = xcb_generate_id(c);
    const uint32_t gcv[1] = {0x000000};
    xcb_create_gc(c, m.gc, m.id, XCB_GC_FOREGROUND, gcv);
    xcb_map_window(c, m.id);
    xcb_flush(c);
    say("VALIKKO ponnahdusikkuna 0x%x luotu paikkaan %d,%d (ohjelman oman käsityksen mukaan; oikea ikkunan paikka %d,%d)", m.id, mx, my, rx + px, ry + py);
}

std::string eventText(xcb_generic_event_t* ev, Win* w) {
    char b[512];
    const int t = ev->response_type & 0x7f;
    const char* syn = (ev->response_type & 0x80) ? " (synteettinen, ikkunanhallinnalta)" : " (X-palvelimelta)";
    switch (t) {
    case XCB_CONFIGURE_NOTIFY: {
        auto* e = reinterpret_cast<xcb_configure_notify_event_t*>(ev);
        snprintf(b, sizeof b, "ConfigureNotify ikkuna 0x%x %dx%d%+d%+d%s", e->window, e->width, e->height, e->x, e->y, syn);
        if (w) { w->believedW = e->width; w->believedH = e->height; w->believedX = e->x; w->believedY = e->y; }
        break;
    }
    case XCB_REPARENT_NOTIFY: {
        auto* e = reinterpret_cast<xcb_reparent_notify_event_t*>(ev);
        snprintf(b, sizeof b, "ReparentNotify ikkuna 0x%x uusi vanhempi 0x%x%s", e->window, e->parent, e->parent == scr->root ? " (juuri)" : " (kehys/säiliö)");
        break;
    }
    case XCB_MAP_NOTIFY: snprintf(b, sizeof b, "MapNotify ikkuna 0x%x", reinterpret_cast<xcb_map_notify_event_t*>(ev)->window); break;
    case XCB_UNMAP_NOTIFY: snprintf(b, sizeof b, "UnmapNotify ikkuna 0x%x%s", reinterpret_cast<xcb_unmap_notify_event_t*>(ev)->window, syn); break;
    case XCB_EXPOSE: {
        auto* e = reinterpret_cast<xcb_expose_event_t*>(ev);
        snprintf(b, sizeof b, "Expose ikkuna 0x%x alue %d,%d %dx%d jäljellä=%d%s", e->window, e->x, e->y, e->width, e->height, e->count, syn);
        break;
    }
    case XCB_PROPERTY_NOTIFY: {
        auto* e = reinterpret_cast<xcb_property_notify_event_t*>(ev);
        snprintf(b, sizeof b, "PropertyNotify ikkuna 0x%x %s %s", e->window, atomName(e->atom).c_str(), e->state == XCB_PROPERTY_DELETE ? "poistettu" : "muuttui");
        break;
    }
    case XCB_FOCUS_IN: snprintf(b, sizeof b, "FocusIn (ikkuna sai näppäimistökohdistuksen) 0x%x", reinterpret_cast<xcb_focus_in_event_t*>(ev)->event); break;
    case XCB_FOCUS_OUT: snprintf(b, sizeof b, "FocusOut (kohdistus pois) 0x%x", reinterpret_cast<xcb_focus_out_event_t*>(ev)->event); break;
    case XCB_VISIBILITY_NOTIFY: snprintf(b, sizeof b, "VisibilityNotify tila=%d", reinterpret_cast<xcb_visibility_notify_event_t*>(ev)->state); break;
    case XCB_ENTER_NOTIFY: snprintf(b, sizeof b, "EnterNotify (hiiri tuli ikkunaan)"); break;
    case XCB_BUTTON_PRESS: {
        auto* e = reinterpret_cast<xcb_button_press_event_t*>(ev);
        snprintf(b, sizeof b, "ButtonPress ikkuna 0x%x nappi=%d ikkunassa %d,%d ruudulla %d,%d", e->event, e->detail, e->event_x, e->event_y, e->root_x, e->root_y);
        break;
    }
    case XCB_BUTTON_RELEASE: snprintf(b, sizeof b, "ButtonRelease nappi=%d", reinterpret_cast<xcb_button_release_event_t*>(ev)->detail); break;
    case XCB_KEY_PRESS: snprintf(b, sizeof b, "KeyPress koodi=%d (näppäimistö toimii)", reinterpret_cast<xcb_key_press_event_t*>(ev)->detail); break;
    case XCB_CLIENT_MESSAGE: {
        auto* e = reinterpret_cast<xcb_client_message_event_t*>(ev);
        snprintf(b, sizeof b, "ClientMessage %s data=[%u %u]", atomName(e->type).c_str(), e->data.data32[0], e->data.data32[1]);
        break;
    }
    case XCB_DESTROY_NOTIFY: snprintf(b, sizeof b, "DestroyNotify"); break;
    default: snprintf(b, sizeof b, "tapahtuma tyyppi=%d", t);
    }
    return b;
}
}  // namespace

int main(int argc, char** argv) {
    std::string title = "pkprobe", logPath;
    int width = 520, height = 320, exitAfter = 12;
    bool dialog = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--title" && i + 1 < argc) title = argv[++i];
        else if (a == "--width" && i + 1 < argc) width = atoi(argv[++i]);
        else if (a == "--height" && i + 1 < argc) height = atoi(argv[++i]);
        else if (a == "--exit-after" && i + 1 < argc) exitAfter = atoi(argv[++i]);
        else if (a == "--log" && i + 1 < argc) logPath = argv[++i];
        else if (a == "--dialog") dialog = true;
        else if (a == "--menu") wantMenu = true;
        else if (a == "--splash-argb") splashArgb = true;
        else { fprintf(stderr, "Käyttö: pkprobe [--title T] [--width N] [--height N] [--dialog] [--menu] [--splash-argb] [--exit-after S] [--log TIEDOSTO]\n"); return 2; }
    }
    if (logPath.empty()) {
        const char* cache = getenv("XDG_CACHE_HOME");
        std::string dir = cache && *cache ? std::string(cache) : std::string(getenv("HOME") ? getenv("HOME") : ".") + "/.cache";
        (void)system(("mkdir -p '" + dir + "/pkdesktop'").c_str());
        logPath = dir + "/pkdesktop/client-trace.log";
    }
    logf = fopen(logPath.c_str(), "a");
    int sn = 0;
    c = xcb_connect(nullptr, &sn);
    if (xcb_connection_has_error(c)) { fprintf(stderr, "X-palvelimeen ei saatu yhteyttä\n"); return 1; }
    scr = xcb_setup_roots_iterator(xcb_get_setup(c)).data;
    if (splashArgb) {   // 32-bittinen TrueColor-visuaali alfaa varten
        for (xcb_depth_iterator_t di = xcb_screen_allowed_depths_iterator(scr); di.rem; xcb_depth_next(&di)) {
            if (di.data->depth != 32) continue;
            for (xcb_visualtype_iterator_t vi = xcb_depth_visuals_iterator(di.data); vi.rem; xcb_visualtype_next(&vi))
                if (vi.data->_class == XCB_VISUAL_CLASS_TRUE_COLOR && !argbVisual) argbVisual = vi.data->visual_id;
        }
        if (!argbVisual) { fprintf(stderr, "32-bittistä visuaalia ei löydy\n"); return 1; }
    }
    A_protocols = atom("WM_PROTOCOLS"); A_delete = atom("WM_DELETE_WINDOW"); A_take = atom("WM_TAKE_FOCUS"); A_pid = atom("_NET_WM_PID");
    A_type = atom("_NET_WM_WINDOW_TYPE"); A_dialog = atom("_NET_WM_WINDOW_TYPE_DIALOG"); A_normal = atom("_NET_WM_WINDOW_TYPE_NORMAL");
    A_extents = atom("_NET_FRAME_EXTENTS"); A_state = atom("_NET_WM_STATE"); A_utf8 = atom("UTF8_STRING"); A_netname = atom("_NET_WM_NAME");
    clock_gettime(CLOCK_MONOTONIC, &t0);
    say("=== pkprobe alkaa: pid=%d, näyttö-ikkuna %dx%d, --dialog=%d --menu=%d, loki %s ===", getpid(), width, height, dialog, wantMenu, logPath.c_str());
    xcb_window_t mainId = create(title.c_str(), width, height, 0, false).id;
    bool dialogOpened = false, s1 = false, s2 = false, s3 = false, s4 = false;
    for (;;) {
        timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        const double el = (now.tv_sec - t0.tv_sec) + (now.tv_nsec - t0.tv_nsec) / 1e9;
        if (!s1 && el > 0.2) { s1 = true; for (Win& w : wins) if (!w.menu) snapshot(w, "+0,2s"); }
        if (!s2 && el > 0.6) { s2 = true; for (Win& w : wins) if (!w.menu) snapshot(w, "+0,6s"); }
        if (dialog && !dialogOpened && el > 1.5) {
            dialogOpened = true;
            create("pkprobe-dialogi", width * 4 / 5, height * 4 / 5, mainId, true);
        }
        if (!s3 && el > 3.0) { s3 = true; for (Win& w : wins) if (!w.menu) snapshot(w, "+3s"); }
        if (!s4 && el > 6.0) { s4 = true; for (Win& w : wins) if (!w.menu) snapshot(w, "+6s"); }
        if (el > exitAfter) { say("aikaraja (%d s): ohjelma päättyy", exitAfter); break; }
        xcb_generic_event_t* ev = xcb_poll_for_event(c);
        if (!ev) {
            if (xcb_connection_has_error(c)) break;
            timespec sl{0, 2000000};
            nanosleep(&sl, nullptr);
            continue;
        }
        const int t = ev->response_type & 0x7f;
        xcb_window_t evWin = 0;
        switch (t) {
        case XCB_CONFIGURE_NOTIFY: evWin = reinterpret_cast<xcb_configure_notify_event_t*>(ev)->window; break;
        case XCB_EXPOSE: evWin = reinterpret_cast<xcb_expose_event_t*>(ev)->window; break;
        case XCB_BUTTON_PRESS: evWin = reinterpret_cast<xcb_button_press_event_t*>(ev)->event; break;
        case XCB_CLIENT_MESSAGE: evWin = reinterpret_cast<xcb_client_message_event_t*>(ev)->window; break;
        default: break;
        }
        Win* w = find(evWin);
        say("X→OHJELMA %s", eventText(ev, w).c_str());
        if (t == XCB_EXPOSE && w) {
            auto* e = reinterpret_cast<xcb_expose_event_t*>(ev);
            if (e->count == 0) paint(*w, e->x, e->y, e->width, e->height);
        } else if (t == XCB_BUTTON_PRESS && w && wantMenu && !w->menu) {
            auto* e = reinterpret_cast<xcb_button_press_event_t*>(ev);
            openMenu(*w, e->event_x, e->event_y);
        } else if (t == XCB_CLIENT_MESSAGE) {
            auto* e = reinterpret_cast<xcb_client_message_event_t*>(ev);
            if (e->type == A_protocols && e->data.data32[0] == A_delete) { say("WM_DELETE_WINDOW: ohjelma sulkeutuu"); free(ev); break; }
        }
        free(ev);
    }
    for (Win& w : wins) if (!w.menu) snapshot(w, "LOPUSSA");
    xcb_disconnect(c);
    if (logf) fclose(logf);
    return 0;
}
