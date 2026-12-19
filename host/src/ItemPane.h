#pragma once

#include <QHash>
#include <QPixmap>
#include <QPoint>
#include <QPointer>
#include <QRect>
#include <QSet>
#include <QStringList>
#include <QString>
#include <QVector>
#include <QWidget>

class IconWidget;
class ObjectDesktop;
class QmlView;
class QLabel;
class QLineEdit;
class QScrollBar;
class QTimer;

/// Näyttää yhden säiliön (tai työpöydän) sisällön ikoneina. Ikonit voivat olla kiinteässä paikassa
/// tai automaattisessa asettelussa. Raahaus ja pudotus: spec/host-protocol.md luku 7.4.
class ItemPane : public QWidget {
    Q_OBJECT
public:
    enum class DropState { None, Accept, Deny };

    ItemPane(ObjectDesktop* desktop, const QString& containerKey, bool onDark, QWidget* parent);

    const QString& containerKey() const { return containerKey_; }
    bool onDark() const { return onDark_; }
    ObjectDesktop* objects() const { return desktop_; }

    void setDropState(DropState state);
    // --- valinta (useita oliota: Ctrl/Shift+klikkaus, raahaus tyhjästä kohdasta, Ctrl+A) ---
    void select(const QString& key);              // vain tämä
    void toggleSelect(const QString& key);
    void clearSelection();
    void selectAll();
    void setSelection(const QStringList& keys);
    void selectInRect(const QRect& rect, bool additive);
    bool isSelected(const QString& key) const { return selection_.contains(key); }
    /// Valitut avaimet paneelin järjestyksessä.
    QStringList selection() const;
    /// Kelpaavatko kaikki valitut (ja `primary`) kohteelle.
    bool selectionAccepted(const QString& targetKey, const QString& primary) const;
    /// Pudottaa valinnan (tai vain `primary`, jos se ei kuulu valintaan) kohteeseen; `pos` on ensisijaisen olion paikka kohteessa.
    void dropSelection(const QString& primary, const QString& targetKey, const QPoint& pos, bool copy);
    void setDragActive(bool active);
    bool dragActive() const { return dragActive_; }
    void deleteSelection(const QString& fallback);
    void openSelection(const QString& fallback);
    /// Nimen muokkaus ikonin kohdalla: Enter ja kohdistuksen poistuminen vahvistavat, Esc peruu. Muokkain on moduulin QML (rename.qml) tai varalla QLineEdit; palauttaa muokkaimen (testaus).
    QWidget* beginRename(const QString& key);
    /// Testaus: nimen muokkaus QML-näkymänä (null, jos muokkain on QLineEdit tai ei ole).
    QmlView* renameView() const;
    /// Avain, jonka nimeä muokataan parhaillaan (tyhjä, jos ei mitään).
    QString renamingKey() const;
    /// Moduulin QML (target iconpane) piirtää ikonit, valinnan, valintakehyksen ja pudotuskorostuksen; ikonien widgetit ovat silloin läpinäkyvä syötekerros.
    bool qmlActive() const { return qml_ != nullptr; }
    QmlView* paneView() const { return qml_; }
    /// Ottaa QML:n käyttöön tai pois (ObjectDesktop kutsuu, kun moduuli lähettää tai poistaa sen).
    void applyQml();
    void scheduleQml();
    /// Tiedosto putoamassa ikonin päälle (korostus).
    void setFileHover(const QString& key, bool on);
    /// Näppäimistöliikkuminen: nuolet (Shift laajentaa), Home/End ja kirjoitus (valitsee nimen alun mukaan). Vierittää kohteen näkyviin.
    void moveCursor(int dx, int dy, bool extend);
    void cursorToEnd(bool last, bool extend);
    void typeSelect(const QString& text);
    /// Testaus: vierityspalkin osoitin päällä / painettu -tila (QML piirtää korostukset niiden mukaan).
    void debugScrollbar(bool hover, bool pressed);
    /// Testaus: ikonin widget.
    QWidget* debugIcon(const QString& key) const;

    /// Sisältö muuttui: asettelu lasketaan uudelleen hetken päästä (muutokset yhdistetään, joten tuhansien olioiden lisäys on nopea).
    void rebuild();

    // --- virtualisointi: vain näkyvillä olevat ikonit ovat widgettejä; paneeli vierittyy pystysuunnassa ---
    int scrollY() const { return scrollY_; }
    void scrollTo(int y);
    /// Paneelin koordinaatit (näkyvä alue) -> asettelun koordinaatit (vieritys huomioiden): pudotus- ja luontipaikat.
    QPoint toLogical(const QPoint& p) const { return p + QPoint(0, scrollY_); }
    /// Vierittää olion näkyviin ja palauttaa sen ikonin (testaus ja nimeäminen).
    QWidget* ensureVisible(const QString& key);
    int totalItems() const { return int(slots_.size()); }
    int visibleIcons() const { return int(icons_.size()); }
    int contentHeight() const { return contentHeight_; }

protected:
    void paintEvent(QPaintEvent*) override;
    void resizeEvent(QResizeEvent*) override;
    void mousePressEvent(QMouseEvent*) override;
    void wheelEvent(QWheelEvent*) override;
    void mouseMoveEvent(QMouseEvent*) override;
    void mouseReleaseEvent(QMouseEvent*) override;
    void keyPressEvent(QKeyEvent*) override;
    void contextMenuEvent(QContextMenuEvent*) override;
    void dragEnterEvent(QDragEnterEvent*) override;
    void dragMoveEvent(QDragMoveEvent*) override;
    void dragLeaveEvent(QDragLeaveEvent*) override;
    void dropEvent(QDropEvent*) override;

private:
    struct Slot {
        QString key;
        QPoint pos;   // ikonin solun vasen yläkulma asettelun koordinaateissa
    };
    void flushLayout();
    void doLayout();
    void updateScroll();
    void updateVisible();
    void showBackgroundMenu(const QPoint& globalPos, const QPoint& localPos);
    void layoutIcons();
    void applyTheme();

    ObjectDesktop* desktop_;
    QString containerKey_;
    bool onDark_;
    QSet<QString> selection_;
    bool dragActive_ = false;
    // Valintakehys (raahaus tyhjästä kohdasta)
    bool bandPressed_ = false;
    bool bandActive_ = false;
    bool bandAdditive_ = false;
    QPoint bandOrigin_;
    QRect bandRect_;
    QSet<QString> bandBase_;
    QPointer<QWidget> renameEdit_;
    QString renameKey_;
    QTimer* longPress_ = nullptr;   // pitkä painallus tyhjässä kohdassa = oikea painike
    DropState dropState_ = DropState::None;
    QHash<QString, IconWidget*> icons_;   // vain näkyvät ikonit
    QList<IconWidget*> pool_;             // kierrätettävät ikonit
    QVector<Slot> slots_;                 // kaikki oliot asetteluineen (ei widgettejä)
    QHash<QString, int> slotIndex_;
    int scrollY_ = 0;
    int contentHeight_ = 0;
    bool layoutDirty_ = true;
    QTimer* layoutTimer_ = nullptr;
    QmlView* qml_ = nullptr;
    QTimer* qmlTimer_ = nullptr;
    QString fileHoverKey_;
    QString cursorKey_, anchorKey_;   // näppäimistön kohdistus ja valinnan alku (Shift-laajennus)
    QString typeBuf_;
    qint64 typeStamp_ = 0;
    void selectRange(const QString& anchor, const QString& cursor);
    QString qmlSource_;
    int itemsNonce_ = 0;
    QString lastVisibleSig_;
    void pushQml(QmlView* target = nullptr);
    QScrollBar* bar_ = nullptr;   // PaneScrollBar
};

/// Säiliön ikkunan sisältö: ikonipaneeli ja tilarivi (esim. tilauksen yhteenveto).
class ContainerView : public QWidget {
    Q_OBJECT
public:
    ContainerView(ObjectDesktop* desktop, const QString& containerKey, QWidget* parent = nullptr);
    /// Testaus: tilarivin QML-näkymä (null, jos varavaihtoehto).
    QmlView* statusView() const { return statusView_; }

private:
    void refreshStatus();
    void applyStatusQml();
    QmlView* statusView_ = nullptr;   // moduulin tilarivi-QML (target statusbar); QLabel varalla
    QString statusSource_;

    ObjectDesktop* desktop_;
    QString key_;
    QLabel* status_;
};
