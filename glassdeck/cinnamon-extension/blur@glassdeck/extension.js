// GlassDeck Blur: frosted glass behind the GlassDeck panel.
//
// Muffin cannot blur "what is behind a window" by itself, so while the panel is
// on screen this keeps a live, blurred copy of the desktop and the other
// windows right below it: clones of their actors, cropped to the panel's area,
// blurred, and cut to the panel's rounded shape. GlassDeck then paints its
// translucent tint on top. GlassDeck turns this on only for its Frosted material
// (~/.config/glassdeck/blur: on=1, inset=<px>, radius=<px>, blur=<passes>).
const Clutter = imports.gi.Clutter;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;
const Meta = imports.gi.Meta;

const TITLE = "GlassDeck";
let settings = { on: false, inset: 22, radius: 18, blur: 2 };
let monitor = null, timer = 0;
let box = null, inner = null, clones = new Map(), shown = null, maskKey = "";

function readSettings() {
    let s = { on: false, inset: 22, radius: 18, blur: 2 };
    try {
        let file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), "glassdeck", "blur"]));
        let [ok, data] = file.load_contents(null);
        if (ok) {
            let text = (data instanceof Uint8Array) ? new TextDecoder().decode(data) : String(data);
            for (let line of text.split("\n")) {
                let i = line.indexOf("=");
                if (i < 0) continue;
                let k = line.slice(0, i), v = Number(line.slice(i + 1));
                if (k in s && Number.isFinite(v)) s[k] = v;
            }
            s.on = !!s.on;
        }
    } catch (e) {}
    settings = s;
    if (!s.on) teardown();
}

function panelActor() {
    for (let a of global.get_window_actors()) {
        let w = a.meta_window;
        if (w && w.get_title() === TITLE && a.visible && a.mapped)
            return a;
    }
    return null;
}

// Cuts the blurred copy to the panel's squircle (same shape as GlassDeck's).
function maskShader(w, h) {
    let ins = settings.inset, s = settings.radius * 1.5;
    let hx = (w / 2 - ins).toFixed(2), hy = (h / 2 - ins).toFixed(2);
    return "uniform sampler2D tex;\n" +
        "void main() {\n" +
        "  vec4 c = texture2D(tex, cogl_tex_coord_in[0].st);\n" +
        `  vec2 p = abs(cogl_tex_coord_in[0].st * vec2(${w.toFixed(1)}, ${h.toFixed(1)}) - vec2(${(w / 2).toFixed(1)}, ${(h / 2).toFixed(1)}));\n` +
        `  vec2 q = max(p - vec2(${hx}, ${hy}) + vec2(${s.toFixed(2)}), 0.0) / ${s.toFixed(2)};\n` +
        "  float d = pow(pow(q.x, 3.0) + pow(q.y, 3.0), 1.0 / 3.0);\n" +
        `  float inside = min(min(${hx} - p.x, ${hy} - p.y) + 0.5, 1.0);\n` +
        `  float cov = clamp(min(inside, (1.0 - d) * ${s.toFixed(2)} + 0.5), 0.0, 1.0);\n` +
        "  cogl_color_out = c * cov;\n" +
        "}\n";
}

function ensure(actor) {
    let w = Math.round(actor.width), h = Math.round(actor.height);
    if (!box) {
        box = new Clutter.Actor({ name: "glassdeck-blur", clip_to_allocation: true, reactive: false });
        inner = new Clutter.Actor();
        box.add_child(inner);
        // if the box is ever destroyed under us: forget everything, start fresh
        box.connect("destroy", () => {
            box = inner = null;
            clones.clear();
            maskKey = "";
        });
    }
    // Not inside the window group: Muffin's get_window_actors() hands back every
    // child of it and other code (Cinnamon itself, other extensions) assumes each
    // is a window, so an odd actor there broke hot corners and auto-hide panels.
    // The stage level, just below the group the panel's window is in, is clean.
    let g = actor.get_parent();
    if (box.get_parent() !== global.stage || box.get_next_sibling() !== g) {
        if (box.get_parent())
            box.get_parent().remove_child(box);
        global.stage.insert_child_below(box, g);
    }
    let key = w + "x" + h + ":" + settings.inset + ":" + settings.radius + ":" + settings.blur;
    if (key !== maskKey) {
        maskKey = key;
        box.clear_effects();
        for (let i = 0; i < Math.max(1, settings.blur); i++)
            box.add_effect(new Clutter.BlurEffect());
        let fx = new Clutter.ShaderEffect({ shader_type: Clutter.ShaderType.FRAGMENT_SHADER });
        fx.set_shader_source(maskShader(w, h));
        box.add_effect_with_name("glassdeck-mask", fx);
    }
    box.set_position(actor.x, actor.y);
    box.set_size(w, h);
    keepInside(actor, w, h);
    box.show();
}

// The box is drawn above the shell's own things, and it reaches further than the
// panel (the shadow margin): never past the work area, or it paints the wallpaper
// over panels and screen frames there.
function keepInside(actor, w, h) {
    let cx = actor.x + w / 2, cy = actor.y + h / 2, space = global.workspace_manager.get_active_workspace();
    for (let i = 0; i < global.display.get_n_monitors(); i++) {
        let m = global.display.get_monitor_geometry(i);
        if (cx < m.x || cx >= m.x + m.width || cy < m.y || cy >= m.y + m.height)
            continue;
        let a = space.get_work_area_for_monitor(i);
        // a little inside it: the blur smears past the panel, and the panel keeps 8 px off the edges
        const KEEP = 6;
        let left = Math.max(0, a.x + KEEP - actor.x), top = Math.max(0, a.y + KEEP - actor.y);
        box.set_clip(left, top, Math.max(0, Math.min(w, a.x + a.width - KEEP - actor.x) - left),
                     Math.max(0, Math.min(h, a.y + a.height - KEEP - actor.y) - top));
        return;
    }
    box.remove_clip();
}

function sync() {
    if (!settings.on) { teardown(); return true; }
    let actor = panelActor();
    if (!actor) { if (box) box.hide(); return true; }
    ensure(actor);
    // one clone per other window + the desktop, positioned relative to the panel
    let seen = new Set();
    let sources = [];
    // the wallpaper, then every other window in stacking order
    for (let c of global.window_group.get_children())
        if ((typeof Meta.BackgroundActor === "function" && c instanceof Meta.BackgroundActor) ||     // Cinnamon 6.8 has no such type
            c.toString().indexOf("BackgroundActor") >= 0)
            sources.push(c);
    for (let c of global.get_window_actors())
        if (c !== actor && c.visible && c.mapped)
            sources.push(c);
    for (let src of sources) {
        seen.add(src);
        let cl = clones.get(src);
        if (!cl) {
            cl = new Clutter.Clone({ source: src });
            inner.add_child(cl);
            clones.set(src, cl);
        }
        cl.set_position(src.x - actor.x, src.y - actor.y);
        cl.set_size(src.width, src.height);
        cl.set_opacity(src.opacity);
    }
    for (let [src, cl] of clones)
        if (!seen.has(src)) { inner.remove_child(cl); cl.destroy(); clones.delete(src); }
    // stacking: same order as the real actors
    let prev = null;
    for (let src of sources) {
        let cl = clones.get(src);
        if (prev) inner.set_child_above_sibling(cl, prev); else inner.set_child_below_sibling(cl, null);
        prev = cl;
    }
    return true;
}

function teardown() {
    clones.clear();
    if (box) {
        let b = box;
        box = inner = null;      // the destroy handler resets the rest
        if (b.get_parent()) b.get_parent().remove_child(b);
        b.destroy();
    }
    maskKey = "";
}

function init(metadata) {}

function enable() {
    readSettings();
    let file = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_config_dir(), "glassdeck", "blur"]));
    monitor = file.monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
    monitor.connect("changed", readSettings);
    timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 50, () => { try { return sync(); } catch (e) { global.logError("glassdeck blur: " + e); return true; } });
}

function disable() {
    if (timer) GLib.source_remove(timer);
    timer = 0;
    if (monitor) monitor.cancel();
    monitor = null;
    teardown();
}
