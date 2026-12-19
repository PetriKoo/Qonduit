#pragma once

#include <QColor>
#include <QHash>
#include <QImage>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QString>
#include <QStringList>

/// Teema: värit, mitat, ajat, fontti ja taustakuva (spec/host-protocol.md luku 9). Oletusarvot ovat sisäänrakennettuja,
/// jotta isäntä toimii ilman moduulia; moduulit ohittavat ne kerroksittain (`set_theme`). Kun moduuli päättyy, sen
/// muutokset perutaan. Käyttöliittymä lukee arvot täältä ja päivittyy `changed`-signaalista.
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
        QString file;                // kuvan nimi (type = image)
        QString mode = "fill";       // fill | fit | center | tile
    };

    static Theme& instance();

    QColor color(const QString& key) const { return data_.colors.value(key); }
    /// Väri QSS-muodossa: rgba(r,g,b,a), a = 0..255.
    QString css(const QString& key) const;
    int metric(const QString& key) const { return data_.metrics.value(key); }
    int timing(const QString& key) const { return data_.timing.value(key); }
    bool flag(const QString& key) const { return data_.flags.value(key); }
    const QString& fontFamily() const { return data_.fontFamily; }
    int fontSize() const { return data_.fontSize; }
    const Wallpaper& wallpaper() const { return data_.wallpaper; }

    /// Wallpaper-kuva (type = image), tai tyhjä kuva, jos tiedostoa ei löydy.
    QImage wallpaperImage() const;
    /// Hakukansiot taustakuville (spec/wallpapers, välimuistikansio/wallpapers).
    void setAssetDirs(const QStringList& dirs) { assetDirs_ = dirs; }

    /// Hakukansiot `image`-komponentin kuville (spec/, spec/images, välimuistikansio/images).
    void setImageDirs(const QStringList& dirs) { imageDirs_ = dirs; }
    /// Kuva nimellä (vain tiedostonimi) hakukansioista, tai tyhjä kuva.
    QImage loadImage(const QString& name) const;

    /// Korvaa mallin @avain@-paikanvaraajat: väri -> rgba(...), mitta -> "<n>px".
    QString style(QString tmpl) const;

    /// Lisää/päivittää omistajan kerroksen. Virheellinen arvo hylkää koko viestin (false, `error`); tuntemattomat avaimet
    /// ohitetaan ja palautetaan `unknown`-listassa.
    bool setLayer(const void* owner, const QJsonObject& theme, QString* error, QStringList* unknown);
    void removeLayer(const void* owner);

    /// Voimassa oleva teema JSONina (testaus ja spec/theme.xml-vertailu).
    QJsonObject dump() const;
    /// Sisäänrakennetut oletukset JSONina.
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

/// Isännän käyttöliittymätekstit (kielipaketti): avain -> teksti, {nimi}-paikanvaraajilla. Oletukset ovat sisäänrakennettuja;
/// moduulit ohittavat ne kerroksittain (`set_strings`).
class Strings : public QObject {
    Q_OBJECT
public:
    static Strings& instance();

    QString text(const QString& key) const { return effective_.value(key); }
    /// Teksti, jossa {nimi} on korvattu annetuilla arvoilla.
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

/// Lyhennys: käyttöliittymäteksti avaimella.
inline QString uiText(const char* key) { return Strings::instance().text(QString::fromLatin1(key)); }
inline QString uiFormat(const char* key, const QHash<QString, QString>& vars) {
    return Strings::instance().format(QString::fromLatin1(key), vars);
}
