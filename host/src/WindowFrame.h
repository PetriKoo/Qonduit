#pragma once

#include <QList>
#include <QPointer>
#include <QRect>
#include <functional>
#include <QVariantMap>
#include <QWidget>

class QMdiArea;
class FrameWindow;
class FrameRegistry;
class QmlView;

/// Isännän näytöt (työpöydän globaalit koordinaatit): `--monitors`-valinta tai Qt:n näytöt. Yhdellä näytöllä lista on yksi suorakulmio tai tyhjä.
QList<QRect> hostMonitors();
void setHostMonitors(const QList<QRect>& monitors);

/// Näyttö nimineen (usean näytön työpöydät): `primary` on päänäyttö (tehtäväpalkki ja pääikonipaneeli).
struct MonitorInfo {
    QString name;
    QRect rect;   // globaalit koordinaatit
    bool primary = false;
};
/// Näytöt nimineen; `--monitors`-valinnalla nimet ovat M1, M2…; päänäyttö on {@link setPrimaryMonitor}in valinta, muuten Qt:n päänäyttö (tai ensimmäinen).
QList<MonitorInfo> hostMonitorInfos();
/// Valitsee päänäytön nimellä (tyhjä tai tuntematon = oletus).
void setPrimaryMonitor(const QString& name);
QString primaryMonitorName();
/// Ikkuna on suurennettu (Qt:n suurennus tai usean näytön tilassa "näytön täyttö").
bool isZoomed(FrameWindow* sub);
/// Suurentaa ikkunan tai palauttaa sen: yhdellä näytöllä Qt:n suurennus, usealla ikkuna täyttää näytön, jolla se on (palautus muistaa edellisen koon ja paikan).
void zoomSub(FrameWindow* sub, bool on, QMdiArea* desktop, bool full = false);
/// Kiinnittää ikkunan sen näytön vasempaan tai oikeaan puolikkaaseen, jolla se on (pienennetty palautetaan ja suurennus puretaan ensin).
void snapSub(FrameWindow* sub, bool left, QMdiArea* desktop);
/// Näyttö (työpöydän viewportin koordinaateissa), jolla annettu piste (viewportin koordinaatit) on; yhdellä näytöllä koko viewport.
QRect monitorAt(QMdiArea* desktop, const QPoint& viewportPoint);

/// Ikkunan (FrameWindow) kehys: otsikkopalkki on moduulin lähettämä QML (set_shell_qml, target windowframe; protokolla 13.6), reunus piirretään teeman värillä
/// (frame_active / frame_inactive). Isäntä toteuttaa vain tapahtumat: siirto, koonmuutos reunoista, pienennys, suurennus, sulku ja aktivointi.
/// Sisältö (`content`) on kehyksen sisällä; ikkuna on oma ylätason FrameWindow.
class WindowFrame : public QWidget {
    Q_OBJECT
public:
    /// Luo kehyksen sisällölle; palauttaa nullin, jos QML ei lataudu (silloin käytetään Qt:n omaa kehystä).
    static WindowFrame* create(FrameRegistry* registry, QWidget* content, const QString& qml, const QVariantMap& extra);

    /// Liittää kehyksen ikkunaan (sub on kehyksen vanhempi addSubWindow'n jälkeen).
    void attach(FrameWindow* sub);
    QmlView* titleView() const { return title_; }

    /// Koonmuutoksen lisärajoitin (WM_NORMAL_HINTS: askeleet, kuvasuhde): ulkomitta sisään, sallittu ulkomitta ulos. Tyhjä = ei lisärajoja.
    void setConstrain(std::function<QSize(const QSize&)> fn) { constrain_ = std::move(fn); }

    /// Muuttaa ikkunan kokoa `dw`×`dh` (kehyksen oma ja ohjelman WM_NORMAL_HINTS-rajat huomioiden); false, jos ikkuna on suurennettu.
    bool resizeBy(int dw, int dh);

    /// Koko ruudun tila: otsikkopalkki ja reunus piiloon (false) tai takaisin (true).
    void setChrome(bool on);

    /// Moduulin QML vaihtui: otsikkopalkki ladataan uudelleen (myös jo auki oleville ikkunoille).
    void reload(const QString& qml, const QVariantMap& extra);

    /// Teema tai otsikko muuttui: päivittää QML:n tiedot.
    void refresh();

protected:
    void resizeEvent(QResizeEvent*) override;
    void mousePressEvent(QMouseEvent*) override;
    void mouseMoveEvent(QMouseEvent*) override;
    void mouseReleaseEvent(QMouseEvent*) override;
    void leaveEvent(QEvent*) override;
    bool eventFilter(QObject* o, QEvent* e) override;

private:
    WindowFrame(FrameRegistry* registry, QWidget* content, QmlView* title, int border, int titleHeight);
    int edgesAt(const QPoint& pos) const;
    void updateCursor(int edges);
    QVariantMap data() const;

    std::function<QSize(const QSize&)> constrain_;
    FrameRegistry* reg_;
    QmlView* title_;
    QPointer<FrameWindow> sub_;
    int border_;
    int titleHeight_;
    int edges_ = 0;           // käynnissä oleva koonmuutos (Qt::Edges-bitit), 0 = ei
    QPoint pressGlobal_;
    QRect pressGeometry_;
};
