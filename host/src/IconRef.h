#pragma once

#include <QImage>
#include <QString>

/// Icon references for the module's icons and menus (protocol 7.14): `theme:<name>` = an icon from the user's icon theme (a freedesktop name, e.g. `text-x-generic`)
/// and `path:/absolute/path` = an image file (PNG, JPEG, SVG etc.; scaled down). Other names are the module's own (`define_icon`) or files in the spec/icons folder.
namespace IconRef {

bool isRef(const QString& icon);
/// A valid reference (form and length); does not check that the icon exists.
bool valid(const QString& icon);
/// Loads the image at the given maximum size (in pixels); an empty image if it is not found or the file is too large.
QImage load(const QString& ref, int px);
/// The image as a PNG data URL (for QML), cached.
QString dataUrl(const QString& ref, int px);
/// Chooses the icon theme: QONDUIT_ICON_THEME, otherwise GTK's setting (~/.config/gtk-3.0/settings.ini), otherwise the first installed one (Yaru, Adwaita, hicolor).
void initTheme();

}  // namespace IconRef
