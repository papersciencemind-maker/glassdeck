// GlassDeck Color Filters: grayscale and colour-blindness correction for
// everything Cinnamon draws.
//
// GlassDeck writes the on/off state and a 3x3 colour matrix to
// ~/.config/glassdeck/colorfilter; this extension watches that file. It is a
// compositor effect (a small shader on each window, panel and pop-up), so the
// display's gamma ramps, colour profile (colord / ICC) and Night Light are
// left alone.
const Clutter = imports.gi.Clutter;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;
const Main = imports.ui.main;

const EFFECT = "glassdeck-grayscale";
const GRAY = [0.2126, 0.7152, 0.0722, 0.2126, 0.7152, 0.0722, 0.2126, 0.7152, 0.0722];
let monitors = [];
let shaderSource = null;

function readText(name) {
    try {
        let file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), "glassdeck", name]));
        let [ok, data] = file.load_contents(null);
        if (!ok) return null;
        return (data instanceof Uint8Array) ? new TextDecoder().decode(data) : String(data);
    } catch (e) {
        return null;
    }
}

// -> the 3x3 matrix (9 numbers, row by row) to apply, or null for "off"
function wanted() {
    let text = readText("colorfilter");
    if (text === null) {    // GlassDeck 1.9 wrote only this
        let old = readText("grayscale");
        return (old !== null && old.trim() === "1") ? GRAY : null;
    }
    let on = false, matrix = null;
    for (let line of text.split("\n")) {
        let [key, value] = [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)];
        if (key === "on")
            on = value.trim() === "1";
        else if (key === "matrix") {
            let m = value.trim().split(/\s+/).map(Number);
            if (m.length === 9 && m.every(Number.isFinite))
                matrix = m;
        }
    }
    return on ? (matrix || GRAY) : null;
}

// The texture holds premultiplied colour, which a matrix can scale as is;
// clamping to [0, alpha] keeps it valid. cogl_color_in carries the actor's
// opacity, so fades still work.
function shaderFor(m) {
    let f = x => x.toFixed(6);
    let row = i => `dot(vec3(${f(m[i * 3])}, ${f(m[i * 3 + 1])}, ${f(m[i * 3 + 2])}), c.rgb)`;
    return "uniform sampler2D tex;\n" +
        "void main() {\n" +
        "  vec4 c = texture2D(tex, cogl_tex_coord_in[0].st);\n" +
        `  vec3 r = vec3(${row(0)}, ${row(1)}, ${row(2)});\n` +
        "  cogl_color_out = vec4(clamp(r, 0.0, c.a), c.a) * cogl_color_in;\n" +
        "}\n";
}

// Where the effect goes matters for speed. On one big group (the whole
// 2560x1600 screen) every change anywhere - a panel sliding in, a cursor
// blinking - repaints the entire screen through an offscreen buffer, which
// makes animations stutter. So the effect goes on each window and each
// Cinnamon panel / pop-up separately: only what actually changed is redrawn,
// and moving or fading a window reuses its cached filtered copy.
// (Never on global.stage: that can stop the screen repainting altogether.)
const Meta = imports.gi.Meta;
let watched = [];   // [group, signal id]

function isGroup(actor) {
    return actor instanceof Meta.WindowGroup;
}

function makeEffect() {
    let fx = new Clutter.ShaderEffect({ shader_type: Clutter.ShaderType.FRAGMENT_SHADER });
    fx.set_shader_source(shaderSource);
    return fx;
}

function addTo(actor) {
    if (isGroup(actor)) {
        cover(actor);
    } else if (actor.get_effect(EFFECT) === null) {
        actor.add_effect_with_name(EFFECT, makeEffect());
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
    strip(Main.uiGroup);
    if (global.top_window_group)
        strip(global.top_window_group);
    if (on) {
        cover(Main.uiGroup);
        if (global.top_window_group)
            cover(global.top_window_group);
    }
}

function apply() {
    let m = wanted();
    let src = m ? shaderFor(m) : null;
    if (src === shaderSource)
        return;
    shaderSource = src;
    setOn(src !== null);
}

function init(metadata) {}

function enable() {
    shaderSource = null;
    for (let name of ["colorfilter", "grayscale"]) {
        let file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), "glassdeck", name]));
        let mon = file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
        mon.connect("changed", apply);
        monitors.push(mon);
    }
    apply();
}

function disable() {
    for (let mon of monitors)
        mon.cancel();
    monitors = [];
    shaderSource = null;
    setOn(false);
}
