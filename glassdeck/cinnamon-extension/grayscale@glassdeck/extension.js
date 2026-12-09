// GlassDeck Grayscale: desaturates everything Cinnamon draws.
//
// GlassDeck writes "1" or "0" to ~/.config/glassdeck/grayscale; this extension
// watches that file. It is a compositor effect (Clutter.DesaturateEffect on
// each window, panel and pop-up), so the display's gamma ramps, colour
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

// Where the effect goes matters for speed. On one big group (the whole
// 2560x1600 screen) every change anywhere - a panel sliding in, a cursor
// blinking - repaints the entire screen through an offscreen buffer, which
// makes animations stutter. So the effect goes on each window and each
// Cinnamon panel / pop-up separately: only what actually changed is redrawn,
// and moving or fading a window reuses its cached grey copy.
// (Never on global.stage: that can stop the screen repainting altogether.)
const Meta = imports.gi.Meta;
let watched = [];   // [group, signal id]

function isGroup(actor) {
    return actor instanceof Meta.WindowGroup;
}

function addTo(actor) {
    if (isGroup(actor)) {
        cover(actor);
    } else if (actor.get_effect(EFFECT) === null) {
        actor.add_effect_with_name(EFFECT, new Clutter.DesaturateEffect({ factor: 1.0 }));
    }
}

function cover(group) {
    if (watched.some(w => w[0] === group))
        return;
    let id = group.connect("actor-added", (g, child) => addTo(child));
    watched.push([group, id]);
    for (let child of group.get_children())
        addTo(child);
}

function strip(actor) {
    if (actor.get_effect(EFFECT) !== null)
        actor.remove_effect_by_name(EFFECT);
    if (isGroup(actor) || actor === Main.uiGroup)
        for (let child of actor.get_children())
            strip(child);
}

function setOn(on) {
    for (let [group, id] of watched)
        group.disconnect(id);
    watched = [];
    // older versions put one effect on the stage (1.9.0) or on the big groups (1.9.1)
    for (let actor of [global.stage, Main.uiGroup, global.top_window_group])
        if (actor && actor.get_effect(EFFECT) !== null)
            actor.remove_effect_by_name(EFFECT);
    if (on) {
        cover(Main.uiGroup);
        if (global.top_window_group)
            cover(global.top_window_group);
    } else {
        strip(Main.uiGroup);
        if (global.top_window_group)
            strip(global.top_window_group);
    }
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
