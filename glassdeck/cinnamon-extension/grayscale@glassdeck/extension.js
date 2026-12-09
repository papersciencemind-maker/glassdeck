// GlassDeck Grayscale: desaturates everything Cinnamon draws.
//
// GlassDeck writes "1" or "0" to ~/.config/glassdeck/grayscale; this extension
// watches that file. It is a compositor effect (Clutter.DesaturateEffect on
// Cinnamon's window and panel groups), so the display's gamma ramps, colour
// profile (colord / ICC) and Night Light are left alone.
const Clutter = imports.gi.Clutter;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;
const Main = imports.ui.main;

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

// Not on global.stage itself: an offscreen effect on the stage can stop the
// screen from repainting (it looks frozen and clicks seem to do nothing).
// Instead: the group with windows + panels, and the group with pop-ups
// (menus, tooltips) - the same approach GNOME's desaturate extensions take.
function targets() {
    let out = [Main.uiGroup];
    if (global.top_window_group)
        out.push(global.top_window_group);
    return out;
}

function setOn(on) {
    for (let actor of targets()) {
        let has = actor.get_effect(EFFECT) !== null;
        if (on && !has)
            actor.add_effect_with_name(EFFECT, new Clutter.DesaturateEffect({ factor: 1.0 }));
        else if (!on && has)
            actor.remove_effect_by_name(EFFECT);
    }
    // clean up after 1.9.0, which put the effect on the stage
    if (global.stage.get_effect(EFFECT) !== null)
        global.stage.remove_effect_by_name(EFFECT);
}

function apply() {
    setOn(wanted());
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
    setOn(false);
}
