#pragma once
// Closing and the keyboard of a QML popup (Qt::Popup): Qt's own popup mode does not always work when the host is the window manager itself (the keys go
// to the main window and an outside click does not close the window). The guard watches the application's events: an outside mouse press closes the window (the press
// and release are swallowed, as in Qt's popup) and native keys are passed to the QML as the `host.keyPressed` signal (QQuickWindow gets no active focus in a popup). The guard goes away with the window.
#include <QObject>
#include <QPointer>

class QWidget;
class QEvent;

class PopupGuard : public QObject {
public:
    static void install(QWidget* popup);

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    explicit PopupGuard(QWidget* popup);
    bool belongsToPopup(QObject* o) const;

    QPointer<QWidget> popup_;
    bool eatRelease_ = false;
};
