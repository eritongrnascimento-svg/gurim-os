function publish() {
    const windows = workspace.windowList().filter(window => window.normalWindow)
        .map(window => ({
            pid: window.pid,
            app: String(window.resourceClass),
            fullscreen: window.fullScreen,
            focused: window === workspace.activeWindow
        }));
    callDBus("io.progamer.Native", "/Session", "io.progamer.Native",
             "UpdateWindows", JSON.stringify(windows));
}

function observe(window) {
    window.fullScreenChanged.connect(publish);
    publish();
}

workspace.windowList().forEach(window => window.fullScreenChanged.connect(publish));
workspace.windowAdded.connect(observe);
workspace.windowRemoved.connect(publish);
workspace.windowActivated.connect(publish);
publish();
