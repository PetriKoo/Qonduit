#pragma once

#include <QImage>
#include <QString>

/// Kuvakeviitteet moduulin kuvakkeille ja valikoille (protokolla 7.14): `theme:<nimi>` = kuvake käyttäjän kuvaketeemasta (freedesktop-nimi, esim. `text-x-generic`)
/// ja `path:/absoluuttinen/polku` = kuvatiedosto (PNG, JPEG, SVG ym.; pienennetään). Muut nimet ovat moduulin omia (`define_icon`) tai spec/icons-kansion tiedostoja.
namespace IconRef {

bool isRef(const QString& icon);
/// Kelvollinen viite (muoto ja pituus); ei tarkista, että kuvake löytyy.
bool valid(const QString& icon);
/// Lataa kuvan annettuun enimmäiskokoon (pikseleinä); tyhjä kuva, jos sitä ei löydy tai tiedosto on liian suuri.
QImage load(const QString& ref, int px);
/// Kuva PNG-data-URLina (QML:lle), välimuistissa.
QString dataUrl(const QString& ref, int px);
/// Valitsee kuvaketeeman: QONDUIT_ICON_THEME, muuten GTK:n asetus (~/.config/gtk-3.0/settings.ini), muuten ensimmäinen asennetuista (Yaru, Adwaita, hicolor).
void initTheme();

}  // namespace IconRef
