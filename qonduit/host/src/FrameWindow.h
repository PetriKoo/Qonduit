#pragma once

#include <QList>
#include <QPointer>
#include <QWidget>

class Desktop;
class FrameRegistry;

/// Ikkunan kehys: oma ylätason X-ikkuna (ei MDI-alikkuna), jotta koostaja (picom) näkee jokaisen ikkunan erikseen (varjot, pyöristys, häivytys).
/// Ikkuna ohittaa ikkunanhallinnan (X11BypassWindowManagerHint; Qonduit on itse ikkunanhallinta) ja pinotaan raise()-kutsulla.
///
/// Sijainti (`pos`, `x`, `y`, `geometry`, `move`, `setGeometry`) on työpöydän viewportin koordinaateissa kuten MDI-alikkunalla, jotta
/// ikkunanhallinnan ja kehyksen koodi pysyy ennallaan; näytön koordinaatit saa funktioista QWidget::pos() jne.
class FrameWindow : public QWidget {
    Q_OBJECT
public:
    explicit FrameWindow(FrameRegistry* registry);

    /// Kehyksen sisältö (WindowFrame tai sisältö sellaisenaan).
    void setContent(QWidget* content);
    QWidget* widget() const { return content_; }

    // --- viewportin koordinaatit ---
    QPoint pos() const { return QWidget::pos() - origin(); }
    int x() const { return pos().x(); }
    int y() const { return pos().y(); }
    QRect geometry() const { return QRect(pos(), size()); }
    void move(const QPoint& p) { QWidget::move(p + origin()); }
    void move(int x, int y) { move(QPoint(x, y)); }
    void setGeometry(const QRect& r) { QWidget::setGeometry(QRect(r.topLeft() + origin(), r.size())); }
    void setGeometry(int x, int y, int w, int h) { setGeometry(QRect(x, y, w, h)); }

    /// Ikkunan otsikko on kehyksen oma (tehtäväpalkki, otsikkopalkki); X-ikkunan nimi pysyy kiinteänä, jotta työkalut (xdotool, wmctrl)
    /// eivät sekoita kehystä ja ohjelman omaa ikkunaa.
    QString windowTitle() const { return title_; }
    void setWindowTitle(const QString& title);

    // --- tila ---
    bool isMinimized() const { return minimized_; }
    bool isMaximized() const { return false; }   // suurennus on kehyksen oma (zoomSub, pk_zoomed), ei X-tila
    void showMinimized();
    void showNormal();
    /// Ikkuna on tällä hetkellä aktiivinen (näppäimistökohdistus tai ohjelman ikkuna).
    bool isActiveFrame() const;

signals:
    /// Pienennys tai palautus (MDI-alikkunan signaalin vastine).
    void windowStateChanged(Qt::WindowStates oldState, Qt::WindowStates newState);

protected:
    void showEvent(QShowEvent*) override;
    void hideEvent(QHideEvent*) override;

private:
    QPoint origin() const;

    FrameRegistry* reg_;
    QWidget* content_ = nullptr;
    bool minimized_ = false;
    QString title_;
};

/// Ikkunoiden luettelo ja aktiivinen ikkuna (MDI-alueen aktivointihistorian vastine): tehtäväpalkki, ikkunanhallinta ja kehykset käyttävät tätä.
class FrameRegistry : public QObject {
    Q_OBJECT
public:
    FrameRegistry(Desktop* desktop, QObject* parent = nullptr);

    Desktop* desktop() const { return desktop_; }
    QWidget* viewport() const;
    /// Kaikki ikkunat luontijärjestyksessä.
    QList<FrameWindow*> frames() const;
    FrameWindow* active() const { return active_; }
    /// Aktivoi ikkunan ja tuo sen etualalle (null = ei aktiivista). Ohjelman (X-asiakkaan) kohdistuksen asettaa ikkunanhallinta signaalin perusteella;
    /// Qonduitin omalle ikkunalle kohdistus annetaan tässä.
    void activate(FrameWindow* frame);
    /// "Aina päällimmäisenä" (property pk_above): nostaa nämä ikkunat tavallisten ikkunoiden päälle (`top` viimeisenä = päällimmäisenä, jos se on yksi niistä).
    void raiseAbove(FrameWindow* top = nullptr);
    /// Ikkunan valikko pyydetty (otsikkopalkin oikea painike tai tehtäväpalkin painike): ikkuna ja valikon paikka (globaali).
    void requestMenu(FrameWindow* frame, const QPoint& globalPos) { emit menuRequested(frame, globalPos); }

    // FrameWindow kutsuu
    void add(FrameWindow* frame);
    void noteHidden(FrameWindow* frame);

signals:
    /// Aktiivinen ikkuna vaihtui (null = ei yhtään).
    void activated(FrameWindow* frame);
    /// Ikkunoita lisättiin tai poistui.
    void listChanged();
    /// Ikkuna nostettiin etualalle (tehtäväpalkki nostetaan sen päälle).
    void raised();
    void menuRequested(FrameWindow* frame, const QPoint& globalPos);

private:
    void remove(FrameWindow* frame);
    void activateNext();

    Desktop* desktop_;
    QList<QPointer<FrameWindow>> frames_;
    QList<QPointer<FrameWindow>> mru_;   // viimeksi aktiivinen ensin
    QPointer<FrameWindow> active_;
    int nextSeq_ = 0;
};
