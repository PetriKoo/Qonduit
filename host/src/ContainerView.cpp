#include "ItemPaneInternal.h"

// --- The container's window ------------------------------------------------------------------------------

ContainerView::ContainerView(ObjectDesktop* desktop, const QString& containerKey, QWidget* parent)
    : QWidget(parent), desktop_(desktop), key_(containerKey) {
    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->setSpacing(0);
    lay->addWidget(new ItemPane(desktop, containerKey, /*onDark=*/false, this), 1);
    status_ = new QLabel;
    status_->setContentsMargins(8, 4, 8, 4);
    lay->addWidget(status_);
    connect(desktop->scene(), &Scene::itemChanged, this, [this](const QString& key) { if (key == key_) refreshStatus(); });
    connect(&ShellQml::instance(), &ShellQml::changed, this, [this](const QString& target) { if (target == "statusbar") applyStatusQml(); });
    connect(&Theme::instance(), &Theme::changed, this, [this] { refreshStatus(); });
    applyStatusQml();
    refreshStatus();
}

// Status bar: the module's QML (target statusbar; data text, colors, height) or a QLabel as a fallback
void ContainerView::applyStatusQml() {
    ShellQml& store = ShellQml::instance();
    const QString src = store.source("statusbar");
    auto* lay = static_cast<QVBoxLayout*>(layout());
    if (src.isEmpty()) {
        if (statusView_) { delete statusView_; statusView_ = nullptr; statusSource_.clear(); }
        refreshStatus();
        return;
    }
    if (!statusView_) {
        statusView_ = new QmlView(nullptr, "statusbar", {});
        store.watch(statusView_, "statusbar");
        lay->addWidget(statusView_);
    }
    if (statusSource_ != src) {
        QString err;
        refreshStatus();   // the state ready before loading
        if (!statusView_->load(src, &err)) {
            store.reportError("statusbar", err);
            delete statusView_;
            statusView_ = nullptr;
            refreshStatus();
            return;
        }
        statusSource_ = src;
    }
    refreshStatus();
}

void ContainerView::refreshStatus() {
    const SceneItem* item = desktop_->scene()->find(key_);
    const QString text = item ? item->status : QString();
    if (statusView_) {
        status_->hide();
        QVariantMap colors;
        for (const char* k : {"panel_bg", "panel_text", "field_border", "accent"}) colors.insert(k, Theme::instance().color(k).name(QColor::HexArgb));
        QVariantMap data = ShellQml::instance().data("statusbar");
        data.insert("text", text);
        data.insert("colors", colors);
        const int h = qBound(16, data.value("height", 26).toInt(), 80);
        statusView_->setFixedHeight(h);
        statusView_->setVisible(!text.isEmpty());
        statusView_->mergeData(data);
        return;
    }
    status_->setText(text);
    status_->setVisible(!text.isEmpty());
}
