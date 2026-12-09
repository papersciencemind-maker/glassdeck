// GlassDeck Grayscale: desaturates everything Cinnamon draws.
//
// GlassDeck writes "1" or "0" to ~/.config/glassdeck/grayscale; this extension
// watches that file. It is a compositor effect (Clutter.DesaturateEffect on the
// stage), so the display's gamma ramps, colour profile (colord / ICC) and Night
// Light are left alone.
const Clutter = imports.gi.Clutter;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;

const EFFECT = "glassdeck-grayscale";
let file = null;
let monitor = null;

function wanted() {
    try {
        let [ok, data] = file.load_contents(null);
        if (!ok) return false;
        let text = (data instanceof Uint8Array) ? new TextDecoder().decode(data) : String(data);
        return text.trim() === "1";
    } catch (e) {
        return false;
    }
}

function apply() {
    let on = wanted();
    let has = global.stage.get_effect(EFFECT) !== null;
    if (on && !has)
        global.stage.add_effect_with_name(EFFECT, new Clutter.DesaturateEffect({ factor: 1.0 }));
    else if (!on && has)
        global.stage.remove_effect_by_name(EFFECT);
}

function init(metadata) {}

function enable() {
    file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), "glassdeck", "grayscale"]));
    monitor = file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
    monitor.connect("changed", apply);
    apply();
}

function disable() {
    if (monitor) {
        monitor.cancel();
        monitor = null;
    }
    if (global.stage.get_effect(EFFECT) !== null)
        global.stage.remove_effect_by_name(EFFECT);
}
