#pragma once

#include <QJsonArray>
#include <QJsonValue>
#include <QList>
#include <QString>
#include <functional>

class QMenu;

/// Yksi valikon kohta (spec/host-protocol.md luku 10). Valikot määrittelee moduuli; isäntä piirtää ne.
struct MenuEntry {
    enum class Kind { Item, Separator, Header, Submenu };

    Kind kind = Kind::Item;
    QString id;       // tapahtuman tunniste moduulille
    QString label;
    QString action;   // sisäänrakennettu toiminto (nyt vain "shutdown"), tai tyhjä
    bool enabled = true;
    QList<MenuEntry> children;   // alivalikko
    // icon ja shortcut vain isännän itse rakentamissa valikoissa (ilmoitusalueen dbusmenu); moduulin valikoissa tyhjiä
    QString icon;       // kuva data-URLina
    QString shortcut;   // pikanäppäimen teksti, esim. "Ctrl+Q"
    QString check;      // "", "check" tai "radio" (moduulin valikossa kenttä `check`, 2.14)
    bool checked = false;
};

namespace Menus {

/// Lukee valikon JSONista ja validoi sen. Virheessä palautetaan tyhjä lista ja `error` kertoo syyn.
QList<MenuEntry> parse(const QJsonValue& value, QString* error);

/// Valikko JSONina (testaus).
QJsonArray toJson(const QList<MenuEntry>& entries);

/// Etsii kohdan tunnisteella (syvyyshaku; vain valittavat kohdat).
const MenuEntry* find(const QList<MenuEntry>& entries, const QString& id);

/// Rakentaa Qt-valikon; valitun kohdan kopio annetaan `onTriggered`-funktiolle.
void populate(QMenu* menu, const QList<MenuEntry>& entries, const std::function<void(const MenuEntry&)>& onTriggered);

}  // namespace Menus
