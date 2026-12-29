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
const GObject = imports.gi.GObject;
const Main = imports.ui.main;

const EFFECT = "glassdeck-grayscale";
const GRAY = [0.2126, 0.7152, 0.0722, 0.2126, 0.7152, 0.0722, 0.2126, 0.7152, 0.0722];
let monitors = [];
let shaderSource = null, values = {};      // values: the shader's uniforms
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

// -> the source of the shader to use (its uniforms go to values), or null for "off"
function wanted() {
    let text = readText("colorfilter");
    if (text === null) {    // GlassDeck 1.9 wrote only this
        let old = readText("grayscale");
        return (old !== null && old.trim() === "1") ? matrixShader(GRAY) : null;
    }
    let on = false, matrix = null, mode = "", kind = "classic", strength = 1, pixel = 0;
    for (let line of text.split("\n")) {
        let [key, value] = [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1).trim()];
        if (key === "on")
            on = value === "1";
        else if (key === "mode")
            mode = value;
        else if (key === "crt" && Object.keys(CRT).includes(value))
            kind = value;
        else if (key === "pixel" && Number(value) >= 1 && Number(value) <= 40)
            pixel = Number(value);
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
    return crt ? crtShader(strength, CRT[kind], pixel) : matrixShader(matrix || GRAY);
}

// The texture holds premultiplied colour, which a matrix can scale as is;
// clamping to [0, alpha] keeps it valid. cogl_color_in carries the actor's
// opacity, so fades still work.
function matrixShader(m) {
    values = {};
    m.forEach((v, i) => { values["m" + i] = v; });
    let row = i => `dot(vec3(m${i * 3}, m${i * 3 + 1}, m${i * 3 + 2}), c.rgb)`;
    return "uniform sampler2D tex;\n" + m.map((_v, i) => `uniform float m${i};\n`).join("") +
        "void main() {\n" +
        "  vec4 c = texture2D(tex, cogl_tex_coord_in[0].st);\n" +
        `  vec3 r = vec3(${row(0)}, ${row(1)}, ${row(2)});\n` +
        "  cogl_color_out = vec4(clamp(r, 0.0, c.a), c.a) * cogl_color_in;\n" +
        "}\n";
}

// The kinds of CRT. lines: scan lines on the screen's height; dark: how deep the
// gap between them is on dark and on bright parts; mask: how much a phosphor stripe
// holds back the other two colours; slot: the short bars between the holes of a slot
// mask; split: the guns do not quite meet; blur: soft beam; bleed: colour smears
// sideways while brightness stays sharp; ghost: a faint second picture to the right;
// sat, gain: colour and brightness; edge, corner: darker towards the rim;
// tint: the glow of the one phosphor of a single-colour tube.
// blend: a game console on a TV's video cable. The cable smears the picture sideways by
// about two of the game's pixels, which old games counted on: every other column drawn
// (a waterfall, a shadow) melts into a see-through whole. cell: the glowing cells of
// the tube, in columns, each half a cell lower than its neighbour.
const CRT = {
    blend:   { lines: 224, dark: [0, 0], mask: 0, slot: 0, split: 0, blur: 0, bleed: 0, ghost: 0,
               sat: 1.15, gain: 1.45, edge: 0.10, corner: 0.55, tint: null, blend: 1, cell: 1 },
    classic: { lines: 300, dark: [0.62, 0.34], mask: 0.28, slot: 0, split: 0.45, blur: 0.22, bleed: 0, ghost: 0,
               sat: 1.25, gain: 1.5, edge: 0.10, corner: 0.55, tint: null },
    arcade:  { lines: 240, dark: [0.85, 0.50], mask: 0.22, slot: 0.12, split: 0.20, blur: 0.12, bleed: 0, ghost: 0,
               sat: 1.45, gain: 1.85, edge: 0.06, corner: 0.40, tint: null },
    tv:      { lines: 240, dark: [0.45, 0.22], mask: 0.24, slot: 0.20, split: 0.35, blur: 0.55, bleed: 0.75, ghost: 0,
               sat: 1.30, gain: 1.45, edge: 0.18, corner: 0.75, tint: null },
    worn:    { lines: 240, dark: [0.45, 0.25], mask: 0.20, slot: 0.15, split: 1.00, blur: 0.60, bleed: 0.90, ghost: 0.22,
               sat: 0.70, gain: 1.30, edge: 0.35, corner: 0.90, tint: null },
    pc:      { lines: 480, dark: [0.30, 0.12], mask: 0.20, slot: 0, split: 0.10, blur: 0.05, bleed: 0, ghost: 0,
               sat: 1.10, gain: 1.25, edge: 0.03, corner: 0.20, tint: null },
    bw:      { lines: 300, dark: [0.55, 0.28], mask: 0, slot: 0, split: 0, blur: 0.45, bleed: 0, ghost: 0.08,
               sat: 1, gain: 1.30, edge: 0.20, corner: 0.80, tint: [0.93, 0.98, 1.0] },
    green:   { lines: 350, dark: [0.65, 0.35], mask: 0, slot: 0, split: 0, blur: 0.25, bleed: 0, ghost: 0,
               sat: 1, gain: 1.35, edge: 0.10, corner: 0.55, tint: [0.18, 1.0, 0.32] },
    amber:   { lines: 350, dark: [0.65, 0.35], mask: 0, slot: 0, split: 0, blur: 0.25, bleed: 0, ghost: 0,
               sat: 1, gain: 1.35, edge: 0.10, corner: 0.55, tint: [1.0, 0.66, 0.08] },
};

// Lines and stripes are counted in pixels of the screen (gl_FragCoord), not of the
// window, so they stand still while a window moves, as on glass. The picture is not
// bent: the pointer is drawn by the display itself and would no longer be over what
// it clicks. Nothing moves by itself either: that would redraw the screen all the time.
function crtShader(strength, k, pixel) {
    // every kind has the same uniforms, so one shader draws them all
    values = { t: strength, dark0: k.dark[0], dark1: k.dark[1], mono: k.tint ? 1 : 0 };
    for (let name of ["mask", "slot", "split", "blur", "bleed", "ghost", "sat", "gain", "edge", "blend", "cell"])
        values[name] = k[name] || 0;
    values.corner = Math.min(k.corner, 1 - k.edge);
    (k.tint || [1, 1, 1]).forEach((v, i) => { values["tint" + i] = v; });
    let prim = Main.layoutManager.primaryMonitor, tall = prim ? prim.height : 1080;
    let line = Math.max(2, Math.round(tall / k.lines)), stripe = Math.max(1, Math.round(tall / 900));
    values.line = line;
    values.pixel = pixel || tall / 224;     // how wide a pixel of the game is; a full-screen console has 224 rows
    let column = Math.max(3, Math.round(tall / 224 * 0.67));
    let f = x => x.toFixed(4);
    let tap = x => `texture2D(tex, st + vec2(px * ${f(x * stripe)}, 0.0)).rgb`;
    let pair = x => `(texture2D(tex, st - vec2(g * ${f(x)}, 0.0)).rgb + texture2D(tex, st + vec2(g * ${f(x)}, 0.0)).rgb)`;
    let src = "uniform sampler2D tex;\n" + Object.keys(values).map(name => `uniform float ${name};\n`).join("") +
        "vec3 smear(vec2 st, float g) {\n" +       // cancels a pattern of every other pixel exactly
        "  return (texture2D(tex, st).rgb * 2.0" +
        " + (texture2D(tex, st - vec2(g * 0.5, 0.0)).rgb + texture2D(tex, st + vec2(g * 0.5, 0.0)).rgb) * 2.0" +
        " + texture2D(tex, st - vec2(g, 0.0)).rgb + texture2D(tex, st + vec2(g, 0.0)).rgb) * 0.125;\n" +
        "}\n" +
        "void main() {\n" +
        "  vec2 st = cogl_tex_coord_in[0].st, p = floor(gl_FragCoord.xy);\n" +
        "  float px = dFdx(st.x);\n" +
        "  vec3 luma = vec3(0.299, 0.587, 0.114);\n" +
        "  vec4 c = texture2D(tex, st); vec3 col = c.rgb;\n" +
        "  if (blend > 0.0) {\n" +
        "    float g = px * pixel; vec2 row = vec2(0.0, dFdy(st.y) * pixel * 0.45);\n" +
        "    vec3 near = smear(st, g) * 0.5 + (smear(st - row, g) + smear(st + row, g)) * 0.25;\n" +
        `    vec3 wide = (c.rgb * 20.0 + ${pair(1)} * 15.0 + ${pair(2)} * 6.0 + ${pair(3)}) * 0.015625;\n` +    // so does this
        "    vec3 soft = wide + dot(near - wide, luma);\n" +        // colour smears further than brightness
        "    col = mix(col, soft, min(1.0, t * 2.0)) + wide * wide * 0.25 * t;\n" +
        "  } else {\n" +
        `    vec3 l = ${tap(-1)}, r = ${tap(1)};\n` +
        "    col = mix(col, vec3(l.r, c.g, r.b), split * t);\n" +
        "    col = mix(col, (l + r) * 0.5, blur * t);\n" +
        "  }\n" +
        "  if (bleed > 0.0) {\n" +
        `    vec3 far = (${tap(-6)} + ${tap(-3)} + c.rgb + ${tap(3)}) * 0.25;\n` +
        "    col += (far - dot(far, luma) - (col - dot(col, luma))) * bleed * t;\n" +
        "  }\n" +
        "  if (ghost > 0.0)\n" +
        `    col = mix(col, ${tap(-9)}, ghost * t);\n` +
        "  float lum = max(dot(col, luma), 0.0);\n" +
        "  if (mono > 0.5) col = mix(col, lum * vec3(tint0, tint1, tint2), t);\n" +
        "  else col = mix(vec3(lum), col, 1.0 + (sat - 1.0) * t);\n" +
        "  col *= 1.0 + (gain - 1.0) * t;\n" +
        "  float s = 0.5 + 0.5 * cos(6.2831853 * mod(p.y, line) / line);\n" +
        "  col *= 1.0 - t * mix(dark0, dark1, clamp(lum, 0.0, 1.0)) * (1.0 - s);\n" +
        `  float n = mod(floor(p.x / ${f(stripe)}), 3.0);\n` +
        "  col *= 1.0 - mask * t * vec3(n < 0.5 ? 0.0 : 1.0, abs(n - 1.0) < 0.5 ? 0.0 : 1.0, n > 1.5 ? 0.0 : 1.0);\n" +
        `  if (mod(floor(p.y / line) + floor(p.x / ${f(3 * stripe)}), 2.0) < 0.5) col *= 1.0 - slot * t;\n` +
        "  if (cell > 0.0) {\n" +
        `    float x = p.x / ${f(column)}, bright = clamp(lum, 0.0, 1.0);\n` +
        "    vec3 dim = 0.5 - 0.5 * cos(6.2831853 * (x - vec3(-0.2, 0.0, 0.3)));\n" +
        "    col *= 1.0 - cell * t * mix(0.9, 0.5, bright) * dim;\n" +
        "    float y = abs(fract(p.y / line + 0.5 * mod(floor(x + 0.5), 2.0)) - 0.5);\n" +
        "    col *= 1.0 - cell * t * mix(0.6, 0.35, bright) * smoothstep(0.25, 0.5, y);\n" +
        "  }\n";
    for (let m of Main.layoutManager.monitors || [])        // GL counts rows from the bottom
        src += `  { vec2 q = (vec2(p.x, ${f(global.stage.height)} - p.y) - vec2(${f(m.x + m.width / 2)}, ${f(m.y + m.height / 2)}))` +
            ` / vec2(${f(m.width / 2)}, ${f(m.height / 2)});\n` +
            "    if (max(abs(q.x), abs(q.y)) <= 1.0) {\n" +
            "      vec2 e = q * q; float d = e.x + e.y - e.x * e.y;\n" +       // 0 in the middle, 1 at every edge
            "      col *= 1.0 - edge * t * d * d - corner * t * smoothstep(0.72, 1.0, e.x * e.y);\n" +
            "    } }\n";
    return src + "  cogl_color_out = vec4(clamp(col, 0.0, c.a), c.a) * cogl_color_in;\n}\n";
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

// One class per shader source: Clutter compiles a class's shader once and every
// window shares it. A shader per effect would be compiled again for each window at
// each change, and the compiled ones are never freed. For the same reason what differs
// between intensities and kinds of CRT is a uniform, not another source.
let classes = {};

// Each window keeps its effect for when the filter comes back: a new one every time
// would leave the old ones, with their textures, waiting for the garbage collector.
function effectOf(actor) {
    let kept = actor._glassdeckFilters || (actor._glassdeckFilters = {});
    let fx = kept[shaderSource] || (kept[shaderSource] = makeEffect());
    setValues(fx);
    return fx;
}

function makeEffect() {
    if (!classes[shaderSource]) {
        let source = shaderSource;
        classes[source] = GObject.registerClass({
            GTypeName: "GlassDeckFilter_" + GLib.uuid_string_random().replace(/-/g, ""),  // free to load again
        }, class extends Clutter.ShaderEffect {
            vfunc_get_static_shader_source() {
                return source;
            }
        });
    }
    return new classes[shaderSource]({ shader_type: Clutter.ShaderType.FRAGMENT_SHADER });
}

function setValues(fx) {
    for (let name in values) {
        let v = new GObject.Value();
        v.init(GObject.TYPE_FLOAT);     // a plain 1 would arrive as an integer
        v.set_float(values[name]);
        fx.set_uniform_value(name, v);
    }
}

function addTo(actor) {
    if (isGroup(actor)) {
        cover(actor);
    } else if (actor.get_effect(EFFECT) === null) {
        actor.add_effect_with_name(EFFECT, effectOf(actor));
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
    if (src === shaderSource) {     // same look, another intensity
        for (let [group] of watched)
            for (let child of group.get_children()) {
                let fx = child.get_effect(EFFECT);
                if (fx !== null)
                    setValues(fx);
            }
        return;
    }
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
