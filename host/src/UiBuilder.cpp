#include "UiBuilder.h"

#include "QmlView.h"
#include "Server.h"
#include "Theme.h"

#include <QAbstractItemView>
#include <QBoxLayout>
#include <QDateTime>
#include <QEvent>
#include <QLocale>
#include <QPixmap>
#include <QShowEvent>
#include <QStyle>
#include <QTimer>
#include <QCheckBox>
#include <QComboBox>
#include <QDir>
#include <QFileInfo>
#include <QGroupBox>
#include <QHeaderView>
#include <QJsonArray>
#include <QLabel>
#include <QLineEdit>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QRegularExpression>
#include <QSignalBlocker>
#include <QSqlDatabase>
#include <QSqlError>
#include <QSqlQueryModel>
#include <QStandardItemModel>
#include <QTableView>

namespace {

constexpr int kMaxDepth = 16;
constexpr int kMaxComponents = 5000;

struct Ctx {
    ManagedWindow* w;
    QString cacheDir;
    int count = 0;
    QString* code;
    QString* error;

    bool fail(const QString& c, const QString& message) const {
        *code = c;
        *error = message;
        return false;
    }
};

QString cellText(const QJsonValue& v) {
    if (v.isString()) return v.toString();
    if (v.isDouble()) return QString::number(v.toDouble(), 'g', 15);
    if (v.isBool()) return v.toBool() ? QStringLiteral("true") : QStringLiteral("false");
    return QString();   // null and others
}

QJsonObject rowData(const QAbstractItemModel* model, int row) {
    QJsonObject obj;
    for (int c = 0; c < model->columnCount(); ++c) {
        obj.insert(model->headerData(c, Qt::Horizontal).toString(), model->data(model->index(row, c)).toString());
    }
    return obj;
}

// The table's selection and activation events; called every time the model changes
void wireTable(QTableView* view, ManagedWindow* w, const QString& id) {
    QObject::connect(view, &QAbstractItemView::activated, w, [w, view, id](const QModelIndex& idx) {
        if (!idx.isValid()) return;
        w->emitUserAction("table_row_activated", id, {{"row", rowData(view->model(), idx.row())}, {"row_index", idx.row()}});
    });
    if (view->selectionModel()) {
        QObject::connect(view->selectionModel(), &QItemSelectionModel::currentRowChanged, w,
                         [w, view, id](const QModelIndex& cur, const QModelIndex&) {
            if (!cur.isValid()) return;
            w->emitUserAction("table_selection_changed", id, {{"row", rowData(view->model(), cur.row())}, {"row_index", cur.row()}});
        });
    }
}

bool validSelect(const QString& query) {
    QString q = query.trimmed();
    if (q.endsWith(';')) q.chop(1);
    if (q.contains(';')) return false;   // only one statement
    static const QRegularExpression select("^\\s*select\\b", QRegularExpression::CaseInsensitiveOption);
    return select.match(q).hasMatch();
}

// Replaces the table's model and cleans up the previous one (the SQLite connection too)
void replaceModel(QTableView* view, ManagedWindow* w, const QString& id, QAbstractItemModel* model, const TableSource& src) {
    QAbstractItemModel* old = view->model();
    view->setModel(model);
    delete old;
    const auto prev = w->tables.value(id);
    if (!prev.connection.isEmpty()) {
        QSqlDatabase::removeDatabase(prev.connection);
        w->connNames.removeAll(prev.connection);
    }
    w->tables.insert(id, src);
    wireTable(view, w, id);
}

bool attachSource(QTableView* view, ManagedWindow* w, const QString& id, const QJsonObject& ds, const QString& cacheDir,
                  QString* code, QString* error) {
    auto fail = [&](const QString& c, const QString& m) { *code = c; *error = m; return false; };
    const QString type = ds.value("type").toString();

    if (type == "inline") {
        const QJsonArray cols = ds.value("columns").toArray();
        const QJsonArray rows = ds.value("rows").toArray();
        auto* model = new QStandardItemModel(rows.size(), cols.size(), view);
        for (int c = 0; c < cols.size(); ++c) model->setHeaderData(c, Qt::Horizontal, cols[c].toString());
        for (int r = 0; r < rows.size(); ++r) {
            const QJsonArray row = rows[r].toArray();
            for (int c = 0; c < cols.size() && c < row.size(); ++c) {
                auto* item = new QStandardItem(cellText(row[c]));
                item->setEditable(false);
                model->setItem(r, c, item);
            }
        }
        replaceModel(view, w, id, model, TableSource{});
        if (rows.size() <= 2000) view->resizeColumnsToContents();   // large tables are not measured (slow)
        return true;
    }

    if (type == "sqlite") {
        const QString file = ds.value("file").toString();
        const QString query = ds.value("query").toString();
        if (file.isEmpty()) return fail("bad_window", "data_source: file is missing");
        if (!validSelect(query)) return fail("forbidden_query", "data_source: only one SELECT statement is allowed");

        // Only a file inside the cache directory
        const QString cacheCanon = QFileInfo(cacheDir).canonicalFilePath();
        const QString candidate = QFileInfo(file).isAbsolute() ? file : QDir(cacheDir).filePath(file);
        // First a textual check (does not reveal whether outside files exist), then one that resolves symlinks
        if (cacheCanon.isEmpty() || !QDir::cleanPath(candidate).startsWith(cacheCanon + "/")) {
            return fail("forbidden_path", "the SQLite file must be in the cache directory");
        }
        const QString canon = QFileInfo(candidate).canonicalFilePath();
        if (canon.isEmpty()) return fail("not_found", "SQLite file not found: " + file);
        if (!canon.startsWith(cacheCanon + "/")) {
            return fail("forbidden_path", "the SQLite file must be in the cache directory");
        }

        static int counter = 0;
        const QString conn = QString("qonduit_%1_%2").arg(++counter).arg(id);
        auto* model = new QSqlQueryModel(view);
        {
            QSqlDatabase db = QSqlDatabase::addDatabase("QSQLITE", conn);
            db.setDatabaseName(canon);
            db.setConnectOptions("QSQLITE_OPEN_READONLY");
            if (!db.open()) {
                const QString msg = db.lastError().text();
                delete model;
                db = QSqlDatabase();
                QSqlDatabase::removeDatabase(conn);
                return fail("bad_query", "SQLite does not open: " + msg);
            }
            model->setQuery(query, db);
        }
        if (model->lastError().isValid()) {
            const QString msg = model->lastError().text();
            delete model;
            QSqlDatabase::removeDatabase(conn);
            return fail("bad_query", "Query failed: " + msg);
        }
        w->connNames << conn;
        replaceModel(view, w, id, model, TableSource{file, query, conn});
        return true;
    }
    return fail("bad_window", "data_source: unknown type '" + type + "'");
}

// --- General properties ------------------------------------------------------------------------

// Size: an integer (px) or "NN%" (percent of the screen's size)
struct SizeSpec {
    int px = -1;
    double pct = -1;
    bool valid() const { return px > 0 || pct > 0; }
};

SizeSpec parseSize(const QJsonValue& v) {
    SizeSpec s;
    if (v.isDouble()) s.px = qMax(0, v.toInt());
    else if (v.isString() && v.toString().endsWith('%')) s.pct = v.toString().chopped(1).toDouble();
    return s;
}

Qt::Alignment parseAlign(const QString& a) {
    if (a == "left") return Qt::AlignLeft;
    if (a == "center") return Qt::AlignHCenter;
    if (a == "right") return Qt::AlignRight;
    return {};
}

// A named style (a look that follows the theme): a dynamic property the application's style sheet reads
void setStyleClass(QWidget* w, const QString& style) {
    w->setProperty("pkstyle", style);
    if (!qobject_cast<QLabel*>(w) && !qobject_cast<QAbstractButton*>(w) && !qobject_cast<QLineEdit*>(w)) {
        w->setAttribute(Qt::WA_StyledBackground, true);   // containers (card) draw their background
    }
    if (w->style()) {
        w->style()->unpolish(w);
        w->style()->polish(w);
    }
}

// An image whose size can be a percentage of the screen (updates when the screen's size changes)
class ImageLabel : public QLabel {
public:
    ImageLabel(const QImage& img, const SizeSpec& w, const SizeSpec& h) : img_(img), w_(w), h_(h) { refit(); }

protected:
    void showEvent(QShowEvent* e) override {
        QLabel::showEvent(e);
        if (window() != this) window()->installEventFilter(this);
        refit();
    }
    bool eventFilter(QObject* o, QEvent* e) override {
        if (e->type() == QEvent::Resize) refit();
        return QLabel::eventFilter(o, e);
    }

private:
    int target(const SizeSpec& s, int screenSize) const {
        if (s.px > 0) return s.px;
        if (s.pct > 0) return int(screenSize * s.pct / 100.0);
        return 100000;   // unlimited
    }
    void refit() {
        const QWidget* top = window();
        const QSize screen = top && top != this ? top->size() : QSize(1280, 800);
        const QSize box(target(w_, screen.width()), target(h_, screen.height()));
        const QPixmap pm = QPixmap::fromImage(img_).scaled(box, Qt::KeepAspectRatio, Qt::SmoothTransformation);
        setPixmap(pm);
        setFixedSize(pm.size());
    }
    QImage img_;
    SizeSpec w_, h_;
};

bool fillLayout(QWidget* parent, const QString& layoutName, const QJsonArray& comps, Ctx& ctx, int depth);

QWidget* makeWidget(const QJsonObject& c, Ctx& ctx, int depth) {
    if (depth > kMaxDepth) { ctx.fail("bad_window", "components nested too deep"); return nullptr; }
    if (++ctx.count > kMaxComponents) { ctx.fail("bad_window", "too many components"); return nullptr; }

    ManagedWindow* w = ctx.w;
    const QString type = c.value("type").toString();
    const QString id = c.value("id").toString();
    QWidget* widget = nullptr;
    bool input = false;

    auto needId = [&]() {
        if (id.isEmpty()) { ctx.fail("bad_window", "component '" + type + "' has no id"); return false; }
        if (w->widgets.contains(id)) { ctx.fail("bad_window", "duplicate id: " + id); return false; }
        return true;
    };

    if (type == "label") {
        auto* l = new QLabel(c.value("text").toString());
        l->setWordWrap(true);
        const Qt::Alignment ta = parseAlign(c.value("text_align").toString());
        if (ta) l->setAlignment(ta | Qt::AlignVCenter);
        widget = l;
    } else if (type == "button") {
        if (!needId()) return nullptr;
        auto* b = new QPushButton(c.value("text").toString());
        if (c.value("default").toBool()) b->setDefault(true);
        QObject::connect(b, &QPushButton::clicked, w, [w, id] { w->emitUserAction("button_click", id); });
        widget = b;
    } else if (type == "text_input") {
        if (!needId()) return nullptr;
        auto* e = new QLineEdit(c.value("text").toString());
        e->setPlaceholderText(c.value("placeholder").toString());
        if (c.value("password").toBool()) e->setEchoMode(QLineEdit::Password);
        e->setReadOnly(c.value("read_only").toBool());
        QObject::connect(e, &QLineEdit::returnPressed, w, [w, id, e] {
            w->emitUserAction("text_submitted", id, {{"value", e->text()}});
        });
        if (c.value("notify_changes").toBool()) {
            QObject::connect(e, &QLineEdit::textChanged, w, [w, id](const QString& t) {
                w->emitUserAction("text_changed", id, {{"value", t}});
            });
        }
        widget = e;
        input = true;
    } else if (type == "text_area") {
        if (!needId()) return nullptr;
        auto* e = new QPlainTextEdit(c.value("text").toString());
        e->setPlaceholderText(c.value("placeholder").toString());
        e->setReadOnly(c.value("read_only").toBool());
        if (c.value("notify_changes").toBool()) {
            QObject::connect(e, &QPlainTextEdit::textChanged, w, [w, id, e] {
                w->emitUserAction("text_changed", id, {{"value", e->toPlainText()}});
            });
        }
        widget = e;
        input = true;
    } else if (type == "checkbox") {
        if (!needId()) return nullptr;
        auto* b = new QCheckBox(c.value("text").toString());
        b->setChecked(c.value("checked").toBool());
        QObject::connect(b, &QCheckBox::toggled, w, [w, id](bool on) { w->emitUserAction("checkbox_toggled", id, {{"value", on}}); });
        widget = b;
        input = true;
    } else if (type == "combo_box") {
        if (!needId()) return nullptr;
        auto* b = new QComboBox;
        for (const auto& item : c.value("items").toArray()) b->addItem(item.toString());
        const QJsonValue sel = c.value("selected");
        if (sel.isDouble()) b->setCurrentIndex(sel.toInt());
        else if (sel.isString()) b->setCurrentIndex(qMax(0, b->findText(sel.toString())));
        QObject::connect(b, &QComboBox::currentIndexChanged, w, [w, id, b](int index) {
            w->emitUserAction("selection_changed", id, {{"value", b->currentText()}, {"index", index}});
        });
        widget = b;
        input = true;
    } else if (type == "table_view") {
        if (!needId()) return nullptr;
        auto* t = new QTableView;
        t->setSelectionBehavior(QAbstractItemView::SelectRows);
        t->setSelectionMode(QAbstractItemView::SingleSelection);
        t->setEditTriggers(QAbstractItemView::NoEditTriggers);
        t->setAlternatingRowColors(true);
        t->horizontalHeader()->setStretchLastSection(true);
        t->verticalHeader()->setDefaultSectionSize(24);
        const QJsonObject ds = c.value("data_source").toObject();
        if (!ds.isEmpty() && !attachSource(t, w, id, ds, ctx.cacheDir, ctx.code, ctx.error)) {
            delete t;
            return nullptr;
        }
        if (ds.isEmpty()) wireTable(t, w, id);
        widget = t;
    } else if (type == "vbox" || type == "hbox") {
        auto* box = new QWidget;
        if (!fillLayout(box, type, c.value("components").toArray(), ctx, depth + 1)) { delete box; return nullptr; }
        if (c.contains("spacing")) static_cast<QBoxLayout*>(box->layout())->setSpacing(c.value("spacing").toInt());
        const QJsonArray mg = c.value("margins").toArray();
        if (mg.size() == 4) box->layout()->setContentsMargins(mg[0].toInt(), mg[1].toInt(), mg[2].toInt(), mg[3].toInt());
        else box->layout()->setContentsMargins(0, 0, 0, 0);
        widget = box;
    } else if (type == "group") {
        auto* box = new QGroupBox(c.value("title").toString());
        if (!fillLayout(box, c.value("layout").toString("vbox"), c.value("components").toArray(), ctx, depth + 1)) {
            delete box;
            return nullptr;
        }
        widget = box;
    } else if (type == "clock") {
        // A clock or date text that updates itself; format = a Qt format string
        auto* l = new QLabel;
        const QString fmt = c.value("format").toString(Strings::instance().text("clock.time_format"));
        auto update = [l, fmt] {
            const QString t = QLocale(Strings::instance().text("locale")).toString(QDateTime::currentDateTime(), fmt);
            if (l->text() != t) l->setText(t);
        };
        auto* timer = new QTimer(l);
        QObject::connect(timer, &QTimer::timeout, l, update);
        timer->start(1000);
        update();
        const Qt::Alignment ta = parseAlign(c.value("text_align").toString());
        l->setAlignment((ta ? ta : Qt::AlignHCenter) | Qt::AlignVCenter);
        widget = l;
    } else if (type == "qml") {
        // A QML component (protocol chapter 13): `source` is the QML text, `data` the initial values (an object); the events come as qml_event
        if (!needId()) return nullptr;
        if (!c.value("source").isString()) { ctx.fail("bad_qml", "source: the QML text is missing"); return nullptr; }
        if (c.contains("data") && !c.value("data").isObject()) { ctx.fail("bad_qml", "data: must be an object"); return nullptr; }
        auto* q = new QmlView(w, id, c.value("data").toObject().toVariantMap());
        QString err;
        if (!q->load(c.value("source").toString(), &err)) {
            delete q;
            ctx.fail("bad_qml", err);
            return nullptr;
        }
        if (c.contains("background")) {
            const QColor bg(c.value("background").toString());
            if (bg.isValid()) {
                q->setClearColor(bg);
                if (bg.alpha() < 255) q->setAttribute(Qt::WA_TranslucentBackground);   // a transparent background: the window's or view's background shows through
            }
        }
        widget = q;
    } else if (type == "image") {
        const QImage img = Theme::instance().loadImage(c.value("file").toString());
        if (img.isNull()) {
            ctx.fail("bad_window", "image not found: " + c.value("file").toString());
            return nullptr;
        }
        widget = new ImageLabel(img, parseSize(c.value("width")), parseSize(c.value("height")));
    } else {
        ctx.fail("bad_window", "unknown component type '" + type + "'");
        return nullptr;
    }

    if (!id.isEmpty() && !w->widgets.contains(id)) w->widgets.insert(id, widget);
    if (input) w->inputIds << id;
    if (c.contains("enabled")) widget->setEnabled(c.value("enabled").toBool(true));
    if (c.contains("visible")) widget->setVisible(c.value("visible").toBool(true));
    if (c.contains("tooltip")) widget->setToolTip(c.value("tooltip").toString());
    if (c.contains("style")) setStyleClass(widget, c.value("style").toString());
    if (type != "image") {   // ImageLabel decides the image's size itself
        if (const SizeSpec ws = parseSize(c.value("width")); ws.px > 0) widget->setFixedWidth(ws.px);
        if (const SizeSpec hs = parseSize(c.value("height")); hs.px > 0) widget->setFixedHeight(hs.px);
    }
    if (c.contains("min_height")) widget->setMinimumHeight(c.value("min_height").toInt());
    if (c.value("autofocus").toBool() && !id.isEmpty()) w->autofocus = id;
    return widget;
}

bool fillLayout(QWidget* parent, const QString& layoutName, const QJsonArray& comps, Ctx& ctx, int depth) {
    QBoxLayout* lay = layoutName == "hbox" ? static_cast<QBoxLayout*>(new QHBoxLayout(parent))
                                           : static_cast<QBoxLayout*>(new QVBoxLayout(parent));
    for (const QJsonValue& v : comps) {
        if (!v.isObject()) return ctx.fail("bad_window", "a component must be an object");
        const QJsonObject c = v.toObject();
        if (c.value("type").toString() == "spacer") {
            if (c.contains("size")) lay->addSpacing(qBound(0, c.value("size").toInt(), 2000));   // a fixed gap
            else lay->addStretch(c.value("stretch").toInt(1));
            continue;
        }
        QWidget* child = makeWidget(c, ctx, depth);
        if (!child) return false;
        lay->addWidget(child, c.value("stretch").toInt(c.value("type").toString() == "qml" ? 1 : 0), parseAlign(c.value("align").toString()));
    }
    return true;
}

}  // namespace

// --- ManagedWindow -----------------------------------------------------------------------------

ManagedWindow::ManagedWindow(ClientConnection* client, const QString& windowId)
    : client_(client), windowId_(windowId) {}

ManagedWindow::~ManagedWindow() {
    // The models were already destroyed with the window; now the database connections can be closed
    for (const QString& name : std::as_const(connNames)) QSqlDatabase::removeDatabase(name);
}

QJsonObject ManagedWindow::formState() const {
    QJsonObject state;
    for (const QString& id : inputIds) {
        QWidget* w = widgets.value(id);
        if (!w) continue;
        if (auto* e = qobject_cast<QLineEdit*>(w)) state.insert(id, e->text());
        else if (auto* a = qobject_cast<QPlainTextEdit*>(w)) state.insert(id, a->toPlainText());
        else if (auto* c = qobject_cast<QCheckBox*>(w)) state.insert(id, c->isChecked());
        else if (auto* b = qobject_cast<QComboBox*>(w)) state.insert(id, b->currentText());
    }
    return state;
}

void ManagedWindow::emitUserAction(const QString& actionType, const QString& targetId, const QJsonObject& extra) {
    QJsonObject msg{{"event", "user_action"}, {"action_type", actionType}, {"window_id", windowId_},
                    {"target_id", targetId}, {"form_state", formState()}};
    for (auto it = extra.begin(); it != extra.end(); ++it) msg.insert(it.key(), it.value());
    client_->send(msg);
}

// --- UiBuilder ---------------------------------------------------------------------------------

QWidget* UiBuilder::build(const QJsonObject& spec, ManagedWindow* w, const QString& cacheDir, QString* code, QString* error) {
    Ctx ctx{w, cacheDir, 0, code, error};
    auto* root = new QWidget;
    if (!fillLayout(root, spec.value("layout").toString("vbox"), spec.value("components").toArray(), ctx, 1)) {
        delete root;
        if (code->isEmpty()) *code = "bad_window";
        return nullptr;
    }
    return root;
}

bool UiBuilder::setProperty(ManagedWindow* w, const QString& id, const QString& prop, const QJsonValue& value,
                            QString* code, QString* error) {
    QWidget* widget = w->widgets.value(id);
    if (!widget) { *code = "not_found"; *error = "component not found: " + id; return false; }
    auto bad = [&]() { *code = "bad_property"; *error = "property '" + prop + "' cannot be set on component " + id; return false; };

    if (prop == "enabled") { widget->setEnabled(value.toBool()); return true; }
    if (prop == "visible") { widget->setVisible(value.toBool()); return true; }
    if (prop == "tooltip") { widget->setToolTip(value.toString()); return true; }
    if (prop == "style") { setStyleClass(widget, value.toString()); return true; }
    if (prop == "focus") { if (value.toBool()) widget->setFocus(); return true; }

    if (auto* q = qobject_cast<QmlView*>(widget)) {   // QML: data, data.<avain>, source
        error->clear();
        const bool ok = q->setProperty(prop, value, error);
        if (!ok) *code = prop == "data" || prop == "source" || prop.startsWith("data.") ? "bad_qml" : "bad_property";
        return ok;
    }
    const QSignalBlocker block(widget);   // a programmatic change does not trigger events for the module
    if (prop == "text") {
        if (auto* l = qobject_cast<QLabel*>(widget)) l->setText(value.toString());
        else if (auto* b = qobject_cast<QAbstractButton*>(widget)) b->setText(value.toString());
        else if (auto* e = qobject_cast<QLineEdit*>(widget)) e->setText(value.toString());
        else if (auto* a = qobject_cast<QPlainTextEdit*>(widget)) a->setPlainText(value.toString());
        else return bad();
        return true;
    }
    if (prop == "placeholder") {
        if (auto* e = qobject_cast<QLineEdit*>(widget)) e->setPlaceholderText(value.toString());
        else if (auto* a = qobject_cast<QPlainTextEdit*>(widget)) a->setPlaceholderText(value.toString());
        else return bad();
        return true;
    }
    if (prop == "checked") {
        if (auto* c = qobject_cast<QCheckBox*>(widget)) { c->setChecked(value.toBool()); return true; }
        return bad();
    }
    if (prop == "items") {
        if (auto* b = qobject_cast<QComboBox*>(widget)) {
            b->clear();
            for (const auto& item : value.toArray()) b->addItem(item.toString());
            return true;
        }
        return bad();
    }
    if (prop == "selected") {
        if (auto* b = qobject_cast<QComboBox*>(widget)) {
            if (value.isDouble()) b->setCurrentIndex(value.toInt());
            else b->setCurrentIndex(qMax(0, b->findText(value.toString())));
            return true;
        }
        return bad();
    }
    return bad();
}

bool UiBuilder::setTable(ManagedWindow* w, const QString& id, const QJsonObject& ds, const QString& cacheDir,
                         QString* code, QString* error) {
    auto* view = qobject_cast<QTableView*>(w->widgets.value(id));
    if (!view) { *code = "not_found"; *error = "table not found: " + id; return false; }
    return attachSource(view, w, id, ds, cacheDir, code, error);
}

bool UiBuilder::refreshTable(ManagedWindow* w, const QString& id, QString* code, QString* error) {
    auto* view = qobject_cast<QTableView*>(w->widgets.value(id));
    if (!view) { *code = "not_found"; *error = "table not found: " + id; return false; }
    const TableSource src = w->tables.value(id);
    auto* model = qobject_cast<QSqlQueryModel*>(view->model());
    if (src.connection.isEmpty() || !model) return true;   // an inline table has nothing to refresh
    // The old query is released first: otherwise the new query would stay under the old one's read lock (in WAL mode the old snapshot)
    model->clear();
    model->setQuery(src.query, QSqlDatabase::database(src.connection));
    if (model->lastError().isValid()) { *code = "bad_query"; *error = model->lastError().text(); return false; }
    return true;
}
