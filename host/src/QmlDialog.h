#pragma once

#include <QDialog>
#include <QPointer>
#include <QVariantMap>

class QmlView;

/// The host's own message or question window as the module's QML (target dialog; spec/qml/dialog.qml): a frameless, non-modal window that answers with the event `answer {button, value}`.
/// Used in the host's `message_box` and `prompt` commands; without the QML QMessageBox and QInputDialog are used.
class QmlDialog : public QDialog {
    Q_OBJECT
public:
    /// Creates the window (without showing it); null if there is no target QML or it does not load.
    static QmlDialog* create(const QString& target, const QVariantMap& data, const QSize& size, QWidget* parent);
    /// The last created (testing).
    static QmlView* lastView();

    QmlView* view() const { return view_; }
    bool answeredAlready() const { return answered_; }
    /// Answers programmatically (test commands): closes the window.
    void answer(const QString& button, const QString& value);
    const QString& cancelId() const { return cancelId_; }

signals:
    /// The user answered (button, the field's text).
    void answered(const QString& button, const QString& value);

protected:
    void showEvent(QShowEvent* e) override;

private:
    explicit QmlDialog(QWidget* parent);
    QmlView* view_ = nullptr;
    bool answered_ = false;
    QString cancelId_;
};
