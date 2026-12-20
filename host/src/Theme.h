#pragma once

#include <QColor>
#include <QHash>
#include <QImage>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QString>
#include <QStringList>

/// Theme: colors, dimensions, timings, font and wallpaper (protocol.md chapter 9). The defaults are built in,
/// so the host works without a module; modules override them in layers (`set_theme`). When a module ends, its
/// changes are undone. The user interface reads the values here and updates on the `changed` signal.
class Theme : public QObject {
    Q_OBJECT
public:
    struct Glow {
        double x = 0, y = 0, radius = 0;
        QColor color;
    };
    struct Wallpaper {
        QString type = "gradient";   // gradient | image
        QColor from, to;
        QList<Glow> glows;
        QString file;                // the image's name (type = image)
        QString mode = "fill";       // fill | fit | center | tile
    };

    static Theme& instance();

    QColor color(const QString& key) const { return data_.colors.value(key); }
    /// A color in QSS form: rgba(r,g,b,a), a = 0..255.
    QString css(const QString& key) const;
    int metric(const QString& key) const { return data_.metrics.value(key); }
    int timing(const QString& key) const { return data_.timing.value(key); }
    bool flag(const QString& key) const { return data_.flags.value(key); }
    const QString& fontFamily() const { return data_.fontFamily; }
    int fontSize() const { return data_.fontSize; }
    const Wallpaper& wallpaper() const { return data_.wallpaper; }

    /// The wallpaper image (type = image), or an empty image if the file is not found.
    QImage wallpaperImage() const;
    /// Search folders for wallpapers (spec/wallpapers, cache directory/wallpapers).
    void setAssetDirs(const QStringList& dirs) { assetDirs_ = dirs; }

    /// Search folders for the `image` component's images (spec/, spec/images, cache directory/images).
    void setImageDirs(const QStringList& dirs) { imageDirs_ = dirs; }
    /// An image by name (a file name only) from the search folders, or an empty image.
    QImage loadImage(const QString& name) const;

    /// Replaces a template's @key@ placeholders: a color -> rgba(...), a dimension -> "<n>px".
    QString style(QString tmpl) const;

    /// Adds/updates the owner's layer. An invalid value rejects the whole message (false, `error`); unknown keys
    /// are skipped and returned in the `unknown` list.
    bool setLayer(const void* owner, const QJsonObject& theme, QString* error, QStringList* unknown);
    void removeLayer(const void* owner);

    /// The theme in effect as JSON (testing and the spec/theme.xml comparison).
    QJsonObject dump() const;
    /// The built-in defaults as JSON.
    static QJsonObject defaultsDump();

signals:
    void changed();

private:
    struct Data {
        QHash<QString, QColor> colors;
        QHash<QString, int> metrics;
        QHash<QString, int> timing;
        QHash<QString, bool> flags;
        QString fontFamily;
        int fontSize = 0;
        Wallpaper wallpaper;
    };
    struct Layer {
        const void* owner;
        QJsonObject norm;
    };

    Theme();
    static Data defaults();
    static void apply(Data& d, const QJsonObject& norm);
    static QJsonObject toJson(const Data& d);
    void recompute();

    Data data_;
    QList<Layer> layers_;
    QStringList assetDirs_;
    QStringList imageDirs_;
    mutable QString cachedImageFile_;
    mutable QImage cachedImage_;
};

/// The host's user interface texts (string pack): key -> text, with {name} placeholders. The defaults are built in;
/// modules override them in layers (`set_strings`).
class Strings : public QObject {
    Q_OBJECT
public:
    static Strings& instance();

    QString text(const QString& key) const { return effective_.value(key); }
    /// A text where {name} is replaced with the given values.
    QString format(const QString& key, const QHash<QString, QString>& vars) const;

    bool setLayer(const void* owner, const QJsonObject& strings, QString* error, QStringList* unknown);
    void removeLayer(const void* owner);

    QJsonObject dump() const;
    static QJsonObject defaultsDump();

signals:
    void changed();

private:
    struct Layer {
        const void* owner;
        QHash<QString, QString> values;
    };

    Strings();
    void recompute();

    QHash<QString, QString> effective_;
    QList<Layer> layers_;
};

/// Shorthand: a user interface text by key.
inline QString uiText(const char* key) { return Strings::instance().text(QString::fromLatin1(key)); }
inline QString uiFormat(const char* key, const QHash<QString, QString>& vars) {
    return Strings::instance().format(QString::fromLatin1(key), vars);
}
