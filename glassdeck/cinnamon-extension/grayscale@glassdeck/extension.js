// GlassDeck Color Filters: grayscale, colour-blindness correction and an old
// CRT monitor's look for everything Cinnamon draws.
//
// GlassDeck writes the on/off state, the mode and a 3x3 colour matrix to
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
let crt = false, direct = true, layoutId = 0;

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

// -> the source of the shader to use, or null for "off"
function wanted() {
    let text = readText("colorfilter");
    if (text === null) {    // GlassDeck 1.9 wrote only this
        let old = readText("grayscale");
        return (old !== null && old.trim() === "1") ? shaderFor(GRAY) : null;
    }
    let on = false, matrix = null, mode = "", strength = 1;
    for (let line of text.split("\n")) {
        let [key, value] = [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1).trim()];
        if (key === "on")
            on = value === "1";
        else if (key === "mode")
            mode = value;
        else if (key === "strength" && Number.isFinite(Number(value)))
            strength = Math.max(0, Math.min(1, Number(value)));
        else if (key === "matrix") {
            let m = value.split(/\s+/).map(Number);
            if (m.length === 9 && m.every(Number.isFinite))
                matrix = m;
        }
    }
    if (!on)
        return null;
    crt = mode === "crt";
    return crt ? crtShader(strength) : shaderFor(matrix || GRAY);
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

// An old monitor: scan lines that swell where the picture is bright, stripes of
// red, green and blue phosphor, guns that do not quite meet, a soft beam, and
// a tube that gets darker towards its corners. Lines and stripes are counted in
// pixels of the screen (gl_FragCoord), not of the window, so they stand still
// while a window moves, as on glass. The picture is not bent: the pointer is drawn
// by the display itself and would no longer be over what it clicks.
function crtShader(t) {
    let f = x => x.toFixed(4);
    let mons = Main.layoutManager.monitors || [], prim = Main.layoutManager.primaryMonitor || mons[0];
    let line = Math.max(2, Math.round((prim ? prim.height : 1080) / 300));      // about 300 lines, whatever the resolution
    let stripe = Math.max(1, Math.round(line / 3));
    let tube = "";
    for (let m of mons)         // GL counts rows from the bottom
        tube += `  { vec2 q = (vec2(p.x, ${f(global.stage.height)} - p.y) - vec2(${f(m.x + m.width / 2)}, ${f(m.y + m.height / 2)}))` +
            ` / vec2(${f(m.width / 2)}, ${f(m.height / 2)});\n` +
            "    if (max(abs(q.x), abs(q.y)) <= 1.0) {\n" +
            "      vec2 e = q * q; float d = e.x + e.y - e.x * e.y;\n" +       // 0 in the middle, 1 at every edge
            `      col *= 1.0 - ${f(0.10 * t)} * d * d - ${f(0.55 * t)} * smoothstep(0.72, 1.0, e.x * e.y);\n` +
            "    } }\n";
    return "uniform sampler2D tex;\n" +
        "void main() {\n" +
        "  vec2 st = cogl_tex_coord_in[0].st, p = floor(gl_FragCoord.xy);\n" +
        `  vec2 dx = vec2(dFdx(st.x) * ${f(stripe)}, 0.0);\n` +
        "  vec4 c = texture2D(tex, st), l = texture2D(tex, st - dx), r = texture2D(tex, st + dx);\n" +
        `  vec3 col = mix(c.rgb, vec3(l.r, c.g, r.b), ${f(0.45 * t)});\n` +
        `  col = mix(col, (l.rgb + r.rgb) * 0.5, ${f(0.22 * t)});\n` +
        "  float lum = dot(col, vec3(0.299, 0.587, 0.114));\n" +
        `  col = mix(vec3(lum), col, ${f(1 + 0.25 * t)}) * ${f(1 + 0.5 * t)};\n` +
        `  float s = 0.5 + 0.5 * cos(6.2831853 * mod(p.y, ${f(line)}) / ${f(line)});\n` +
        `  col *= 1.0 - ${f(t)} * mix(0.62, 0.34, clamp(lum, 0.0, 1.0)) * (1.0 - s);\n` +
        `  float n = mod(floor(p.x / ${f(stripe)}), 3.0);\n` +
        `  col *= mix(vec3(1.0), vec3(n < 0.5 ? 1.0 : 0.72, abs(n - 1.0) < 0.5 ? 1.0 : 0.72, n > 1.5 ? 1.0 : 0.72), ${f(t)});\n` +
        tube +
        "  cogl_color_out = vec4(clamp(col, 0.0, c.a), c.a) * cogl_color_in;\n" +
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

// Cinnamon may show a full-screen window (a game) without drawing it itself: faster,
// but no effect reaches it. The CRT look is for games, so that is off meanwhile.
function composeFullscreen(yes) {
    if (yes !== direct)
        return;
    direct = !yes;
    if (yes)
        Meta.disable_unredirect_for_display(global.display);
    else
        Meta.enable_unredirect_for_display(global.display);
}

function apply() {
    let src = wanted();
    composeFullscreen(src !== null && crt);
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
    layoutId = Main.layoutManager.connect("monitors-changed", apply);
    apply();
}

function disable() {
    for (let mon of monitors)
        mon.cancel();
    monitors = [];
    if (layoutId)
        Main.layoutManager.disconnect(layoutId);
    layoutId = 0;
    composeFullscreen(false);
    shaderSource = null;
    setOn(false);
}
