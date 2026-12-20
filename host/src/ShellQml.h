#pragma once

#include <QHash>
#include <QJsonValue>
#include <QList>
#include <QObject>
#include <QPointer>
#include <QString>
#include <QStringList>
#include <QVariantMap>

class QmlView;

/// The QMLs of the host's own views sent by modules (`set_shell_qml`, protocol 13.6): the taskbar, menus, the window frame, the icon pane and dialogs.
/// One layer per module (like the theme and the string pack): the QML of the module that set the newest source is in effect, and when it goes away, the previous one comes back; `data`
/// is merged from the lowest to the highest. When a target has no source, the host uses its own fallback. QML errors are passed to the module that set the source.
class ShellQml : public QObject {
    Q_OBJECT
public:
    static ShellQml& instance();
    static const QStringList& targets();

    /// Sets the target's QML and/or data in the module's layer. Returns the error's text or empty.
    QString set(QObject* owner, const QString& target, const QJsonValue& source, const QJsonValue& data);
    /// A module went away: its layers are removed.
    void remove(QObject* owner);

    /// The module that set the target's QML in effect (null if the target has no source).
    QObject* owner(const QString& target) const { return sourceOwner(target); }
    QString source(const QString& target) const;
    QVariantMap data(const QString& target) const;
    bool has(const QString& target) const { return !source(target).isEmpty(); }

    /// A run-time or load error from a view: to the module that set the source (`shell_qml_error`), at most 20 times per target.
    void reportError(const QString& target, const QString& message);
    /// Attaches the view's errors to the target.
    void watch(QmlView* view, const QString& target);

signals:
    /// The target's source or data in effect changed.
    void changed(const QString& target);

private:
    struct Layer {
        QPointer<QObject> owner;
        QString source;
        QVariantMap data;
    };
    QObject* sourceOwner(const QString& target) const;

    QHash<QString, QList<Layer>> layers_;
    QHash<QString, int> errorCounts_;
};
