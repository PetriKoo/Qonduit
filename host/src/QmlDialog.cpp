#include "QmlDialog.h"

#include "QmlView.h"
#include "Shell.h"
#include "ShellQml.h"

#include <QJsonObject>
#include <QTimer>
#include <QVBoxLayout>

namespace {
QPointer<QmlView> g_last;
}

QmlDialog::QmlDialog(QWidget* parent) : QDialog(parent, Qt::Dialog | Qt::FramelessWindowHint) {
    setAttribute(Qt::WA_DeleteOnClose);
    setObjectName("hostDialog");
}

QmlDialog* QmlDialog::create(const QString& target, const QVariantMap& data, const QSize& size, QWidget* parent) {
    ShellQml& store = ShellQml::instance();
    const QString src = store.source(target);
    if (src.isEmpty()) return nullptr;
    QVariantMap initial = store.data(target);
    for (auto it = data.begin(); it != data.end(); ++it) initial.insert(it.key(), it.value());
    auto* dlg = new QmlDialog(parent);
    dlg->cancelId_ = initial.value("cancelId").toString();
    dlg->view_ = new QmlView(nullptr, target, initial);
    store.watch(dlg->view_, target);
    QString err;
    if (!dlg->view_->load(src, &err)) {
        store.reportError(target, err);
        delete dlg;
        return nullptr;
    }
    auto* lay = new QVBoxLayout(dlg);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->addWidget(dlg->view_);
    dlg->setFixedSize(size);
    connect(dlg->view_, &QmlView::qmlEvent, dlg, [dlg](const QString& name, const QJsonValue& value) {
        if (name != "answer") return;
        const QJsonObject o = value.toObject();
        dlg->answer(o.value("button").toString(), o.value("value").toString());
    });
    g_last = dlg->view_;
    return dlg;
}

QmlView* QmlDialog::lastView() { return g_last; }

void QmlDialog::answer(const QString& button, const QString& value) {
    if (answered_) return;
    answered_ = true;
    emit answered(button, value);
    close();
}

void QmlDialog::showEvent(QShowEvent* e) {
    QDialog::showEvent(e);
    move(Shell::dialogCenter(parentWidget()) - rect().center());   // in the middle of the primary display's work area
    view_->setFocus();
    QTimer::singleShot(0, this, [this] { view_->setFocus(); });
}
