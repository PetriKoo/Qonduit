#include "PopupGuard.h"
#include "ShellInternal.h"
#include <QGuiApplication>
#include <QScreen>
#include "IconRef.h"

// --- The start menu: parts defined by modules -------------------------------------------

void TaskBar::setStartMenu(QObject* owner, const QList<MenuEntry>& entries) {
    for (int i = 0; i < startSections_.size(); ++i) {
        if (startSections_[i].owner == owner) {
            if (entries.isEmpty()) startSections_.removeAt(i);
            else startSections_[i].entries = entries;
            return;
        }
    }
    if (!entries.isEmpty()) startSections_.append({owner, entries});
}

void TaskBar::removeStartMenu(QObject* owner) {
    startSections_.removeIf([owner](const Section& s) { return s.owner == owner || s.owner.isNull(); });
}

QJsonArray TaskBar::startMenuJson() const {
    QJsonArray out;
    for (const Section& s : startSections_) {
        if (!out.isEmpty()) out.append(QJsonObject{{"type", "separator"}});   // a separator between the parts
        for (const QJsonValue& v : Menus::toJson(s.entries)) out.append(v);
    }
    return out;
}

// The chosen entry: a built-in action or an event for the part's owner
void TaskBar::activateStart(QObject* owner, const MenuEntry& e) {
    if (e.action == "shutdown") emit shutdownRequested();
    else if (!e.id.isEmpty()) emit startMenuTriggered(owner, e.id);
}

bool TaskBar::debugTriggerStart(const QString& id) {
    for (const Section& s : std::as_const(startSections_)) {
        if (const MenuEntry* e = Menus::find(s.entries, id)) {
            activateStart(s.owner, *e);
            return true;
        }
    }
    return false;
}

void TaskBar::showStartMenu() {
    if (qml_) showQmlStartMenu(0);
    else showWidgetStartMenu();
}

// Starting a module from a ~/.config/qonduit/modules/*.json definition
static void startModule(const QJsonObject& def, const QString& socketPath, const std::function<void(const QString&)>& failed) {
    const QJsonArray cmd = def.value("command").toArray();
    QProcess proc;
    proc.setProgram(cmd.at(0).toString());
    QStringList args;
    for (int i = 1; i < cmd.size(); ++i) args << cmd.at(i).toString();
    proc.setArguments(args);
    if (def.contains("cwd")) proc.setWorkingDirectory(def.value("cwd").toString());
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert("QONDUIT_SOCKET", socketPath);
    proc.setProcessEnvironment(env);
    if (!proc.startDetached()) failed(def.value("name").toString());
}

static QList<QJsonObject> moduleDefs() {
    QList<QJsonObject> out;
    const QDir dir(QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/qonduit/modules");
    for (const QFileInfo& fi : dir.entryInfoList({"*.json"}, QDir::Files, QDir::Name)) {
        QFile f(fi.absoluteFilePath());
        if (!f.open(QIODevice::ReadOnly)) continue;
        const QJsonObject def = QJsonDocument::fromJson(f.readAll()).object();
        if (def.value("name").toString().isEmpty() || def.value("command").toArray().isEmpty()) continue;
        out.append(def);
    }
    return out;
}

// The start menu's rows for the QML; `actions` gets each selectable row's action (the row's `ref` is its index)
QVariantList TaskBar::startModel(QList<std::function<void()>>* actions) {
    QVariantList out;
    auto add = [&](const QString& kind, const QString& label, bool enabled, std::function<void()> fn) {
        QVariantMap row{{"kind", kind}, {"label", label}, {"enabled", enabled}};
        if (fn) { row.insert("ref", int(actions->size())); actions->append(std::move(fn)); }
        out.append(row);
    };
    std::function<QVariantList(const QList<MenuEntry>&, QObject*)> convert = [&](const QList<MenuEntry>& entries, QObject* owner) {
        QVariantList list;
        for (const MenuEntry& e : entries) {
            using K = MenuEntry::Kind;
            QVariantMap row{{"label", e.label}, {"enabled", e.enabled}};
            if (!e.icon.isEmpty()) row.insert("icon", IconRef::isRef(e.icon) ? IconRef::dataUrl(e.icon, 32) : e.icon);
            switch (e.kind) {
            case K::Separator: row.insert("kind", "separator"); break;
            case K::Header: row.insert("kind", "header"); break;
            case K::Submenu: row.insert("kind", "submenu"); row.insert("children", convert(e.children, owner)); break;
            case K::Item:
                row.insert("kind", "item");
                row.insert("ref", int(actions->size()));
                actions->append([this, owner, e] { activateStart(owner, e); });
                break;
            }
            list.append(row);
        }
        return list;
    };
    if (!startSections_.isEmpty()) {
        bool first = true;
        for (const Section& section : std::as_const(startSections_)) {
            if (section.owner.isNull()) continue;
            if (!first) out.append(QVariantMap{{"kind", "separator"}});
            first = false;
            out.append(convert(section.entries, section.owner));
        }
        return out;
    }
    add("header", uiText("menu.host_name"), false, nullptr);
    out.append(QVariantMap{{"kind", "separator"}});
    const QList<QJsonObject> defs = moduleDefs();
    for (const QJsonObject& def : defs) {
        add("item", def.value("name").toString(), true, [this, def] {
            startModule(def, socketPath_, [this](const QString& name) { notify(uiFormat("notice.module_start_failed", {{"name", name}})); });
        });
    }
    if (defs.isEmpty()) add("header", uiText("menu.no_modules"), false, nullptr);
    out.append(QVariantMap{{"kind", "separator"}});
    add("item", uiText("menu.shutdown"), true, [this] { emit shutdownRequested(); });
    return out;
}

// The start menu as a QML popup above the taskbar (spec/qml/startmenu.qml); if it does not load, a QMenu is used
void TaskBar::showQmlStartMenu(int buttonX, bool warmup) {
    if (!warmup && startPopup_) { startPopup_->close(); return; }   // the button closes an open menu
    const QString startQml = ShellQml::instance().source("startmenu");
    if (startQml.isEmpty()) { showWidgetStartMenu(); return; }
    auto actions = std::make_shared<QList<std::function<void()>>>();
    const QVariantList model = startModel(actions.get());
    // Submenus: the QML gets the children with the row (children), the flattening is done in the QML
    QVariantMap colors;
    const Theme& t = Theme::instance();
    for (const char* key : {"taskbar_bg", "taskbar_border", "taskbar_text", "taskbar_text_muted", "taskbar_hover", "accent"}) colors.insert(key, t.color(key).name(QColor::HexArgb));
    QVariantMap initial = ShellQml::instance().data("startmenu");
    initial.insert("colors", colors);
    initial.insert("items", model);
    initial.insert("itemsNonce", 1);
    {   // the maximum height: the screen's work area minus the taskbar
        const QScreen* sc = QGuiApplication::screenAt(mapToGlobal(QPoint(0, 0)));
        const int avail = (sc ? sc->availableGeometry().height() : 800) - height() - 24;
        initial.insert("maxHeight", qMax(200, avail));
    }
    auto* view = new QmlView(nullptr, "startmenu", initial);
    // Prewarming: not a Popup window (it would grab the input), but an unfocused window outside the screen that lets input through
    view->setWindowFlags(warmup ? (Qt::Tool | Qt::FramelessWindowHint | Qt::WindowDoesNotAcceptFocus | Qt::WindowTransparentForInput) : (Qt::Popup | Qt::FramelessWindowHint));
    view->setAttribute(Qt::WA_DeleteOnClose);
    view->setResizeMode(QQuickWidget::SizeViewToRootObject);
    view->setMinimumSize(0, 0);
    QString err;
    ShellQml::instance().watch(view, "startmenu");
    if (!view->load(startQml, &err)) {
        ShellQml::instance().reportError("startmenu", err);
        delete view;
        showWidgetStartMenu();
        return;
    }
    connect(view, &QmlView::qmlEvent, this, [view, actions](const QString& name, const QJsonValue& value) {
        if (name == "close") { view->close(); return; }
        if (name != "choose") return;
        const int ref = value.toObject().value("ref").toInt(-1);
        view->close();
        if (ref >= 0 && ref < actions->size()) QTimer::singleShot(0, [fn = (*actions)[ref]] { fn(); });   // the menu closes before the action
    });
    if (warmup) {
        view->move(-20000, -20000);
        view->show();
        QTimer::singleShot(400, view, &QWidget::close);
        return;
    }
    startPopup_ = view;
    QQuickItem* root = view->rootObject();
    const QPoint barPos = (qml_ ? static_cast<QWidget*>(qml_) : this)->mapToGlobal(QPoint(buttonX, 0));
    // The menu's height becomes exact only when the rows have been created: the bottom edge is kept above the taskbar as the size changes
    auto place = [view, root, barPos] { view->move(barPos.x(), barPos.y() - (root ? int(root->height()) : view->height()) - 4); };
    if (root) {
        view->resize(int(root->width()), int(root->height()));
        connect(root, &QQuickItem::heightChanged, view, place);
    }
    place();
    view->show();
    PopupGuard::install(view);
    view->setFocus();
    if (root) root->forceActiveFocus();
}

void TaskBar::showWidgetStartMenu() {
    QMenu menu;
    if (!startSections_.isEmpty()) {
        bool first = true;
        for (const Section& section : std::as_const(startSections_)) {
            if (section.owner.isNull()) continue;
            if (!first) menu.addSeparator();
            first = false;
            QObject* owner = section.owner;
            Menus::populate(&menu, section.entries, [this, owner](const MenuEntry& e) { activateStart(owner, e); });
        }
        menu.exec(start_->mapToGlobal(QPoint(0, -menu.sizeHint().height())));
        return;
    }
    menu.addAction(uiText("menu.host_name"))->setEnabled(false);
    menu.addSeparator();
    const QList<QJsonObject> defs = moduleDefs();
    for (const QJsonObject& def : defs) {
        menu.addAction(def.value("name").toString(), this, [this, def] {
            startModule(def, socketPath_, [this](const QString& name) { notify(uiFormat("notice.module_start_failed", {{"name", name}})); });
        });
    }
    if (defs.isEmpty()) menu.addAction(uiText("menu.no_modules"))->setEnabled(false);
    menu.addSeparator();
    menu.addAction(uiText("menu.shutdown"), this, &TaskBar::shutdownRequested);
    menu.exec(start_->mapToGlobal(QPoint(0, -menu.sizeHint().height())));
}

// Preloading: the QML engine, the menu's component, the fonts and the graphics stack warm up at startup, so the first opening is as fast as later ones
void TaskBar::prewarmStartMenu() {
    if (!ShellQml::instance().source("startmenu").isEmpty()) showQmlStartMenu(0, true);   // the QML comes from the module; without it there is nothing to warm up
}
