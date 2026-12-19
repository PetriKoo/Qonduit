#include "Theme.h"

#include <QDir>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonValue>
#include <QRegularExpression>

namespace {

struct ColorDef { const char* key; const char* value; };
const ColorDef kColors[] = {
    {"accent", "#4F7CFF"}, {"accent_hover", "#6B92FF"}, {"text", "#EBEEFF"}, {"text_muted", "#A0A8C8"},
    {"error", "#FF8C8C"}, {"desktop_text", "#F0F3FF"}, {"desktop_icon_tint", "#EBEEFF"}, {"panel_bg", "#F4F5FA"},
    {"panel_text", "#1E2130"}, {"taskbar_bg", "#0C0F20EB"}, {"taskbar_text", "#FFFFFF"}, {"taskbar_text_muted", "#B4BCDC"},
    {"taskbar_hover", "#FFFFFF2D"}, {"taskbar_active", "#FFFFFF28"}, {"taskbar_border", "#FFFFFF1E"}, {"notice", "#FBBF24"},
    {"card_bg", "#0E1226AF"}, {"card_border", "#FFFFFF26"}, {"field_bg", "#FFFFFF14"}, {"field_bg_focus", "#FFFFFF22"},
    {"field_border", "#FFFFFF2D"}, {"button_disabled", "#5A6078"}, {"splash_bg", "#000000"}, {"drop_accept", "#3CC878"},
    {"drop_deny", "#EB5050"}, {"frame_active", "#308CC6"}, {"frame_active_text", "#FFFFFF"}, {"frame_inactive", "#EFEFEF"},
    {"frame_inactive_text", "#000000"}};

struct IntDef { const char* key; int value; int min; int max; };
const IntDef kMetrics[] = {
    {"taskbar_height", 48, 24, 200}, {"card_radius", 28, 0, 60}, {"control_radius", 14, 0, 30},
    {"icon_width", 92, 48, 300}, {"icon_height", 98, 48, 300}, {"icon_size", 48, 16, 128}, {"icon_margin", 10, 0, 100},
    {"clock_big_size", 84, 24, 200}};
const IntDef kTiming[] = {
    {"splash_fade_in", 1500, 0, 10000}, {"splash_hold", 1300, 0, 10000}, {"splash_fade_out", 900, 0, 10000},
    {"drop_timeout", 10000, 1000, 120000}, {"notice_duration", 6000, 500, 60000}, {"long_press", 800, 0, 10000}};

const char* const kFlags[] = {"taskbar_visible", "taskbar_clock", "taskbar_windows", "taskbar_start"};   // oletus: kaikki päällä

struct StringDef { const char* key; const char* value; };
const StringDef kStrings[] = {
    {"locale", "fi"},
    {"clock.time_format", "HH:mm"}, {"clock.date_format", "d.M.yyyy"},
    {"taskbar.start", "Käynnistä"},
    {"menu.host_name", "Qonduit"}, {"menu.no_modules", "(ei moduuleja)"}, {"menu.shutdown", "Sammuta"},
    {"shutdown.title", "Sammuta"}, {"shutdown.question", "Sammutetaanko Qonduit?"},
    {"button.ok", "OK"}, {"button.cancel", "Peruuta"}, {"button.yes", "Kyllä"}, {"button.no", "Ei"},
    {"notice.module_ended", "{app} päättyi"}, {"notice.module_start_failed", "Moduulin käynnistys epäonnistui: {name}"},
    {"notice.drop_timeout", "Moduuli ei vastannut pudotukseen"}, {"notice.drop_rejected", "«{name}» ei hyväksy tätä tyyppiä"},
    {"notice.drop_invalid", "Pudotus ei kelpaa"},
    {"item.open", "Avaa"}, {"item.rename", "Nimeä uudelleen…"}, {"item.delete", "Poista…"}, {"item.new", "Uusi {type}…"}, {"item.new_title", "Uusi {type}"},
    {"item.name_label", "Nimi:"},
    {"window.above", "Pidä päällimmäisenä"}, {"window.minimize", "Pienennä"}, {"window.maximize", "Suurenna"}, {"window.restore", "Palauta"}, {"window.close", "Sulje"}};


QString canonical(const QColor& c) {
    return QString("#%1%2%3%4").arg(c.red(), 2, 16, QChar('0')).arg(c.green(), 2, 16, QChar('0'))
        .arg(c.blue(), 2, 16, QChar('0')).arg(c.alpha(), 2, 16, QChar('0')).toUpper();
}

QColor fromCanonical(const QString& s) {   // #RRGGBBAA
    bool ok = false;
    const uint v = s.mid(1).toUInt(&ok, 16);
    return QColor((v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF);
}

// Hyväksyy #RGB, #RRGGBB, #RRGGBBAA, rgb(r,g,b), rgba(r,g,b,a) (a = 0..1 tai prosentti) ja värinimet
bool parseColor(const QJsonValue& value, QColor* out) {
    if (!value.isString()) return false;
    const QString s = value.toString().trimmed();
    static const QRegularExpression hex("^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$");
    static const QRegularExpression fn("^rgba?\\(\\s*(\\d{1,3})\\s*,\\s*(\\d{1,3})\\s*,\\s*(\\d{1,3})\\s*(?:,\\s*([0-9.]+)(%?)\\s*)?\\)$");
    if (auto m = hex.match(s); m.hasMatch()) {
        const QString h = m.captured(1);
        if (h.size() == 3) {
            *out = QColor(QString("#%1%1%2%2%3%3").arg(h[0]).arg(h[1]).arg(h[2]));
        } else if (h.size() == 6) {
            *out = QColor("#" + h);
        } else {
            *out = QColor(h.mid(0, 2).toInt(nullptr, 16), h.mid(2, 2).toInt(nullptr, 16), h.mid(4, 2).toInt(nullptr, 16),
                          h.mid(6, 2).toInt(nullptr, 16));
        }
        return true;
    }
    if (auto m = fn.match(s); m.hasMatch()) {
        const int r = m.captured(1).toInt(), g = m.captured(2).toInt(), b = m.captured(3).toInt();
        if (r > 255 || g > 255 || b > 255) return false;
        double a = 1.0;
        if (!m.captured(4).isEmpty()) {
            bool ok = false;
            a = m.captured(4).toDouble(&ok);
            if (!ok) return false;
            if (m.captured(5) == "%") a /= 100.0;
            if (a < 0 || a > 1) return false;
        }
        *out = QColor(r, g, b, int(a * 255 + 0.5));
        return true;
    }
    static const QRegularExpression named("^[A-Za-z]+$");
    if (named.match(s).hasMatch() && QColor::isValidColorName(s)) {
        *out = QColor::fromString(s);
        return true;
    }
    return false;
}

bool inRange(const QJsonValue& v, const IntDef& def, int* out) {
    if (!v.isDouble()) return false;
    const double d = v.toDouble();
    if (d != int(d) || d < def.min || d > def.max) return false;
    *out = int(d);
    return true;
}

const IntDef* findInt(const IntDef* table, size_t n, const QString& key) {
    for (size_t i = 0; i < n; ++i) if (key == table[i].key) return &table[i];
    return nullptr;
}

bool knownColor(const QString& key) {
    for (const auto& d : kColors) if (key == d.key) return true;
    return false;
}

bool validAssetName(const QString& name) {
    static const QRegularExpression re("^[A-Za-z0-9_][A-Za-z0-9._ -]{0,127}$");
    return re.match(name).hasMatch();
}

}  // namespace

// --- Theme -----------------------------------------------------------------------------------------

Theme::Theme() { data_ = defaults(); }

Theme& Theme::instance() {
    static Theme t;
    return t;
}

Theme::Data Theme::defaults() {
    Data d;
    for (const auto& c : kColors) { QColor col; parseColor(QString::fromLatin1(c.value), &col); d.colors.insert(c.key, col); }
    for (const auto& m : kMetrics) d.metrics.insert(m.key, m.value);
    for (const auto& t : kTiming) d.timing.insert(t.key, t.value);
    for (const char* f : kFlags) d.flags.insert(f, true);
    d.wallpaper.from = QColor(0x09, 0x0D, 0x1F);
    d.wallpaper.to = QColor(0x1E, 0x1B, 0x4B);
    d.wallpaper.glows = {{0.18, 0.22, 0.55, QColor(56, 189, 248, 70)}, {0.85, 0.85, 0.60, QColor(99, 102, 241, 85)},
                         {0.70, 0.10, 0.35, QColor(249, 115, 22, 28)}};
    return d;
}

QString Theme::css(const QString& key) const {
    const QColor c = color(key);
    return QString("rgba(%1,%2,%3,%4)").arg(c.red()).arg(c.green()).arg(c.blue()).arg(c.alpha());
}

QString Theme::style(QString tmpl) const {
    static const QRegularExpression re("@([a-z_]+)@");
    QString out;
    qsizetype last = 0;
    for (auto it = re.globalMatch(tmpl); it.hasNext();) {
        const auto m = it.next();
        out += tmpl.mid(last, m.capturedStart() - last);
        const QString key = m.captured(1);
        if (data_.colors.contains(key)) out += css(key);
        else if (data_.metrics.contains(key)) out += QString::number(data_.metrics.value(key)) + "px";
        else out += m.captured(0);
        last = m.capturedEnd();
    }
    return out + tmpl.mid(last);
}

QImage Theme::wallpaperImage() const {
    const QString& file = data_.wallpaper.file;
    if (file.isEmpty()) return QImage();
    if (file == cachedImageFile_) return cachedImage_;
    QImage img;
    for (const QString& dir : assetDirs_) {
        const QString path = QDir(dir).filePath(file);
        if (QFileInfo::exists(path) && img.load(path)) break;
    }
    cachedImageFile_ = file;
    cachedImage_ = img;
    return img;
}

QImage Theme::loadImage(const QString& name) const {
    if (!validAssetName(name)) return QImage();
    for (const QString& dir : imageDirs_) {
        const QString path = QDir(dir).filePath(name);
        QImage img;
        if (QFileInfo::exists(path) && img.load(path)) return img;
    }
    return QImage();
}

// Validoi ja normalisoi kerroksen; virheellinen arvo hylkää koko viestin
bool Theme::setLayer(const void* owner, const QJsonObject& theme, QString* error, QStringList* unknown) {
    QJsonObject norm;
    auto fail = [&](const QString& msg) { *error = msg; return false; };

    for (auto top = theme.begin(); top != theme.end(); ++top) {
        const QString section = top.key();
        if (section == "colors") {
            if (!top->isObject()) return fail("colors: pitää olla objekti");
            QJsonObject out;
            for (const QString& k : top->toObject().keys()) {
                if (!knownColor(k)) { unknown->append("colors." + k); continue; }
                QColor c;
                if (!parseColor(top->toObject().value(k), &c)) return fail("colors." + k + ": virheellinen väri");
                out.insert(k, canonical(c));
            }
            norm.insert("colors", out);
        } else if (section == "metrics" || section == "timing") {
            if (!top->isObject()) return fail(section + ": pitää olla objekti");
            const IntDef* table = section == "metrics" ? kMetrics : kTiming;
            const size_t n = section == "metrics" ? std::size(kMetrics) : std::size(kTiming);
            QJsonObject out;
            for (const QString& k : top->toObject().keys()) {
                const IntDef* def = findInt(table, n, k);
                if (!def) { unknown->append(section + "." + k); continue; }
                int v = 0;
                if (!inRange(top->toObject().value(k), *def, &v)) {
                    return fail(QString("%1.%2: pitää olla kokonaisluku %3–%4").arg(section, k).arg(def->min).arg(def->max));
                }
                out.insert(k, v);
            }
            norm.insert(section, out);
        } else if (section == "flags") {
            if (!top->isObject()) return fail("flags: pitää olla objekti");
            QJsonObject out;
            for (const QString& k : top->toObject().keys()) {
                bool known = false;
                for (const char* f : kFlags) if (k == f) known = true;
                if (!known) { unknown->append("flags." + k); continue; }
                if (!top->toObject().value(k).isBool()) return fail("flags." + k + ": pitää olla totuusarvo");
                out.insert(k, top->toObject().value(k).toBool());
            }
            norm.insert("flags", out);
        } else if (section == "font") {
            if (!top->isObject()) return fail("font: pitää olla objekti");
            QJsonObject out;
            for (const QString& k : top->toObject().keys()) {
                const QJsonValue v = top->toObject().value(k);
                if (k == "family") {
                    if (!v.isString() || v.toString().size() > 128) return fail("font.family: pitää olla teksti");
                    out.insert(k, v.toString());
                } else if (k == "size") {
                    if (!v.isDouble() || v.toDouble() != int(v.toDouble()) || v.toInt() < 0 || v.toInt() > 48) {
                        return fail("font.size: pitää olla kokonaisluku 0–48 (0 = oletus)");
                    }
                    out.insert(k, v.toInt());
                } else {
                    unknown->append("font." + k);
                }
            }
            norm.insert("font", out);
        } else if (section == "wallpaper") {
            if (!top->isObject()) return fail("wallpaper: pitää olla objekti");
            QJsonObject out;
            const QJsonObject wp = top->toObject();
            for (const QString& k : wp.keys()) {
                const QJsonValue v = wp.value(k);
                if (k == "type") {
                    if (v.toString() != "gradient" && v.toString() != "image") return fail("wallpaper.type: gradient tai image");
                    out.insert(k, v.toString());
                } else if (k == "mode") {
                    const QString m = v.toString();
                    if (m != "fill" && m != "fit" && m != "center" && m != "tile") return fail("wallpaper.mode: fill, fit, center tai tile");
                    out.insert(k, m);
                } else if (k == "from" || k == "to") {
                    QColor c;
                    if (!parseColor(v, &c)) return fail("wallpaper." + k + ": virheellinen väri");
                    out.insert(k, canonical(c));
                } else if (k == "file") {
                    if (!v.isString() || !validAssetName(v.toString())) return fail("wallpaper.file: vain tiedostonimi (ei polkua)");
                    out.insert(k, v.toString());
                } else if (k == "glows") {
                    if (!v.isArray() || v.toArray().size() > 8) return fail("wallpaper.glows: lista, enintään 8 hehkua");
                    QJsonArray arr;
                    for (const QJsonValue& gv : v.toArray()) {
                        const QJsonObject g = gv.toObject();
                        QColor c;
                        if (!gv.isObject() || !g.value("x").isDouble() || !g.value("y").isDouble() || !g.value("radius").isDouble()
                            || !parseColor(g.value("color"), &c)) {
                            return fail("wallpaper.glows: jokaisella hehkulla pitää olla x, y, radius ja color");
                        }
                        const double x = g.value("x").toDouble(), y = g.value("y").toDouble(), r = g.value("radius").toDouble();
                        if (x < 0 || x > 1 || y < 0 || y > 1 || r < 0.05 || r > 3) return fail("wallpaper.glows: x,y 0–1 ja radius 0,05–3");
                        arr.append(QJsonObject{{"x", x}, {"y", y}, {"radius", r}, {"color", canonical(c)}});
                    }
                    out.insert(k, arr);
                } else {
                    unknown->append("wallpaper." + k);
                }
            }
            norm.insert("wallpaper", out);
        } else {
            unknown->append(section);
        }
    }

    // Yhdistetään omistajan aiempaan kerrokseen (osittaiset päivitykset kertyvät)
    QJsonObject merged;
    for (const Layer& l : std::as_const(layers_)) if (l.owner == owner) merged = l.norm;
    for (const QString& section : norm.keys()) {
        QJsonObject s = merged.value(section).toObject();
        const QJsonObject add = norm.value(section).toObject();
        for (const QString& k : add.keys()) s.insert(k, add.value(k));
        merged.insert(section, s);
    }
    bool found = false;
    for (Layer& l : layers_) if (l.owner == owner) { l.norm = merged; found = true; }
    if (!found) layers_.append({owner, merged});
    recompute();
    return true;
}

void Theme::removeLayer(const void* owner) {
    const auto before = layers_.size();
    layers_.removeIf([owner](const Layer& l) { return l.owner == owner; });
    if (layers_.size() != before) recompute();
}

void Theme::apply(Data& d, const QJsonObject& norm) {
    const QJsonObject colors = norm.value("colors").toObject();
    for (const QString& k : colors.keys()) d.colors.insert(k, fromCanonical(colors.value(k).toString()));
    for (const char* section : {"metrics", "timing"}) {
        const QJsonObject o = norm.value(section).toObject();
        for (const QString& k : o.keys()) (QString(section) == "metrics" ? d.metrics : d.timing).insert(k, o.value(k).toInt());
    }
    const QJsonObject flags = norm.value("flags").toObject();
    for (const QString& k : flags.keys()) d.flags.insert(k, flags.value(k).toBool());
    const QJsonObject font = norm.value("font").toObject();
    if (font.contains("family")) d.fontFamily = font.value("family").toString();
    if (font.contains("size")) d.fontSize = font.value("size").toInt();
    const QJsonObject wp = norm.value("wallpaper").toObject();
    if (wp.contains("type")) d.wallpaper.type = wp.value("type").toString();
    if (wp.contains("mode")) d.wallpaper.mode = wp.value("mode").toString();
    if (wp.contains("file")) d.wallpaper.file = wp.value("file").toString();
    if (wp.contains("from")) d.wallpaper.from = fromCanonical(wp.value("from").toString());
    if (wp.contains("to")) d.wallpaper.to = fromCanonical(wp.value("to").toString());
    if (wp.contains("glows")) {
        d.wallpaper.glows.clear();
        for (const QJsonValue& gv : wp.value("glows").toArray()) {
            const QJsonObject g = gv.toObject();
            d.wallpaper.glows.append({g.value("x").toDouble(), g.value("y").toDouble(), g.value("radius").toDouble(),
                                      fromCanonical(g.value("color").toString())});
        }
    }
}

void Theme::recompute() {
    data_ = defaults();
    for (const Layer& l : std::as_const(layers_)) apply(data_, l.norm);
    cachedImageFile_.clear();
    cachedImage_ = QImage();
    emit changed();
}

QJsonObject Theme::toJson(const Data& d) {
    QJsonObject colors, metrics, timing, flags;
    for (const auto& c : kColors) colors.insert(c.key, canonical(d.colors.value(c.key)));
    for (const auto& m : kMetrics) metrics.insert(m.key, d.metrics.value(m.key));
    for (const auto& t : kTiming) timing.insert(t.key, d.timing.value(t.key));
    for (const char* f : kFlags) flags.insert(f, d.flags.value(f));
    QJsonArray glows;
    for (const Glow& g : d.wallpaper.glows) glows.append(QJsonObject{{"x", g.x}, {"y", g.y}, {"radius", g.radius}, {"color", canonical(g.color)}});
    return {{"colors", colors}, {"metrics", metrics}, {"timing", timing}, {"flags", flags},
            {"font", QJsonObject{{"family", d.fontFamily}, {"size", d.fontSize}}},
            {"wallpaper", QJsonObject{{"type", d.wallpaper.type}, {"mode", d.wallpaper.mode}, {"file", d.wallpaper.file},
                                      {"from", canonical(d.wallpaper.from)}, {"to", canonical(d.wallpaper.to)}, {"glows", glows}}}};
}

QJsonObject Theme::dump() const { return toJson(data_); }

QJsonObject Theme::defaultsDump() { return toJson(defaults()); }

// --- Strings ---------------------------------------------------------------------------------------

Strings::Strings() { recompute(); }

Strings& Strings::instance() {
    static Strings s;
    return s;
}

QString Strings::format(const QString& key, const QHash<QString, QString>& vars) const {
    QString t = text(key);
    for (auto it = vars.begin(); it != vars.end(); ++it) t.replace("{" + it.key() + "}", it.value());
    return t;
}

bool Strings::setLayer(const void* owner, const QJsonObject& strings, QString* error, QStringList* unknown) {
    QHash<QString, QString> accepted;
    for (auto it = strings.begin(); it != strings.end(); ++it) {
        bool known = false;
        for (const auto& d : kStrings) if (it.key() == d.key) known = true;
        if (!known) { unknown->append(it.key()); continue; }
        if (!it->isString() || it->toString().size() > 500) {
            *error = it.key() + ": pitää olla teksti (enintään 500 merkkiä)";
            return false;
        }
        accepted.insert(it.key(), it->toString());
    }
    bool found = false;
    for (Layer& l : layers_) if (l.owner == owner) { l.values.insert(accepted); found = true; }
    if (!found) layers_.append({owner, accepted});
    recompute();
    return true;
}

void Strings::removeLayer(const void* owner) {
    const auto before = layers_.size();
    layers_.removeIf([owner](const Layer& l) { return l.owner == owner; });
    if (layers_.size() != before) recompute();
}

void Strings::recompute() {
    effective_.clear();
    for (const auto& d : kStrings) effective_.insert(d.key, QString::fromUtf8(d.value));
    for (const Layer& l : std::as_const(layers_)) effective_.insert(l.values);
    emit changed();
}

QJsonObject Strings::dump() const {
    QJsonObject o;
    for (const auto& d : kStrings) o.insert(d.key, effective_.value(d.key));
    return o;
}

QJsonObject Strings::defaultsDump() {
    QJsonObject o;
    for (const auto& d : kStrings) o.insert(d.key, QString::fromUtf8(d.value));
    return o;
}
