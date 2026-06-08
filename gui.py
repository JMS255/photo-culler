"""Photo Culler — GUI v2"""

import tkinter as tk
from tkinter import ttk, filedialog
import threading
import logging
import queue
import webbrowser
from pathlib import Path

import settings as app_settings

# ── Color palettes ─────────────────────────────────────────────────────────────

_LIGHT = {
    "bg":          "#FAF8F5",
    "card":        "#F2EEE8",
    "text":        "#2D2A26",
    "sub":         "#8A8580",
    "accent":      "#B87333",
    "btn":         "#EAE5DE",
    "btn_hover":   "#DDD7CE",
    "entry":       "#FFFFFF",
    "entry_fg":    "#2D2A26",
    "border":      "#DDD8D0",
    "log":         "#FDFBF8",
    "sep":         "#D8D3CC",
    "tag_deliver": "#2E7D32",
    "tag_maybe":   "#7A5C00",
    "tag_reject":  "#B71C1C",
    "tag_gemini":  "#5B4FCF",
    "tag_err":     "#C62828",
}

_DARK = {
    "bg":          "#1A1917",
    "card":        "#252320",
    "text":        "#E8E4DC",
    "sub":         "#7A7570",
    "accent":      "#C07F4A",
    "btn":         "#2E2B25",
    "btn_hover":   "#3A3730",
    "entry":       "#2C2926",
    "entry_fg":    "#E8E4DC",
    "border":      "#3A3733",
    "log":         "#141210",
    "sep":         "#333028",
    "tag_deliver": "#66BB6A",
    "tag_maybe":   "#FFB300",
    "tag_reject":  "#EF5350",
    "tag_gemini":  "#9575CD",
    "tag_err":     "#EF5350",
}


def _palette(dark: bool) -> dict:
    return _DARK if dark else _LIGHT


# ── Toggle switch ──────────────────────────────────────────────────────────────

class _Toggle(tk.Canvas):
    W, H = 46, 24

    def __init__(self, parent, on_change=None, value=False, bg="#FAF8F5"):
        super().__init__(parent, width=self.W, height=self.H,
                         bd=0, highlightthickness=0, bg=bg, cursor="hand2")
        self._on = value
        self._cb = on_change
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        track = "#C07F4A" if self._on else "#9A9590"
        self._rr(3, 3, self.W - 3, self.H - 3, 9, fill=track, outline="")
        x = self.W - 13 if self._on else 13
        self.create_oval(x - 8, 4, x + 8, self.H - 4, fill="white", outline="")

    def _rr(self, x1, y1, x2, y2, r, **kw):
        pts = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
               x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
               x1,y2, x1,y2-r, x1,y1+r, x1,y1]
        self.create_polygon(pts, smooth=True, **kw)

    def _click(self, _=None):
        self._on = not self._on
        self._draw()
        if self._cb:
            self._cb(self._on)

    def set(self, val: bool):
        if self._on != val:
            self._on = val
            self._draw()

    def set_bg(self, bg: str):
        self.configure(bg=bg)
        self._draw()


# ── Queue log handler ──────────────────────────────────────────────────────────

class _QHandler(logging.Handler):
    def __init__(self, q):
        super().__init__()
        self.q = q

    def emit(self, record):
        self.q.put(self.format(record))


# ── Main application ───────────────────────────────────────────────────────────

class PhotoCullerApp:
    VERSION  = "2.0"
    WEBSITE  = "https://craftifyle.business"
    FACEBOOK = "https://www.facebook.com/james.ignacio.483443"
    EMAIL    = "jamesignacio255@gmail.com"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Photo Culler")
        self.root.minsize(700, 680)
        self.root.resizable(True, True)

        self._dark       = app_settings.get("dark_mode", False)
        self._log_q      = queue.Queue()
        self._stop_event = threading.Event()
        self._all_widgets: list[tk.Widget] = []

        self.watch_var      = tk.StringVar(value=app_settings.get("last_watch",  ""))
        self.output_var     = tk.StringVar(value=app_settings.get("last_output", ""))
        self.threshold_var  = tk.IntVar(value=app_settings.get("threshold", 8))
        self.status_var     = tk.StringVar(value="Ready")
        self.gemini_key_var     = tk.StringVar(value=app_settings.get("gemini_api_key", ""))
        self.gemini_deliver_var = tk.BooleanVar(value=app_settings.get("gemini_review_deliver", False))
        self.gemini_maybe_var   = tk.BooleanVar(value=app_settings.get("gemini_review_maybe", True))
        self.gemini_model_var   = tk.StringVar(value=app_settings.get("gemini_model", "budget"))

        self._build_ui()
        self._attach_log()
        self._repaint()
        self._poll_log()

    # ── Build UI ───────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Header
        self._hdr = tk.Frame(self.root, height=54)
        self._hdr.pack(fill="x")
        self._hdr.pack_propagate(False)

        tk.Label(self._hdr, text="Photo Culler",
                 font=("Segoe UI", 15, "bold")).pack(side="left", padx=18, pady=10)
        tk.Label(self._hdr, text=f"v{self.VERSION}  ·  by James Ignacio",
                 font=("Segoe UI", 9)).pack(side="left")

        tog_frm = tk.Frame(self._hdr)
        tog_frm.pack(side="right", padx=18)
        tk.Label(tog_frm, text="☀", font=("Segoe UI Emoji", 13)).pack(side="left", padx=(0, 4))
        self._tog = _Toggle(tog_frm, on_change=self._set_dark, value=self._dark)
        self._tog.pack(side="left")
        tk.Label(tog_frm, text="🌙", font=("Segoe UI Emoji", 12)).pack(side="left", padx=(4, 0))

        self._hdr_sep = tk.Frame(self.root, height=1)
        self._hdr_sep.pack(fill="x")

        # Notebook
        self._nb = ttk.Notebook(self.root)
        self._nb.pack(fill="both", expand=True)

        self._pg_cull   = tk.Frame(self._nb)
        self._pg_gemini = tk.Frame(self._nb)
        self._pg_about  = tk.Frame(self._nb)
        self._nb.add(self._pg_cull,   text="   Cull   ")
        self._nb.add(self._pg_gemini, text="   Gemini AI   ")
        self._nb.add(self._pg_about,  text="   About   ")

        # Status bar
        self._sb = tk.Frame(self.root, height=26)
        self._sb.pack(fill="x", side="bottom")
        self._sb.pack_propagate(False)
        self._sb_lbl = tk.Label(self._sb, textvariable=self.status_var, font=("Segoe UI", 8), anchor="w")
        self._sb_lbl.pack(side="left", padx=12)
        tk.Label(self._sb, text="Originals are never deleted — photos are only copied.",
                 font=("Segoe UI", 8)).pack(side="right", padx=12)

        self._build_cull()
        self._build_gemini()
        self._build_about()

    # ── Cull tab ───────────────────────────────────────────────────────────────

    def _build_cull(self):
        p = self._pg_cull
        P = dict(padx=16, pady=6)

        # Folders card
        fc = self._card(p, "Folders")
        fc.pack(fill="x", **P)
        fc.columnconfigure(1, weight=1)
        self._row_entry(fc, 0, "Photos folder:", self.watch_var, self._pick_watch)
        self._row_entry(fc, 1, "Output folder:", self.output_var, self._pick_output)

        # Settings card
        sc = self._card(p, "Settings")
        sc.pack(fill="x", **P)
        tk.Label(sc, text="Burst threshold:", font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        sp = tk.Spinbox(sc, from_=1, to=20, textvariable=self.threshold_var,
                        width=5, font=("Segoe UI", 9), relief="flat")
        sp.grid(row=0, column=1, padx=10, sticky="w")
        tk.Label(sc, text="Lower = stricter  (default 8)",
                 font=("Segoe UI", 8)).grid(row=0, column=2, sticky="w")
        self._spinbox = sp

        # Legend card
        lc = self._card(p, "Output folders")
        lc.pack(fill="x", **P)
        self._legend_labels: list[tuple[tk.Label, str]] = []
        for i, (icon, key, desc) in enumerate([
            ("✓  deliver/",    "tag_deliver", "Client-ready — edit and send"),
            ("?  maybe/",      "tag_maybe",   "Borderline — quick look recommended"),
            ("✗  reject/",     "tag_reject",  "Technical failures (blur, dark, eyes closed…)"),
            ("   duplicates/", "sub",         "Burst extras"),
        ]):
            lbl = tk.Label(lc, text=icon, font=("Consolas", 9, "bold"))
            lbl.grid(row=i, column=0, sticky="w", padx=(0, 14), pady=1)
            self._legend_labels.append((lbl, key))
            tk.Label(lc, text=desc, font=("Segoe UI", 8)).grid(row=i, column=1, sticky="w")

        # Buttons
        bf = tk.Frame(p)
        bf.pack(fill="x", padx=16, pady=(4, 6))
        self.btn_start = self._btn(bf, "▶   Start Culling", self._start, accent=True, width=16)
        self.btn_start.pack(side="left")
        self.btn_stop = self._btn(bf, "■   Stop", self._stop, width=10)
        self.btn_stop.pack(side="left", padx=10)
        self.btn_stop.configure(state="disabled")

        self._prog = ttk.Progressbar(p, mode="indeterminate")
        self._prog.pack(fill="x", padx=16, pady=(0, 6))

        # Log
        lf = self._card(p, "Log")
        lf.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.log_txt = self._log_widget(lf)

    def _row_entry(self, parent, row, label, var, cmd):
        tk.Label(parent, text=label, font=("Segoe UI", 9)).grid(
            row=row, column=0, sticky="w", pady=3)
        e = tk.Entry(parent, textvariable=var, font=("Segoe UI", 9), relief="flat",
                     highlightthickness=1)
        e.grid(row=row, column=1, sticky="ew", padx=8)
        self._btn(parent, "Browse…", cmd).grid(row=row, column=2)
        return e

    # ── Gemini tab ─────────────────────────────────────────────────────────────

    def _build_gemini(self):
        p = self._pg_gemini
        P = dict(padx=16, pady=8)

        ic = self._card(p, "What Gemini AI does")
        ic.pack(fill="x", **P)
        tk.Label(ic, font=("Segoe UI", 9), justify="left", wraplength=540, text=(
            "After culling, Gemini Vision looks at your deliver/ and maybe/ folders and makes a second pass:\n"
            "  •  Photos in maybe/ that look client-ready → promoted to deliver/\n"
            "  •  Photos in deliver/ that look unusable → moved back to maybe/"
        )).pack(anchor="w", pady=4)

        kc = self._card(p, "API Key")
        kc.pack(fill="x", **P)
        kc.columnconfigure(1, weight=1)
        tk.Label(kc, text="Gemini API key:", font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        self._key_entry = tk.Entry(kc, textvariable=self.gemini_key_var, show="•",
                                   font=("Segoe UI", 9), relief="flat", highlightthickness=1)
        self._key_entry.grid(row=0, column=1, sticky="ew", padx=8)
        self._btn(kc, "Save", self._save_key, width=8).grid(row=0, column=2)
        tk.Label(kc, text="Get your free key at aistudio.google.com",
                 font=("Segoe UI", 8)).grid(row=1, column=1, sticky="w", padx=8, pady=(4, 0))

        oc = self._card(p, "Options")
        oc.pack(fill="x", **P)

        tk.Label(oc, text="Review:", font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        chk_f = tk.Frame(oc)
        chk_f.grid(row=0, column=1, sticky="w")
        self._chk_m = tk.Checkbutton(chk_f, text="maybe/  (recommended)",
                                     variable=self.gemini_maybe_var, font=("Segoe UI", 9))
        self._chk_m.pack(side="left")
        self._chk_d = tk.Checkbutton(chk_f, text="deliver/  (costs more)",
                                     variable=self.gemini_deliver_var, font=("Segoe UI", 9))
        self._chk_d.pack(side="left", padx=(14, 0))

        tk.Label(oc, text="Model:", font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w", pady=(8,0))
        model_f = tk.Frame(oc)
        model_f.grid(row=1, column=1, sticky="w", pady=(8,0))
        tk.Radiobutton(model_f, text="Budget  (gemini-1.5-flash-8b — ~4× cheaper, recommended)",
                       variable=self.gemini_model_var, value="budget",
                       font=("Segoe UI", 9)).pack(anchor="w")
        tk.Radiobutton(model_f, text="Standard  (gemini-2.5-flash — higher accuracy)",
                       variable=self.gemini_model_var, value="standard",
                       font=("Segoe UI", 9)).pack(anchor="w")

        self._cost_lbl = tk.Label(oc, text="", font=("Segoe UI", 8))
        self._cost_lbl.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6,0))

        for var in (self.gemini_deliver_var, self.gemini_maybe_var, self.gemini_model_var):
            var.trace_add("write", lambda *_: self._update_cost_estimate())

        self._btn_g = self._btn(p, "▶   Run AI Review Only", self._run_gemini_only, accent=True)
        self._btn_g.pack(anchor="w", padx=16, pady=(4, 2))
        tk.Label(p, text="Runs on the current output folder without re-analyzing photos.",
                 font=("Segoe UI", 8)).pack(anchor="w", padx=18)

        gf = self._card(p, "Gemini Log")
        gf.pack(fill="both", expand=True, **P)
        self.gem_txt = self._log_widget(gf)

    # ── About tab ──────────────────────────────────────────────────────────────

    def _build_about(self):
        p = self._pg_about
        c = tk.Frame(p)
        c.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(c, text="📷", font=("Segoe UI Emoji", 44)).pack(pady=(0, 8))
        tk.Label(c, text="Photo Culler", font=("Segoe UI", 22, "bold")).pack()
        tk.Label(c, text=f"Version {self.VERSION}", font=("Segoe UI", 10)).pack(pady=(2, 0))

        self._sep1 = tk.Frame(c, height=1, width=320)
        self._sep1.pack(pady=22)

        tk.Label(c, text="Made with ♥ by", font=("Segoe UI", 11)).pack()
        tk.Label(c, text="James Ignacio", font=("Segoe UI", 15, "bold")).pack(pady=(2, 0))
        tk.Label(c, text="Craftifyle", font=("Segoe UI", 11, "italic")).pack(pady=(2, 24))

        for text, url in [
            ("🌐  craftifyle.business",          self.WEBSITE),
            ("📘  facebook.com/james.ignacio",    self.FACEBOOK),
            (f"✉   {self.EMAIL}",                f"mailto:{self.EMAIL}"),
        ]:
            lbl = tk.Label(c, text=text, font=("Segoe UI", 10, "underline"), cursor="hand2")
            lbl.pack(pady=3)
            lbl.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
            lbl.bind("<Enter>", lambda e, l=lbl: l.configure(font=("Segoe UI", 10, "underline bold")))
            lbl.bind("<Leave>", lambda e, l=lbl: l.configure(font=("Segoe UI", 10, "underline")))

        self._sep2 = tk.Frame(c, height=1, width=320)
        self._sep2.pack(pady=22)

        tk.Label(c, text="Free to use. Share freely with fellow photographers. 📸",
                 font=("Segoe UI", 9)).pack()

        self._about_frame = c

    # ── Widget helpers ─────────────────────────────────────────────────────────

    def _card(self, parent, title):
        return tk.LabelFrame(parent, text=f"  {title}  ",
                             font=("Segoe UI", 9), relief="flat", bd=1,
                             padx=10, pady=8)

    def _btn(self, parent, text, cmd, accent=False, width=None):
        kw = dict(text=text, command=cmd, font=("Segoe UI", 9),
                  relief="flat", bd=0, padx=14, pady=7, cursor="hand2")
        if width:
            kw["width"] = width
        b = tk.Button(parent, **kw)
        b._accent = accent
        def _enter(_): b.configure(bg=self._p("btn_hover"))
        def _leave(_): b.configure(bg=self._p("accent") if accent else self._p("btn"))
        b.bind("<Enter>", _enter)
        b.bind("<Leave>", _leave)
        return b

    def _log_widget(self, parent) -> tk.Text:
        t = tk.Text(parent, font=("Consolas", 9), wrap="none",
                    state="disabled", relief="flat", bd=0)
        sb = tk.Scrollbar(parent, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        for tag, key in [("deliver","tag_deliver"), ("maybe","tag_maybe"),
                         ("reject","tag_reject"), ("gemini","tag_gemini"),
                         ("err","tag_err")]:
            t.tag_config(tag)
        t._scrollbar = sb
        return t

    def _p(self, key) -> str:
        return _palette(self._dark)[key]

    # ── Theme ──────────────────────────────────────────────────────────────────

    def _set_dark(self, is_dark: bool):
        self._dark = is_dark
        app_settings.set("dark_mode", is_dark)
        self._repaint()

    def _repaint(self):
        p = _palette(self._dark)
        bg   = p["bg"]
        card = p["card"]
        text = p["text"]
        sub  = p["sub"]
        acc  = p["accent"]
        btn  = p["btn"]
        ebg  = p["entry"]
        efg  = p["entry_fg"]
        bdr  = p["border"]
        log  = p["log"]
        sep  = p["sep"]

        self.root.configure(bg=bg)
        self._hdr.configure(bg=bg)
        self._hdr_sep.configure(bg=sep)
        self._sb.configure(bg=card)
        self._sb_lbl.configure(bg=card, fg=sub)

        # Header labels
        for child in self._hdr.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=bg, fg=text)

        # Toggle
        self._tog.set_bg(bg)

        # Notebook style
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TNotebook",       background=bg,   borderwidth=0)
        s.configure("TNotebook.Tab",   background=card, foreground=sub,
                    font=("Segoe UI", 9), padding=[14, 7])
        s.map("TNotebook.Tab",
              background=[("selected", bg)],
              foreground=[("selected", acc)])
        s.configure("TProgressbar", troughcolor=card, background=acc, borderwidth=0)

        # Status bar extra labels
        for child in self._sb.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=card, fg=sub)

        # Walk all tab pages
        for pg in (self._pg_cull, self._pg_gemini, self._pg_about):
            self._walk(pg, p)

        # Legend label colors
        for lbl, key in self._legend_labels:
            lbl.configure(fg=p[key], bg=bg)

        # About separators
        self._sep1.configure(bg=sep)
        self._sep2.configure(bg=sep)

        # Log tags
        for txt in (self.log_txt, self.gem_txt):
            txt.configure(bg=log, fg=text, insertbackground=efg,
                          selectbackground=acc)
            for tag, key in [("deliver","tag_deliver"), ("maybe","tag_maybe"),
                              ("reject","tag_reject"), ("gemini","tag_gemini"),
                              ("err","tag_err")]:
                txt.tag_config(tag, foreground=p[key])
            txt._scrollbar.configure(bg=card, troughcolor=bg, relief="flat")

        # Buttons
        for b in self._all_btns():
            is_acc = getattr(b, "_accent", False)
            b.configure(
                bg=acc if is_acc else btn,
                fg="white" if is_acc else text,
                activebackground=p["btn_hover"],
                activeforeground=text,
            )

    def _walk(self, widget, p):
        bg   = p["bg"]
        card = p["card"]
        text = p["text"]
        sub  = p["sub"]
        acc  = p["accent"]
        ebg  = p["entry"]
        efg  = p["entry_fg"]
        bdr  = p["border"]

        cls = widget.__class__.__name__
        try:
            if cls == "Frame":
                widget.configure(bg=bg)
            elif cls == "LabelFrame":
                widget.configure(bg=bg, fg=sub, highlightbackground=bdr)
            elif cls == "Label":
                font_str = str(widget.cget("font"))
                is_sub = '"8"' in font_str or " 8 " in font_str or font_str.endswith(" 8")
                widget.configure(bg=bg, fg=sub if is_sub else text)
            elif cls == "Entry":
                widget.configure(bg=ebg, fg=efg, insertbackground=efg, relief="flat",
                                 highlightbackground=bdr, highlightcolor=acc,
                                 highlightthickness=1)
            elif cls == "Spinbox":
                widget.configure(bg=ebg, fg=efg, buttonbackground=card,
                                 insertbackground=efg, relief="flat")
            elif cls == "Checkbutton":
                widget.configure(bg=bg, fg=text, activebackground=bg,
                                 selectcolor=card, activeforeground=text)
            elif cls == "_Toggle":
                widget.set_bg(bg)
        except tk.TclError:
            pass

        for child in widget.winfo_children():
            self._walk(child, p)

    def _all_btns(self):
        result = []
        def _collect(w):
            if isinstance(w, tk.Button):
                result.append(w)
            for c in w.winfo_children():
                _collect(c)
        _collect(self.root)
        return result

    # ── Pickers ────────────────────────────────────────────────────────────────

    def _pick_watch(self):
        folder = filedialog.askdirectory(title="Select your photos folder")
        if folder:
            self.watch_var.set(folder)
            app_settings.set("last_watch", folder)
            if not self.output_var.get():
                out = str(Path(folder).parent / (Path(folder).name + " - Culled"))
                self.output_var.set(out)

    def _pick_output(self):
        folder = filedialog.askdirectory(title="Select output folder")
        if folder:
            self.output_var.set(folder)
            app_settings.set("last_output", folder)

    def _save_key(self):
        app_settings.set("gemini_api_key",        self.gemini_key_var.get().strip())
        app_settings.set("gemini_review_deliver", self.gemini_deliver_var.get())
        app_settings.set("gemini_review_maybe",   self.gemini_maybe_var.get())
        app_settings.set("gemini_model",          self.gemini_model_var.get())
        self._write(self.gem_txt, "Settings saved.\n")
        self._update_cost_estimate()

    def _update_cost_estimate(self):
        output = self.output_var.get().strip()
        if not output or not Path(output).exists():
            self._cost_lbl.configure(text="")
            return
        try:
            from config import SUPPORTED_EXTENSIONS
            count = 0
            if self.gemini_maybe_var.get():
                maybe = Path(output) / "maybe"
                if maybe.exists():
                    count += sum(1 for p in maybe.iterdir()
                                 if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
            if self.gemini_deliver_var.get():
                deliver = Path(output) / "deliver"
                if deliver.exists():
                    count += sum(1 for p in deliver.iterdir()
                                 if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
            if count == 0:
                self._cost_lbl.configure(text="No photos found in selected folders.")
                return
            # ~$0.00006 per photo for budget, ~$0.00025 for standard (512px image)
            rate  = 0.00006 if self.gemini_model_var.get() == "budget" else 0.00025
            cost  = count * rate
            php   = cost * 56
            self._cost_lbl.configure(
                text=f"Estimated: {count} photos  ≈  ${cost:.4f} USD  /  ₱{php:.2f} PHP"
            )
        except Exception:
            self._cost_lbl.configure(text="")

    # ── Logging ────────────────────────────────────────────────────────────────

    def _attach_log(self):
        h = _QHandler(self._log_q)
        h.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(h)
        logging.getLogger().setLevel(logging.INFO)

    def _poll_log(self):
        while not self._log_q.empty():
            msg = self._log_q.get_nowait()
            tag = self._tag(msg)
            self._write(self.log_txt, msg + "\n", tag)
            if any(k in msg for k in ("Gemini", "gemini", "↑", "↓", "[GEMINI")):
                self._write(self.gem_txt, msg + "\n", "gemini")
        self.root.after(100, self._poll_log)

    @staticmethod
    def _tag(msg: str) -> str:
        if "✓" in msg or "deliver" in msg.lower():   return "deliver"
        if "?" in msg  or "maybe"   in msg.lower():  return "maybe"
        if "✗" in msg  or "reject"  in msg.lower():  return "reject"
        if any(k in msg for k in ("Gemini","gemini","↑","↓")): return "gemini"
        if "error" in msg.lower() or "Error" in msg: return "err"
        return ""

    def _write(self, widget: tk.Text, msg: str, tag: str = ""):
        widget.configure(state="normal")
        if tag:
            widget.insert(tk.END, msg, tag)
        else:
            widget.insert(tk.END, msg)
        widget.see(tk.END)
        widget.configure(state="disabled")

    # ── Culling ────────────────────────────────────────────────────────────────

    def _start(self):
        watch  = self.watch_var.get().strip()
        output = self.output_var.get().strip()
        if not watch or not Path(watch).exists():
            self._write(self.log_txt, "⚠  Photos folder not found.\n", "err"); return
        if not output:
            self._write(self.log_txt, "⚠  Please select an output folder.\n", "err"); return
        app_settings.set("last_watch",  watch)
        app_settings.set("last_output", output)
        app_settings.set("threshold",   self.threshold_var.get())
        self._stop_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self._prog.start(10)
        self.status_var.set("Running…")
        threading.Thread(
            target=self._worker,
            args=(watch, output, self.threshold_var.get(), self.gemini_key_var.get().strip()),
            daemon=True,
        ).start()

    def _stop(self):
        self._stop_event.set()
        self.status_var.set("Stopping…")

    def _worker(self, watch_dir, output_dir, threshold, gemini_key):
        try:
            from sorter import setup_output_folders, sort_image
            from analyzer import analyze_image
            from deduplicator import group_by_similarity
            from config import SUPPORTED_EXTENSIONS

            Path(watch_dir).mkdir(parents=True, exist_ok=True)
            setup_output_folders(output_dir)

            images = sorted(p for p in Path(watch_dir).iterdir()
                            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
            if not images:
                logging.info("No supported images found."); return

            total = len(images)
            logging.info("Found %d image(s) — analyzing...", total)

            scored = []
            for i, img in enumerate(images, 1):
                if self._stop_event.is_set():
                    logging.info("Stopped by user."); return
                self.root.after(0, lambda i=i: self.status_var.set(f"Analyzing {i} / {total}"))
                logging.info("[%d/%d]  %s", i, total, img.name)
                category, score, metrics = analyze_image(img)
                if category is None:
                    continue
                scored.append({"path": img, "category": category, "score": score, "metrics": metrics})

            logging.info("Grouping burst duplicates...")
            groups = group_by_similarity(scored, threshold=threshold)

            counts = {"deliver": 0, "maybe": 0, "reject": 0, "duplicates": 0}
            for group in groups:
                if self._stop_event.is_set(): break
                best = group[0]
                sort_image(best["path"], best["category"], output_dir, duplicate=False)
                icon = {"deliver": "✓", "maybe": "?", "reject": "✗"}.get(best["category"], " ")
                logging.info("[%s %s]  %s  score=%.2f  faces=%d",
                             icon, best["category"], best["path"].name,
                             best["score"], best["metrics"].get("face_count", 0))
                counts[best["category"]] += 1
                for dup in group[1:]:
                    sort_image(dup["path"], dup["category"], output_dir, duplicate=True)
                    counts["duplicates"] += 1

            logging.info("Culling done — ✓ deliver: %d   ? maybe: %d   ✗ reject: %d   duplicates: %d",
                         counts["deliver"], counts["maybe"], counts["reject"], counts["duplicates"])

            if gemini_key and not self._stop_event.is_set():
                logging.info("Starting Gemini AI review...")
                self.root.after(0, lambda: self.status_var.set("Gemini reviewing…"))
                self.root.after(0, lambda: self._nb.select(1))

                from gemini_reviewer import review_output
                g = review_output(
                    output_dir=output_dir, api_key=gemini_key,
                    review_deliver=self.gemini_deliver_var.get(),
                    review_maybe=self.gemini_maybe_var.get(),
                    model=self.gemini_model_var.get(),
                    stop_event=self._stop_event,
                    progress_cb=lambda i, t, f, n: self.root.after(
                        0, lambda: self.status_var.set(f"Gemini: {f}/ {i}/{t}")),
                )
                summary = (f"All done — ✓{counts['deliver']} deliver  ?{counts['maybe']} maybe  "
                           f"✗{counts['reject']} reject  |  "
                           f"Gemini: ↑{g['upgraded']} up  ↓{g['downgraded']} down  ✓{g['confirmed']} ok")
            else:
                summary = (f"Done — ✓ {counts['deliver']} deliver   ? {counts['maybe']} maybe   "
                           f"✗ {counts['reject']} reject   {counts['duplicates']} duplicates")

            logging.info(summary)
            self.root.after(0, lambda: self.status_var.set(summary))

        except Exception as exc:
            logging.error("Error: %s", exc, exc_info=True)
            self.root.after(0, lambda: self.status_var.set("Error — see log"))
        finally:
            self.root.after(0, self._done)

    def _done(self):
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self._prog.stop()

    # ── Gemini-only run ────────────────────────────────────────────────────────

    def _run_gemini_only(self):
        output = self.output_var.get().strip()
        key    = self.gemini_key_var.get().strip()
        if not output or not Path(output).exists():
            self._write(self.gem_txt, "⚠  Output folder not found.\n", "err"); return
        if not key:
            self._write(self.gem_txt, "⚠  No API key — save your key first.\n", "err"); return
        self._btn_g.configure(state="disabled")
        self._prog.start(10)
        self.status_var.set("Gemini reviewing…")
        threading.Thread(target=self._gemini_worker, args=(output, key), daemon=True).start()

    def _gemini_worker(self, output_dir, key):
        try:
            from gemini_reviewer import review_output
            g = review_output(
                output_dir=output_dir, api_key=key,
                review_deliver=self.gemini_deliver_var.get(),
                review_maybe=self.gemini_maybe_var.get(),
                model=self.gemini_model_var.get(),
                stop_event=self._stop_event,
                progress_cb=lambda i, t, f, n: self.root.after(
                    0, lambda: self.status_var.set(f"Gemini: {f}/ {i}/{t}")),
            )
            summary = (f"Gemini done — ↑{g['upgraded']} upgraded  "
                       f"↓{g['downgraded']} downgraded  ✓{g['confirmed']} confirmed")
            logging.info(summary)
            self.root.after(0, lambda: self.status_var.set(summary))
        except Exception as exc:
            logging.error("Gemini error: %s", exc, exc_info=True)
            self.root.after(0, lambda: self.status_var.set("Error — see log"))
        finally:
            self.root.after(0, lambda: (self._btn_g.configure(state="normal"), self._prog.stop()))


def main():
    root = tk.Tk()
    PhotoCullerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
