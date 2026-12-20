#include "ServerInternal.h"

void ClientConnection::debugQml(DebugCtx& cx) {
    ClientConnection* tc = cx.tc;
    ObjectDesktop* od = cx.od;
    const QString& action = cx.action;
    const QJsonObject& m = cx.m;
    auto keyOf = [&](const QString& id) { return cx.keyOf(id); };
    auto qmlTarget = [&](const QJsonObject& msg) { return cx.qmlTarget(msg); };
    auto targetWidget = [&]() { return cx.targetWidget(); };
    (void)tc; (void)od; (void)keyOf; (void)qmlTarget; (void)targetWidget;

    if (action == "debug_qml_type" || action == "debug_qml_key") {
        cx.handled = true;
        // The keyboard for a QML item (object, empty = the root): the item gets the focus, debug_qml_type types the text (replace, default true: selects
        // everything first) and debug_qml_key presses a key (return, enter, escape, tab, backtab, up, down, delete, backspace, ctrl+a, ctrl+z, ctrl+shift+z)
        auto* view = qmlTarget(m);
        QObject* obj = view ? view->findObject(m.value("object").toString()) : nullptr;
        if (!obj) { sendError("not_found", "QML item not found", m); return; }
        view->setFocus();
        QMetaObject::invokeMethod(obj, "forceActiveFocus");
        auto press = [view](int key, Qt::KeyboardModifiers mods, const QString& text = QString()) {
            QKeyEvent down(QEvent::KeyPress, key, mods, text);
            QApplication::sendEvent(view, &down);
            QKeyEvent up(QEvent::KeyRelease, key, mods, text);
            QApplication::sendEvent(view, &up);
        };
        if (action == "debug_qml_type") {
            if (m.value("replace").toBool(true)) press(Qt::Key_A, Qt::ControlModifier);
            for (const QChar ch : m.value("text").toString()) press(ch.isLetterOrNumber() ? ch.toUpper().unicode() : int(ch.unicode()), Qt::NoModifier, QString(ch));
            if (m.value("text").toString().isEmpty() && m.value("replace").toBool(true)) press(Qt::Key_Delete, Qt::NoModifier);   // empty text = clear the selection
        } else {
            static const QHash<QString, QPair<int, Qt::KeyboardModifiers>> keys{
                {"return", {Qt::Key_Return, {}}}, {"enter", {Qt::Key_Enter, {}}}, {"escape", {Qt::Key_Escape, {}}}, {"tab", {Qt::Key_Tab, {}}},
                {"backtab", {Qt::Key_Backtab, Qt::ShiftModifier}}, {"up", {Qt::Key_Up, {}}}, {"down", {Qt::Key_Down, {}}},
                {"left", {Qt::Key_Left, {}}}, {"right", {Qt::Key_Right, {}}}, {"space", {Qt::Key_Space, {}}}, {"menu", {Qt::Key_Menu, {}}},
                {"shift+f10", {Qt::Key_F10, Qt::ShiftModifier}}, {"delete", {Qt::Key_Delete, {}}},
                {"backspace", {Qt::Key_Backspace, {}}}, {"ctrl+a", {Qt::Key_A, Qt::ControlModifier}}, {"ctrl+z", {Qt::Key_Z, Qt::ControlModifier}},
                {"ctrl+shift+z", {Qt::Key_Z, Qt::ControlModifier | Qt::ShiftModifier}}};
            const auto k = keys.value(m.value("key").toString().toLower(), {0, {}});
            if (!k.first) { sendError("bad_request", "unknown key", m); return; }
            press(k.first, k.second);
        }
    } else if (action == "debug_qml" || action == "debug_qml_click" || action == "debug_qml_set" || action == "debug_qml_invoke") {
        cx.handled = true;
        // Inspecting and controlling a QML component: `object` = objectName (empty = the root). debug_qml reads the property `property`,
        // debug_qml_set sets it (`value`), debug_qml_invoke calls the method `method` (e.g. click; a disabled item is skipped),
        // debug_qml_click clicks at (x, y)
        auto* view = qmlTarget(m);
        if (!view) { sendError("not_found", "QML component not found", m); return; }
        QObject* obj = view->findObject(m.value("object").toString());
        if (action == "debug_qml_click") {
            const QPointF pos(m.value("x").toInt(), m.value("y").toInt());
            QMouseEvent press(QEvent::MouseButtonPress, pos, view->mapToGlobal(pos.toPoint()), Qt::LeftButton, Qt::LeftButton, Qt::NoModifier);
            QApplication::sendEvent(view, &press);
            QMouseEvent release(QEvent::MouseButtonRelease, pos, view->mapToGlobal(pos.toPoint()), Qt::LeftButton, Qt::NoButton, Qt::NoModifier);
            QApplication::sendEvent(view, &release);
        } else if (!obj) {
            sendError("not_found", "QML item not found: " + m.value("object").toString(), m);
        } else if (action == "debug_qml_set") {
            obj->setProperty(m.value("property").toString().toUtf8().constData(), m.value("value").toVariant());
        } else if (action == "debug_qml_invoke") {
            const QVariant enabled = obj->property("enabled");
            if (!enabled.isValid() || enabled.toBool()) {
                const QJsonArray args = m.value("args").toArray();   // optional arguments (at most 2) for the QML function
                const QByteArray method = m.value("method").toString().toUtf8();
                if (args.size() >= 2) QMetaObject::invokeMethod(obj, method.constData(), Q_ARG(QVariant, args[0].toVariant()), Q_ARG(QVariant, args[1].toVariant()));
                else if (args.size() == 1) QMetaObject::invokeMethod(obj, method.constData(), Q_ARG(QVariant, args[0].toVariant()));
                else QMetaObject::invokeMethod(obj, method.constData());
            }
        } else {
            send({{"event", "debug_qml"}, {"status", int(view->status())}, {"width", view->width()}, {"height", view->height()}, {"widget_visible", !view->isHidden()},
                  {"value", QJsonValue::fromVariant(obj->property(m.value("property").toString().toUtf8().constData()))}});
        }
    }
}
