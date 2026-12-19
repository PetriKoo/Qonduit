cmake_minimum_required(VERSION 3.21)
# Versio luetaan Qonduitin VERSION-tiedostosta (qonduit/VERSION)
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/../VERSION" QONDUIT_VERSION)
string(STRIP "${QONDUIT_VERSION}" QONDUIT_VERSION)
project(qonduit VERSION ${QONDUIT_VERSION} LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 REQUIRED COMPONENTS Core Gui Widgets Network Sql Qml Quick QuickWidgets DBus)
find_package(PkgConfig REQUIRED)
pkg_check_modules(XCB REQUIRED IMPORTED_TARGET xcb)   # X11-ikkunanhallinta (WindowManager)

add_executable(qonduit-host
    src/main.cpp
    src/Shell.cpp
    src/ShellTaskMenu.cpp
    src/ShellInternal.h
    src/Desktop.cpp
    src/Splash.cpp
    src/TaskBar.cpp
    src/TaskBarTray.cpp
    src/TaskBarStartMenu.cpp
    src/Shell.h
    src/Server.cpp
    src/ServerInternal.h
    src/ServerWindows.cpp
    src/ServerDebug.cpp
    src/ServerDebugQml.cpp
    src/ServerDebugPane.cpp
    src/Server.h
    src/UiBuilder.cpp
    src/UiBuilder.h
    src/ObjectDesktop.cpp
    src/ObjectDesktopInternal.h
    src/ObjectDesktopMenus.cpp
    src/ObjectDesktopOverlays.cpp
    src/ObjectDesktopIcons.cpp
    src/Scene.cpp
    src/ObjectDesktop.h
    src/ItemPane.cpp
    src/ItemPaneInternal.h
    src/ItemPaneQml.cpp
    src/ItemPaneRename.cpp
    src/ContainerView.cpp
    src/ItemPane.h
    src/Screens.cpp
    src/Screens.h
    src/Theme.cpp
    src/Theme.h
    src/Menus.cpp
    src/Menus.h
    src/ShellQml.cpp
    src/ShellQml.h
    src/TrayHost.cpp
    src/TrayHost.h
    src/FrameWindow.cpp
    src/FrameWindow.h
    src/WindowFrame.cpp
    src/WindowFrame.h
    src/WindowManager.cpp
    src/WindowManagerApi.cpp
    src/WindowManagerHints.cpp
    src/WindowManagerInternal.h
    src/WindowManagerKeys.cpp
    src/WindowManagerTray.cpp
    src/WindowManagerWorkspaces.cpp
    src/WindowManager.h
    src/QmlDialog.cpp
    src/QmlDialog.h
    src/IconRef.cpp
    src/WmTrace.cpp
    src/PopupGuard.cpp
    src/IconRef.h
    src/QmlView.cpp
    src/QmlView.h
)
target_link_libraries(qonduit-host PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Network Qt6::Sql Qt6::Qml Qt6::Quick Qt6::QuickWidgets Qt6::DBus PkgConfig::XCB)
target_compile_options(qonduit-host PRIVATE -Wall -Wextra)
target_compile_definitions(qonduit-host PRIVATE QONDUIT_VERSION="${PROJECT_VERSION}")

# pkprobe: X11-koeohjelma ikkunanhallinnan vianetsintään (kirjaa ohjelman puolen keskustelun; ks. qonduit/host/tools/pkprobe.cpp)
add_executable(pkprobe tools/pkprobe.cpp)
target_link_libraries(pkprobe PRIVATE PkgConfig::XCB)
