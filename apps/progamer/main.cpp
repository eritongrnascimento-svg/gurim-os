#include <QtWidgets>
#include <QtDBus>
#include <optional>

#include "x11janelas.h"

namespace {
const QString service = "io.progamer.Native";
const QString kwin = "org.kde.KWin";
const QString scriptId = "io.progamer.Native.Windows";
const QString power = "net.hadess.PowerProfiles";
const QString powerPath = "/net/hadess/PowerProfiles";

QByteArray readFile(const QString &path, qint64 limit = 262144)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.read(limit) : QByteArray();
}

struct Process {
    QString executable;
    QString directory;
    QList<QByteArray> environment;
};

Process inspect(const QString &pid)
{
    const auto path = "/proc/" + pid + "/";
    return {QFile::symLinkTarget(path + "exe"), QFile::symLinkTarget(path + "cwd"),
            readFile(path + "environ").split('\0')};
}

bool isGame(const Process &process, const QStringList &registered)
{
    if (process.executable.isEmpty())
        return false;
    if (registered.contains(process.executable) ||
        process.environment.contains("PROGAMER_GAME=1"))
        return true;

    static const QRegularExpression id("^Steam(AppId|GameId)=[1-9][0-9]*$");
    const auto validId = std::any_of(process.environment.cbegin(), process.environment.cend(),
        [](const QByteArray &variable) { return id.match(QString::fromUtf8(variable)).hasMatch(); });
    if (!validId)
        return false;

    const QString name = QFileInfo(process.executable).fileName();
    return (process.executable.contains("/steamapps/common/", Qt::CaseInsensitive)
            && !name.startsWith("steam", Qt::CaseInsensitive)
            && !name.startsWith("wine", Qt::CaseInsensitive))
        || (process.directory.contains("/steamapps/common/", Qt::CaseInsensitive)
            && name.endsWith(".exe", Qt::CaseInsensitive));
}
}

class ProGamer final : public QWidget {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "io.progamer.Native")

public:
    explicit ProGamer(const QString &directory, const QString &preferences)
        : settings(preferences, QSettings::IniFormat),
          session(QDBusConnection::sessionBus()),
          system(QDBusConnection::systemBus()),
          script(directory + "/kwin-native.js")
    {
        setWindowTitle("ProGamer");
        resize(560, 420);
        auto *layout = new QVBoxLayout(this);
        auto *heading = new QLabel("ProGamer");
        auto font = heading->font();
        font.setPointSize(22);
        font.setBold(true);
        heading->setFont(font);
        layout->addWidget(heading);
        status.setWordWrap(true);
        status.setTextInteractionFlags(Qt::TextSelectableByMouse);
        layout->addWidget(&status);

        automatic.setText("Solicitar desempenho ao detectar um jogo");
        fullscreen.setText("Somente em tela cheia e em foco");
        background.setText("Manter na bandeja ao fechar a janela");
        automatic.setChecked(settings.value("automatic", true).toBool());
        fullscreen.setChecked(settings.value("fullscreen", false).toBool());
        background.setChecked(settings.value("background", true).toBool());
        layout->addWidget(&automatic);
        layout->addWidget(&fullscreen);
        layout->addWidget(&background);
        layout->addWidget(new QLabel("Executáveis cadastrados"));
        games.addItems(settings.value("games").toStringList());
        games.setToolTip("Cadastre o binário real de um jogo Linux para detectar sua abertura.");
        layout->addWidget(&games);
        auto *buttons = new QHBoxLayout();
        auto *add = new QPushButton("Cadastrar…");
        auto *remove = new QPushButton("Remover");
        auto *launch = new QPushButton("Iniciar jogo");
        auto *quit = new QPushButton("Encerrar");
        for (auto *button : {add, remove, launch, quit})
            buttons->addWidget(button);
        layout->addLayout(buttons);

        connect(add, &QPushButton::clicked, this, &ProGamer::addGame);
        connect(remove, &QPushButton::clicked, this, [this] {
            delete games.takeItem(games.currentRow());
            save();
        });
        connect(launch, &QPushButton::clicked, this, &ProGamer::launchGame);
        connect(quit, &QPushButton::clicked, qApp, &QApplication::quit);
        for (auto *box : {&automatic, &fullscreen, &background})
            connect(box, &QCheckBox::toggled, this, &ProGamer::save);
        connect(&games, &QListWidget::currentItemChanged, this,
                [remove, launch](QListWidgetItem *item) {
            remove->setEnabled(item);
            launch->setEnabled(item);
        });
        remove->setEnabled(false);
        launch->setEnabled(false);

        tray.setIcon(QIcon::fromTheme("applications-games",
                     style()->standardIcon(QStyle::SP_ComputerIcon)));
        tray.setToolTip("ProGamer");
        trayMenu.addAction("Abrir ProGamer", this, [this] {
            showNormal();
            raise();
            activateWindow();
        });
        trayMenu.addAction("Encerrar", qApp, &QApplication::quit);
        tray.setContextMenu(&trayMenu);
        connect(&tray, &QSystemTrayIcon::activated, this, [this](auto reason) {
            if (reason == QSystemTrayIcon::Trigger)
                showNormal();
        });

        ready = session.registerService(service)
            && session.registerObject("/Session", this, QDBusConnection::ExportScriptableSlots);
        if (!ready) {
            status.setText("O ProGamer já está aberto ou a sessão D-Bus está indisponível.");
            return;
        }

        QDBusServiceWatcher *kwinWatcher = new QDBusServiceWatcher(kwin, session,
            QDBusServiceWatcher::WatchForOwnerChange, this);
        connect(kwinWatcher, &QDBusServiceWatcher::serviceOwnerChanged, this,
                [this](const QString &, const QString &, const QString &owner) {
            windows = {};
            kwinAvailable = false;
            if (!owner.isEmpty())
                loadScript();
            refresh();
        });
        QDBusServiceWatcher *powerWatcher = new QDBusServiceWatcher(power, system,
            QDBusServiceWatcher::WatchForOwnerChange, this);
        connect(powerWatcher, &QDBusServiceWatcher::serviceOwnerChanged, this, [this] {
            cookie.reset();
            refresh();
        });
        system.connect(power, powerPath, power, "ProfileReleased",
                       this, SLOT(profileReleased(uint)));
        connect(qApp, &QApplication::aboutToQuit, this, [this] {
            release();
            if (kwinAvailable)
                scripting("unloadScript", {scriptId});
        });
        connect(&timer, &QTimer::timeout, this, &ProGamer::refresh);
        timer.start(1500);
        loadScript();
        updateTray();
        refresh();
    }

    bool canHide() const { return tray.isVisible(); }

protected:
    void closeEvent(QCloseEvent *event) override
    {
        if (canHide()) {
            hide();
            event->ignore();
        } else {
            QApplication::quit();
        }
    }

public slots:
    Q_SCRIPTABLE void UpdateWindows(const QString &payload)
    {
        if (!ready)
            return;
        const auto document = QJsonDocument::fromJson(payload.toUtf8());
        if (document.isArray()) {
            windows = document.array();
            updateProfile();
        }
    }

private slots:
    void profileReleased(uint released)
    {
        if (cookie == released) {
            cookie.reset();
            manuallyReleased = true;
            status.setText("Perfil liberado pelo sistema. Aguardando o fim desta sessão de jogo.");
        }
    }

private:
    QSettings settings;
    QDBusConnection session;
    QDBusConnection system;
    QString script;
    QLabel status;
    QCheckBox automatic, fullscreen, background;
    QListWidget games;
    QMenu trayMenu;
    QSystemTrayIcon tray;
    QTimer timer;
    QJsonArray windows;
    std::optional<uint> cookie;
    bool ready = false;
    bool kwinAvailable = false;
    const bool x11 = QGuiApplication::platformName() == "xcb" && x11Disponivel();
    bool processRunning = false;
    bool manuallyReleased = false;

    QStringList registeredGames() const
    {
        QStringList paths;
        for (int index = 0; index < games.count(); ++index)
            paths.append(games.item(index)->text());
        return paths;
    }

    void addGame()
    {
        QFileInfo game(QFileDialog::getOpenFileName(this, "Selecione o executável Linux do jogo"));
        if (!game.isFile() || !game.isExecutable()) {
            if (game.exists())
                QMessageBox::information(this, "Executável", "Escolha um arquivo executável.");
            return;
        }
        const auto path = game.canonicalFilePath();
        if (!registeredGames().contains(path))
            games.addItem(path);
        save();
    }

    void launchGame()
    {
        const auto *item = games.currentItem();
        if (!item)
            return;
        QProcess process;
        auto environment = QProcessEnvironment::systemEnvironment();
        environment.insert("PROGAMER_GAME", "1");
        process.setProcessEnvironment(environment);
        process.setWorkingDirectory(QFileInfo(item->text()).absolutePath());
        process.setProgram(item->text());
        if (!process.startDetached())
            QMessageBox::warning(this, "ProGamer", "Falha ao iniciar o jogo.");
        refresh();
    }

    void save()
    {
        settings.setValue("automatic", automatic.isChecked());
        settings.setValue("fullscreen", fullscreen.isChecked());
        settings.setValue("background", background.isChecked());
        settings.setValue("games", registeredGames());
        settings.sync();
        updateTray();
        refresh();
        if (settings.status() != QSettings::NoError)
            status.setText("Falha ao salvar preferências na pasta do ProGamer.");
    }

    void updateTray()
    {
        tray.setVisible(ready && background.isChecked() && QSystemTrayIcon::isSystemTrayAvailable());
    }

    QDBusMessage scripting(const QString &method, const QVariantList &arguments = {})
    {
        auto request = QDBusMessage::createMethodCall(kwin, "/Scripting", "org.kde.kwin.Scripting", method);
        request.setArguments(arguments);
        return session.call(request, QDBus::Block, 1600);
    }

    void loadScript()
    {
        const QDBusReply<bool> loaded = scripting("isScriptLoaded", {scriptId});
        if (loaded.isValid() && loaded.value())
            scripting("unloadScript", {scriptId});
        const QDBusReply<int> id = scripting("loadScript", {script, scriptId});
        kwinAvailable = id.isValid() && id.value() >= 0
            && scripting("start").type() == QDBusMessage::ReplyMessage;
    }

    QDBusMessage powerCall(const QString &method, const QVariantList &arguments)
    {
        auto request = QDBusMessage::createMethodCall(power, powerPath, power, method);
        request.setArguments(arguments);
        return system.call(request, QDBus::Block, 2200);
    }

    QDBusError release()
    {
        if (!cookie)
            return {};
        const auto reply = powerCall("ReleaseProfile", {*cookie});
        const QDBusError error(reply);
        if (!error.isValid())
            cookie.reset();
        return error;
    }

    bool hasGameWindow() const
    {
        static const QRegularExpression steam("^steam_app_[1-9][0-9]*$", QRegularExpression::CaseInsensitiveOption);
        const auto registered = registeredGames();
        for (const auto &entry : windows) {
            const auto window = entry.toObject();
            if (fullscreen.isChecked() && (!window.value("fullscreen").toBool() || !window.value("focused").toBool()))
                continue;
            if (steam.match(window.value("app").toString()).hasMatch())
                return true;
            const auto pid = window.value("pid").toInt();
            if (pid > 0 && isGame(inspect(QString::number(pid)), registered))
                return true;
        }
        return false;
    }

    void refresh()
    {
        if (!ready)
            return;
        processRunning = false;
        if (automatic.isChecked() && !fullscreen.isChecked()) {
            static const QRegularExpression numeric("^[0-9]+$");
            const auto registered = registeredGames();
            const auto processes = QDir("/proc").entryList(QDir::Dirs | QDir::NoDotAndDotDot);
            for (const auto &pid : processes) {
                if (numeric.match(pid).hasMatch() && isGame(inspect(pid), registered)) {
                    processRunning = true;
                    break;
                }
            }
        }
        // Fora do Plasma (Cinnamon no Gurim OS) as janelas vêm direto do X11
        if (!kwinAvailable && x11) {
            QJsonArray lista;
            for (const auto &janela : janelasX11())
                lista.append(QJsonObject{{"pid", janela.pid},
                                         {"app", QString::fromStdString(janela.classe)},
                                         {"fullscreen", janela.telaCheia},
                                         {"focused", janela.foco}});
            windows = lista;
        }
        updateProfile();
    }

    void updateProfile()
    {
        const bool wanted = automatic.isChecked() && (processRunning || hasGameWindow());
        if (!wanted) {
            manuallyReleased = false;
            const auto error = release();
            if (error.isValid()) {
                status.setText("Falha ao liberar o perfil: " + error.message());
            } else if (!automatic.isChecked()) {
                status.setText("Otimização automática desativada.");
            } else if (fullscreen.isChecked() && !kwinAvailable && !x11) {
                status.setText("Detector de tela cheia indisponível nesta sessão.");
            } else {
                status.setText("Aguardando um jogo reconhecido.");
            }
            return;
        }

        if (manuallyReleased)
            return;
        if (!cookie) {
            const QDBusReply<uint> reply = powerCall("HoldProfile",
                {"performance", "Jogo detectado", "ProGamer"});
            if (!reply.isValid()) {
                status.setText("Falha ao solicitar desempenho: " + reply.error().message());
                return;
            }
            cookie = reply.value();
        }
        auto request = QDBusMessage::createMethodCall(power, powerPath,
            "org.freedesktop.DBus.Properties", "Get");
        request.setArguments({power, "ActiveProfile"});
        const QDBusReply<QDBusVariant> active = system.call(request, QDBus::Block, 1600);
        status.setText(active.isValid()
            ? "Jogo detectado. Perfil ativo: " + active.value().variant().toString()
            : "Jogo detectado. Perfil de desempenho solicitado.");
    }
};

int main(int argc, char **argv)
{
    QApplication app(argc, argv);
    app.setApplicationName("ProGamer");
    app.setQuitOnLastWindowClosed(false);
    QString directory = QCoreApplication::applicationDirPath();
    QString preferences = directory + "/progamerv2.ini";
    if (!QFileInfo::exists(directory + "/kwin-native.js")) {
        directory = "/usr/share/progamer";
        preferences = QStandardPaths::writableLocation(QStandardPaths::ConfigLocation)
            + "/progamer/preferences.ini";
    }
    ProGamer window(directory, preferences);
    if (!app.arguments().contains("--background") || !window.canHide())
        window.show();
    return app.exec();
}

#include "main.moc"
