const Applet = imports.ui.applet;
const PopupMenu = imports.ui.popupMenu;
const Settings = imports.ui.settings;
const GLib = imports.gi.GLib;
const Gio = imports.gi.Gio;

const UUID = "controller-battery@mo3ses";

const STRINGS = {
    en: {
        device: "Controller",
        charging: "charging",
        onBattery: "on battery",
        notFound: "No controller found",
        searching: "Looking for controller…",
    },
    pt: {
        device: "Controle",
        charging: "carregando",
        onBattery: "na bateria",
        notFound: "Nenhum controle encontrado",
        searching: "Procurando controle…",
    },
};

function pickStrings() {
    for (const lang of GLib.get_language_names()) {
        if (lang.toLowerCase().startsWith("pt")) return STRINGS.pt;
    }
    return STRINGS.en;
}

class ControllerBatteryApplet extends Applet.TextIconApplet {
    constructor(metadata, orientation, panel_height, instance_id) {
        super(orientation, panel_height, instance_id);

        this._meta = metadata;
        this._strings = pickStrings();
        this._connected = false;
        this._percent = null;
        this._charging = false;
        this._device = "";
        this._proc = null;
        this._stream = null;
        this._cancellable = new Gio.Cancellable();
        this._restartId = 0;

        this.setAllowedLayout(Applet.AllowedLayout.BOTH);

        this.menuManager = new PopupMenu.PopupMenuManager(this);
        this.menu = new Applet.AppletPopupMenu(this, orientation);
        this.menuManager.addMenu(this.menu);

        this._infoItem = new PopupMenu.PopupMenuItem(this._strings.searching, { reactive: false });
        this.menu.addMenuItem(this._infoItem);

        this.settings = new Settings.AppletSettings(this, UUID, instance_id);
        this.settings.bind("show-percent", "show_percent", () => this._render());
        this.settings.bind("hide-when-disconnected", "hide_when_disconnected", () => this._render());
        this.settings.bind("icon-name", "icon_name", () => this._render());

        this._render();
        this._startReader();
    }

    on_applet_clicked() {
        this.menu.toggle();
    }

    on_applet_removed_from_panel() {
        if (this._restartId) {
            GLib.source_remove(this._restartId);
            this._restartId = 0;
        }
        this._stopReader();
        this.settings.finalize();
    }

    _icon() {
        return (this.icon_name || "").trim() || "input-gaming-symbolic";
    }

    _render() {
        const S = this._strings;

        if (this.hide_when_disconnected && !this._connected) {
            this.actor.hide();
        } else {
            this.actor.show();
        }

        this.set_applet_icon_symbolic_name(this._icon());

        if (this._connected) {
            const pct = this._percent;
            const estado = this._charging ? S.charging : S.onBattery;
            const nome = this._device || S.device;
            const texto = pct === null ? nome : `${nome} · ${pct}% (${estado})`;

            this.set_applet_label(this.show_percent && pct !== null ? `${pct}%` : "");
            this.set_applet_tooltip(texto);
            this._infoItem.label.text = texto;
            if (pct !== null && pct <= 15 && !this._charging) {
                this._infoItem.label.style = "color: #c23434; font-weight: bold;";
            } else {
                this._infoItem.label.style = "";
            }
        } else {
            this.set_applet_label("");
            this.set_applet_tooltip(S.notFound);
            this._infoItem.label.text = S.notFound;
            this._infoItem.label.style = "";
        }
    }

    _startReader() {
        if (this._proc) return;
        const script = GLib.build_filenamev([this._meta.path, "reader.py"]);
        try {
            this._proc = Gio.Subprocess.new(
                ["python3", "-u", script],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
            );
            const out = this._proc.get_stdout_pipe();
            this._stream = new Gio.DataInputStream({ base_stream: out, close_base_stream: false });
            this._readLine();
        } catch (e) {
            logError(e, "controller-battery: failed to start reader");
            this._proc = null;
            this._stream = null;
            this._scheduleRestart();
        }
    }

    _stopReader() {
        this._stream = null;
        this._cancellable.cancel();
        this._cancellable = new Gio.Cancellable();
        if (this._proc) {
            try {
                this._proc.force_exit();
            } catch (e) {
                // already exited
            }
            this._proc = null;
        }
    }

    _scheduleRestart() {
        if (this._restartId) return;
        this._restartId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 3, () => {
            this._restartId = 0;
            this._startReader();
            return GLib.SOURCE_REMOVE;
        });
    }

    _readLine() {
        const stream = this._stream;
        if (!stream) return;
        stream.read_line_async(GLib.PRIORITY_DEFAULT, this._cancellable, (s, res) => {
            // The reader was stopped/replaced while this read was pending.
            if (stream !== this._stream) return;
            let line = null;
            try {
                const [result] = s.read_line_finish_utf8(res);
                line = result;
            } catch (e) {
                line = null;
            }
            if (line === null || line === undefined) {
                this._stopReader();
                this._connected = false;
                this._render();
                this._scheduleRestart();
                return;
            }
            this._onLine(line);
            this._readLine();
        });
    }

    _onLine(line) {
        let msg;
        try {
            msg = JSON.parse(line);
        } catch (e) {
            log("controller-battery: invalid line: " + line);
            return;
        }
        this._connected = msg.connected === true;
        this._device = typeof msg.device === "string" ? msg.device : "";
        this._percent = typeof msg.percent === "number" ? msg.percent : null;
        this._charging = msg.charging === true;
        this._render();
    }
}

function main(metadata, orientation, panel_height, instance_id) {
    return new ControllerBatteryApplet(metadata, orientation, panel_height, instance_id);
}
