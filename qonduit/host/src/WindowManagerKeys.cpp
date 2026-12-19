#include "WindowManagerInternal.h"

// --- pikanäppäimet (protokolla 12.6) ------------------------------------------------------------

namespace {

uint32_t keysymFor(const QString& name) {
    const QString n = name.toLower();
    if (n.size() == 1 && n[0].unicode() >= 0x20 && n[0].unicode() < 0x7f) return n[0].unicode();
    static const QHash<QString, uint32_t> table{
        {"return", 0xff0d}, {"enter", 0xff0d}, {"tab", 0xff09}, {"escape", 0xff1b}, {"esc", 0xff1b}, {"space", 0x20},
        {"backspace", 0xff08}, {"delete", 0xffff}, {"insert", 0xff63}, {"home", 0xff50}, {"left", 0xff51}, {"up", 0xff52},
        {"right", 0xff53}, {"down", 0xff54}, {"pageup", 0xff55}, {"pagedown", 0xff56}, {"end", 0xff57}, {"print", 0xff61},
        {"minus", 0x2d}, {"plus", 0x2b}, {"comma", 0x2c}, {"period", 0x2e}, {"slash", 0x2f}, {"backslash", 0x5c},
        {"xf86audioraisevolume", 0x1008ff13}, {"xf86audiolowervolume", 0x1008ff11}, {"xf86audiomute", 0x1008ff12}, {"xf86audiomicmute", 0x1008ffb2},
        {"xf86audioplay", 0x1008ff14}, {"xf86audiostop", 0x1008ff15}, {"xf86audioprev", 0x1008ff16}, {"xf86audionext", 0x1008ff17},
        {"xf86monbrightnessup", 0x1008ff02}, {"xf86monbrightnessdown", 0x1008ff03}, {"xf86sleep", 0x1008ff2f}, {"xf86poweroff", 0x1008ff2a},
        {"equal", 0x3d}, {"semicolon", 0x3b}, {"apostrophe", 0x27}, {"grave", 0x60}};
    if (table.contains(n)) return table.value(n);
    if (n.size() >= 2 && n[0] == 'f') {
        bool ok = false;
        const int f = n.mid(1).toInt(&ok);
        if (ok && f >= 1 && f <= 12) return 0xffbe + uint32_t(f - 1);
    }
    return 0;
}

bool parseCombo(const QString& text, uint16_t* mods, uint32_t* sym, QString* why) {
    const QStringList parts = text.split('+', Qt::SkipEmptyParts);
    if (parts.isEmpty()) { *why = "tyhjä yhdistelmä"; return false; }
    *mods = 0;
    for (int i = 0; i + 1 < parts.size(); ++i) {
        const QString p = parts[i].trimmed().toLower();
        if (p == "ctrl" || p == "control") *mods |= XCB_MOD_MASK_CONTROL;
        else if (p == "alt" || p == "mod1") *mods |= XCB_MOD_MASK_1;
        else if (p == "shift") *mods |= XCB_MOD_MASK_SHIFT;
        else if (p == "super" || p == "win" || p == "meta" || p == "mod4") *mods |= XCB_MOD_MASK_4;
        else { *why = "tuntematon muokkausnäppäin " + parts[i]; return false; }
    }
    *sym = keysymFor(parts.last().trimmed());
    if (!*sym) { *why = "tuntematon näppäin " + parts.last(); return false; }
    return true;
}

}  // namespace

QList<xcb_keycode_t> WindowManager::keycodesFor(uint32_t sym) {
    QList<xcb_keycode_t> out;
    const xcb_setup_t* setup = xcb_get_setup(conn_);
    const int first = setup->min_keycode, count = setup->max_keycode - setup->min_keycode + 1;
    xcb_get_keyboard_mapping_reply_t* r = xcb_get_keyboard_mapping_reply(conn_, xcb_get_keyboard_mapping(conn_, uint8_t(first), uint8_t(count)), nullptr);
    if (!r) return out;
    const xcb_keysym_t* syms = xcb_get_keyboard_mapping_keysyms(r);
    const int per = r->keysyms_per_keycode;
    for (int kc = 0; kc < count; ++kc) {
        for (int col = 0; col < qMin(per, 2); ++col) {   // ilman ja Shiftin kanssa
            if (syms[kc * per + col] == sym) {
                out << xcb_keycode_t(first + kc);
                break;
            }
        }
    }
    freeReply(r);
    return out;
}

bool WindowManager::setKeys(QObject* owner, const QJsonArray& keys, QString* error, QStringList* failed) {
    if (keys.size() > 200) {
        if (error) *error = "enintään 200 näppäinyhdistelmää";
        return false;
    }
    QList<KeyBinding> parsed;
    QSet<QPair<uint16_t, uint32_t>> seen;
    QSet<QString> ids;
    for (int i = 0; i < keys.size(); ++i) {
        const QString at = QString("kohta %1: ").arg(i + 1);
        if (!keys[i].isObject()) { if (error) *error = at + "pitää olla objekti"; return false; }
        const QJsonObject o = keys[i].toObject();
        for (auto it = o.begin(); it != o.end(); ++it) {
            if (it.key() != "id" && it.key() != "key") { if (error) *error = at + "tuntematon kenttä " + it.key(); return false; }
        }
        KeyBinding b;
        b.id = o.value("id").toString();
        if (!o.value("id").isString() || b.id.isEmpty() || b.id.size() > 64) { if (error) *error = at + "id: 1–64 merkin merkkijono"; return false; }
        if (ids.contains(b.id)) { if (error) *error = at + "id esiintyy kahdesti: " + b.id; return false; }
        ids.insert(b.id);
        QString why;
        if (!o.value("key").isString() || !parseCombo(o.value("key").toString(), &b.mods, &b.sym, &why)) {
            if (error) *error = at + "key: " + (why.isEmpty() ? "pitää olla merkkijono" : why);
            return false;
        }
        if (seen.contains({b.mods, b.sym})) { if (error) *error = at + "sama yhdistelmä kahdesti: " + o.value("key").toString(); return false; }
        seen.insert({b.mods, b.sym});
        b.codes = keycodesFor(b.sym);
        parsed << b;
    }
    removeKeys(owner);
    if (!parsed.isEmpty()) keyLayers_.prepend(KeyLayer{owner, parsed});
    regrabKeys(owner, failed);
    return true;
}

void WindowManager::removeKeys(QObject* owner) {
    bool changed = false;
    for (int i = keyLayers_.size() - 1; i >= 0; --i) {
        if (keyLayers_[i].owner == owner) {
            keyLayers_.removeAt(i);
            changed = true;
        }
    }
    if (changed && conn_) regrabKeys(nullptr, nullptr);
}

// Kaappaa kaikki kerrosten yhdistelmät juuresta (uusin kerros voittaa saman yhdistelmän); lukitusnäppäimet (Caps, Num) eivät estä
void WindowManager::regrabKeys(const QObject* reportFor, QStringList* failed) {
    xcb_ungrab_key(conn_, XCB_GRAB_ANY, root_, XCB_MOD_MASK_ANY);
    QSet<QPair<uint16_t, xcb_keycode_t>> taken;
    const uint16_t locks[] = {0, XCB_MOD_MASK_LOCK, XCB_MOD_MASK_2, uint16_t(XCB_MOD_MASK_LOCK | XCB_MOD_MASK_2)};
    for (const KeyLayer& layer : std::as_const(keyLayers_)) {
        for (const KeyBinding& b : layer.binds) {
            bool bad = b.codes.isEmpty();
            for (xcb_keycode_t code : b.codes) {
                if (taken.contains({b.mods, code})) continue;   // uudempi kerros on jo ottanut
                taken.insert({b.mods, code});
                for (uint16_t lock : locks) {
                    xcb_void_cookie_t c = xcb_grab_key_checked(conn_, 1, root_, uint16_t(b.mods | lock), code, XCB_GRAB_MODE_ASYNC, XCB_GRAB_MODE_ASYNC);
                    if (xcb_generic_error_t* err = xcb_request_check(conn_, c)) {   // toinen ohjelma on jo kaapannut
                        freeReply(err);
                        bad = true;
                    }
                }
            }
            if (bad && failed && layer.owner == reportFor) failed->append(b.id);
        }
    }
    xcb_flush(conn_);
}

void WindowManager::onKeyPress(uint8_t code, uint16_t state) {
    const uint16_t mods = state & (XCB_MOD_MASK_SHIFT | XCB_MOD_MASK_CONTROL | XCB_MOD_MASK_1 | XCB_MOD_MASK_4);
    for (const KeyLayer& layer : std::as_const(keyLayers_)) {
        for (const KeyBinding& b : layer.binds) {
            if (b.mods == mods && b.codes.contains(code)) {
                emit keyPressed(layer.owner, b.id);
                return;
            }
        }
    }
}
