#include "PopupGuard.h"
#include "ShellInternal.h"
#include <QGuiApplication>
#include <QScreen>
#include "IconRef.h"

// --- Käynnistä-valikko: moduulien määrittelemät osat -------------------------------------------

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
        if (!out.isEmpty()) out.append(QJsonObject{{"type", "separator"}});   // osien väliin erotin
        for (const QJsonValue& v : Menus::toJson(s.entries)) out.append(v);
    }
    return out;
}

// Valittu kohta: sisäänrakennettu toiminto tai tapahtuma osan omistajalle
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

// Moduulin käynnistys ~/.config/qonduit/modules/*.json-määrityksestä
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

// Käynnistä-valikon rivit QML:lle; `actions` saa kunkin valittavan rivin toiminnon (rivin `ref` on sen indeksi)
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

// Käynnistä-valikko QML-ponnahdusikkunana tehtäväpalkin yläpuolella (spec/qml/startmenu.qml); ellei se lataudu, käytetään QMenu-valikkoa
void TaskBar::showQmlStartMenu(int buttonX, bool warmup) {
    if (!warmup && startPopup_) { startPopup_->close(); return; }   // painike sulkee avoimen valikon
    const QString startQml = ShellQml::instance().source("startmenu");
    if (startQml.isEmpty()) { showWidgetStartMenu(); return; }
    auto actions = std::make_shared<QList<std::function<void()>>>();
    const QVariantList model = startModel(actions.get());
    // Alivalikot: QML saa lapset rivin mukana (children), litistys tehdään QML:ssä
    QVariantMap colors;
    const Theme& t = Theme::instance();
    for (const char* key : {"taskbar_bg", "taskbar_border", "taskbar_text", "taskbar_text_muted", "taskbar_hover", "accent"}) colors.insert(key, t.color(key).name(QColor::HexArgb));
    QVariantMap initial = ShellQml::instance().data("startmenu");
    initial.insert("colors", colors);
    initial.insert("items", model);
    initial.insert("itemsNonce", 1);
    {   // suurin korkeus: ruudun työalue miinus tehtäväpalkki
        const QScreen* sc = QGuiApplication::screenAt(mapToGlobal(QPoint(0, 0)));
        const int avail = (sc ? sc->availableGeometry().height() : 800) - height() - 24;
        initial.insert("maxHeight", qMax(200, avail));
    }
    auto* view = new QmlView(nullptr, "startmenu", initial);
    // Esilämmitys: ei Popup-ikkunaa (se kaappaisi syötteen), vaan kohdistamaton, syötteen läpäisevä ikkuna ruudun ulkopuolella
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
        if (ref >= 0 && ref < actions->size()) QTimer::singleShot(0, [fn = (*actions)[ref]] { fn(); });   // valikko sulkeutuu ennen toimintoa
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
    // Valikon korkeus tarkentuu vasta, kun rivit on luotu: pidetään alareuna tehtäväpalkin yläpuolella koon muuttuessa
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

// Esilataus: QML-moottori, valikon komponentti, fontit ja grafiikkapino lämpiävät käynnistyksessä, jotta ensimmäinen avaus on yhtä nopea kuin myöhemmät
void TaskBar::prewarmStartMenu() {
    if (!ShellQml::instance().source("startmenu").isEmpty()) showQmlStartMenu(0, true);   // QML tulee moduulilta; ilman sitä ei ole mitään lämmitettävää
}
