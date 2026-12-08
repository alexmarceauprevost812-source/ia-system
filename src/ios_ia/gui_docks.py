# SPDX-License-Identifier: MIT
"""Les deux docks du bureau ios-ia, dessinés sur le grand canevas du bureau.

* EdgeDock — le dock de LexOS Gamer (linux/dock.py) : seulement les icônes, rentrées à
  75 % dans le bord droit. La souris sur une icône la fait sortir au complet en 0,2 s, une à
  la fois, avec son nom dessous ; elle rentre quand la souris s'en va.
* FavDock — le dock des favoris d'OnionNav (onion_nav/home.py) : des ronds orange
  lumineux à gauche, cinq visibles, la roulette fait défiler, le nom apparaît dans une
  bulle au survol, et un rond « + » en pointillé pour ajouter.
"""
from __future__ import annotations

import math
import subprocess
import time

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # sans Pillow, le bureau garde le dock du bas
    Image = None
try:
    from PIL import ImageTk
except ImportError:  # Python sans tkinter : les images restent utilisables
    ImageTk = None

PEEK = 0.25
SLIDE_MS = 200
FRAME_MS = 16
ACCENT = (255, 122, 0, 255)

_FONTS: dict = {}


def font(size: int, bold: bool = True, symbols: bool = False):
    """Montserrat (police de la maquette) ; DejaVu pour les symboles (⚡ ✦ ▣), que Montserrat n'a pas."""
    key = (size, bold, symbols)
    if key not in _FONTS:
        found = None
        patterns = ("DejaVu Sans:bold",) if symbols else (
            ("Montserrat:weight=180", "DejaVu Sans:bold") if bold else ("DejaVu Sans",))
        for pattern in patterns:
            try:
                path = subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True,
                                      text=True, timeout=3).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                path = ""
            if pattern.startswith("Montserrat") and "ontserrat" not in path:
                continue
            try:
                found = ImageFont.truetype(path, size)
                break
            except (OSError, ValueError):
                continue
        if found is None:
            # Windows n'a ni fc-match ni DejaVu : Segoe UI Symbol pour ⋮ ⬇ ✦ (sinon « ▯ »).
            names = ("DejaVuSans-Bold.ttf", "seguisym.ttf", "segoeuib.ttf", "arialbd.ttf") if symbols \
                else ("DejaVuSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf")
            for name in names:
                try:
                    found = ImageFont.truetype(name, size)
                    break
                except OSError:
                    continue
        if found is None:
            try:
                found = ImageFont.load_default(size)
            except TypeError:
                found = ImageFont.load_default()
        _FONTS[key] = found
    return _FONTS[key]


def label_picture(text: str, size: int = 13):
    """Nom sous l'icône : blanc, contour sombre, lisible sur n'importe quel fond (LexOS Gamer)."""
    face = font(size)
    stroke = max(2, size // 6)
    box = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=face, stroke_width=stroke)
    picture = Image.new("RGBA", (box[2] - box[0] + 2, box[3] - box[1] + 2), (0, 0, 0, 0))
    ImageDraw.Draw(picture).text((1 - box[0], 1 - box[1]), text, font=face, fill=(255, 255, 255, 255),
                                 stroke_width=stroke, stroke_fill=(12, 13, 15, 235))
    return picture


ICON_COLORS = {
    "originale": None,
    "orange": ((40, 16, 0), (255, 122, 0), (255, 214, 170)),
    "bleu ciel": ((0, 22, 40), (56, 182, 255), (205, 238, 255)),
    "vert": ((0, 30, 10), (57, 255, 20), (210, 255, 200)),
    "violet": ((24, 0, 40), (176, 92, 255), (235, 215, 255)),
    "blanc": ((30, 30, 30), (200, 200, 200), (255, 255, 255)),
}


def tint(image, color: str):
    """Garde le dessin de l'icône (comme Ubuntu) mais dans une autre couleur."""
    colors = ICON_COLORS.get(color)
    if not colors:
        return image.convert("RGBA")
    from PIL import ImageOps

    image = image.convert("RGBA")
    gray = ImageOps.autocontrast(image.convert("L"))
    colored = ImageOps.colorize(gray, black=colors[0], mid=colors[1], white=colors[2]).convert("RGBA")
    colored.putalpha(image.getchannel("A"))
    return colored


def letter_tile(letter: str, size: int):
    """Icône de secours : tuile arrondie noire, contour orange, initiale."""
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((1, 1, size - 2, size - 2), size // 4, fill=(24, 18, 12, 255), outline=ACCENT,
                           width=max(2, size // 22))
    face = font(int(size * (0.46 if len(letter) < 2 else 0.36)), symbols=True)
    box = draw.textbbox((0, 0), letter, font=face)
    draw.text(((size - box[2] - box[0]) / 2, (size - box[3] - box[1]) / 2), letter, font=face,
              fill=(255, 178, 91, 255))
    return tile


def round_picture(glyph: str, size: int, hover: bool = False, filled: bool = False,
                  dashed: bool = False, image=None):
    """Rond OnionNav : fond noir, contour orange, halo ; agrandi et plus lumineux au survol."""
    pad = size // 2
    canvas = size + pad * 2
    picture = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    scale = 1.12 if hover else 1.0
    radius = size * scale / 2
    centre = canvas / 2
    if not dashed:
        glow = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((centre - radius - 2, centre - radius - 2, centre + radius + 2,
                                      centre + radius + 2), fill=(255, 122, 0, 200 if hover else 110))
        picture.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size * (0.28 if hover else 0.18))))
    draw = ImageDraw.Draw(picture)
    box = (centre - radius, centre - radius, centre + radius, centre + radius)
    draw.ellipse(box, fill=ACCENT if filled else (11, 11, 11, 255))
    if dashed:
        for start in range(0, 360, 30):
            draw.arc(box, start, start + 18, fill=ACCENT, width=2)
    else:
        draw.ellipse(box, outline=ACCENT, width=2)
    if image is not None:
        inner = int(size * scale * 0.62)
        icon = image.convert("RGBA").resize((inner, inner))
        picture.alpha_composite(icon, (int(centre - inner / 2), int(centre - inner / 2)))
    else:
        face = font(int(size * scale * (0.44 if len(glyph) < 2 else 0.34)), symbols=True)
        tbox = draw.textbbox((0, 0), glyph, font=face)
        draw.text((centre - (tbox[2] + tbox[0]) / 2, centre - (tbox[3] + tbox[1]) / 2), glyph, font=face,
                  fill=(0, 0, 0, 255) if filled else ACCENT)
    return picture


def tile_picture(image, size: int, hover: bool = False, glow: float = 1.0):
    """Tuile du dock des applis ouvertes : fond sombre arrondi, l'icône, et au
    survol un halo orange (comme la tuile du dock de LexOS)."""
    pad = size // 2
    canvas = size + pad * 2
    picture = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    scale = 1.12 if hover else 1.0
    half = size * scale / 2
    centre = canvas / 2
    if hover:
        halo = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        ImageDraw.Draw(halo).rounded_rectangle((centre - half - 3, centre - half - 3, centre + half + 3, centre + half + 3),
                                               int(size * 0.28), fill=(255, 122, 0, int(150 + 70 * glow)))
        picture.alpha_composite(halo.filter(ImageFilter.GaussianBlur(size * (0.18 + 0.12 * glow))))
    draw = ImageDraw.Draw(picture)
    draw.rounded_rectangle((centre - half, centre - half, centre + half, centre + half), int(size * scale * 0.26),
                           fill=(20, 20, 20, 255), outline=ACCENT if hover else (60, 60, 60, 255), width=2)
    inner = int(size * scale * 0.62)
    icon = image.convert("RGBA").resize((inner, inner))
    picture.alpha_composite(icon, (int(centre - inner / 2), int(centre - inner / 2)))
    return picture


def ease_out_back(t: float, s: float = 1.2) -> float:
    """Arrivée avec un léger rebond — cubic-bezier(.2,.9,.25,1.15) d'OnionNav."""
    t = max(0.0, min(1.0, t)) - 1
    return 1 + (s + 1) * t ** 3 + s * t ** 2


class WaveDock:
    """Une colonne d'icônes collée à un bord, qui en sort EN VAGUE — le clone des
    favoris d'OnionNav (onion_nav/home.py, .fav) :

    * au repos, les icônes sont rentrées dans le bord ;
    * la souris s'approche du bord : elles sortent UNE APRÈS L'AUTRE (28 ms d'écart,
      0,38 s chacune, léger rebond) ;
    * l'icône survolée grossit et « pulse » ; son nom apparaît dans une bulle
      (une petite fenêtre, pour ne jamais être coupée par la conversation) ;
    * la molette fait défiler d'une icône à la fois, en douceur.
    """

    STAGGER = 0.028
    DURATION = 0.38
    FRAME_MS = 16

    def __init__(self, canvas, root, side: str) -> None:
        self.canvas, self.root, self.side = canvas, root, side
        self.tag = f"wave-{side}"
        self.entries: list = []
        self.photos: dict = {}
        self.want_out = False
        self.t0 = 0.0
        self.start: list[float] = []
        self.scroll = 0.0
        self.scroll_target = 0
        self.hover: int | None = None
        self.job = None
        self.tip = None
        self.slots: list = []
        canvas.bind("<Motion>", self._motion, add="+")
        canvas.bind("<Leave>", lambda e: self._set_out(False), add="+")
        canvas.bind("<Button-1>", self._click, add="+")
        canvas.bind("<Button-3>", self._click_right, add="+")
        canvas.bind("<MouseWheel>", lambda e: self._wheel(e, 1 if e.delta < 0 else -1), add="+")
        canvas.bind("<Button-4>", lambda e: self._wheel(e, -1), add="+")
        canvas.bind("<Button-5>", lambda e: self._wheel(e, 1), add="+")

    # --- à fournir par chaque dock ---------------------------------------------------
    def picture(self, index: int, hover: bool, glow: float):
        raise NotImplementedError

    def hidden_x(self) -> float:
        raise NotImplementedError

    def out_x(self) -> float:
        raise NotImplementedError

    def in_zone(self, x: int) -> bool:
        raise NotImplementedError

    # --- placement -----------------------------------------------------------------------
    def configure(self, entries, edge: int, middle: int, size: int, step: int, visible: int, title: str) -> None:
        self.entries, self.edge, self.middle = entries, edge, middle
        self.size, self.step, self.visible, self.title = size, step, max(1, visible), title
        self.photos = {}
        self.start = [self.value(i) if i < len(self.start) else 0.0 for i in range(len(entries))]
        self.scroll_target = min(self.scroll_target, max(0, len(entries) - self.visible))
        self.draw()

    def value(self, index: int, now: float | None = None) -> float:
        """Où en est l'icône index : 0 rentrée, 1 sortie (un peu plus pendant le rebond)."""
        if index >= len(self.start):
            return 0.0
        now = time.monotonic() if now is None else now
        rank = max(0, index - int(self.scroll))
        local = (now - self.t0 - rank * self.STAGGER) / self.DURATION
        goal = 1.0 if self.want_out else 0.0
        return self.start[index] + (goal - self.start[index]) * ease_out_back(local)

    def _set_out(self, wanted: bool) -> None:
        if wanted == self.want_out:
            return
        now = time.monotonic()
        self.start = [self.value(i, now) for i in range(len(self.entries))]
        self.want_out, self.t0 = wanted, now
        if not wanted:
            self.hover = None
            self._hide_tip()
        self._kick()

    def _kick(self) -> None:
        if self.job is None:
            self.job = self.root.after(self.FRAME_MS, self._frame)

    def _frame(self) -> None:
        self.job = None
        try:
            self.draw()
        except Exception:  # noqa: BLE001 - canevas détruit (changement de mode)
            return
        now = time.monotonic()
        settling = now - self.t0 < self.DURATION + len(self.entries) * self.STAGGER + 0.05
        scrolling = abs(self.scroll - self.scroll_target) > 0.002
        if settling or scrolling or self.hover is not None:
            self.job = self.root.after(self.FRAME_MS if (settling or scrolling) else 60, self._frame)

    # --- dessin -------------------------------------------------------------------------
    def draw(self) -> None:
        c = self.canvas
        c.delete(self.tag)
        self.scroll += (self.scroll_target - self.scroll) * 0.22          # défilement doux
        if abs(self.scroll - self.scroll_target) < 0.002:
            self.scroll = float(self.scroll_target)
        self.slots = []
        now = time.monotonic()
        top = self.middle - (self.visible * self.step) / 2
        hidden, out = self.hidden_x(), self.out_x()
        any_out = False
        glow = 0.5 + 0.5 * math.sin(now * math.tau / 1.5)               # la pulsation (1,5 s)
        for index in range(len(self.entries)):
            row = index - self.scroll
            if row < -0.6 or row > self.visible - 0.4:
                continue
            v = self.value(index, now)
            any_out = any_out or v > 0.6
            x = hidden + (out - hidden) * v
            y = top + row * self.step + self.step / 2
            hovered = self.hover == index and v > 0.9
            photo = self._photo(index, hovered, glow if hovered else 0.0)
            c.create_image(x, y, image=photo, tags=self.tag)
            self.slots.append((index, x, y, self.size / 2 + 4))
        if any_out and self.title:
            tx = out - self.size / 2 if self.side == "left" else out + self.size / 2
            c.create_text(tx, top - 18, text=self.title, anchor="w" if self.side == "left" else "e",
                          fill="#FF7A00", font=("DejaVu Sans", 9, "bold"), tags=self.tag)
        if any_out and self.scroll_target > 0:
            c.create_text(out, top - 4, text="▲", fill="#FF7A00", font=("DejaVu Sans", 8), tags=self.tag)
        if any_out and self.scroll_target + self.visible < len(self.entries):
            c.create_text(out, top + self.visible * self.step + 6, text="▼", fill="#FF7A00",
                          font=("DejaVu Sans", 8), tags=self.tag)
        c.tag_raise(self.tag)

    def _photo(self, index: int, hover: bool, glow: float):
        key = (index, hover, round(glow, 1))
        if key not in self.photos:
            self.photos[key] = ImageTk.PhotoImage(self.picture(index, hover, glow))
        return self.photos[key]

    # --- souris -------------------------------------------------------------------------
    def _slot_at(self, x: int, y: int):
        for index, cx, cy, radius in self.slots:
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2:
                return index, cx, cy
        return None

    def _motion(self, event) -> None:
        if not self.entries:
            return
        self._set_out(self.in_zone(event.x))
        found = self._slot_at(event.x, event.y) if self.want_out else None
        index = found[0] if found else None
        if index != self.hover:
            self.hover = index
            self.canvas.configure(cursor="hand2" if index is not None else "")
            if found:
                self._show_tip(self.entries[index][0], found[1], found[2])
            else:
                self._hide_tip()
            self._kick()

    def _click(self, event) -> None:
        found = self._slot_at(event.x, event.y) if self.want_out else None
        if found:
            self._set_out(False)
            self.entries[found[0]][2]()

    def _click_right(self, event) -> None:
        found = self._slot_at(event.x, event.y) if self.want_out else None
        if found and len(self.entries[found[0]]) > 4 and self.entries[found[0]][4]:
            self.entries[found[0]][4]()

    def _wheel(self, event, direction: int) -> None:
        if not self.entries or not self.in_zone(event.x):
            return
        last = max(0, len(self.entries) - self.visible)
        new = min(last, max(0, self.scroll_target + direction))
        if new != self.scroll_target:
            self.scroll_target = new
            self.hover = None
            self._hide_tip()
            self._kick()

    # --- la bulle du nom : une petite fenêtre, jamais coupée --------------------------
    def _show_tip(self, text: str, x: float, y: float) -> None:
        import tkinter as tk

        if self.tip is None:
            self.tip = tk.Toplevel(self.root)
            self.tip.overrideredirect(True)
            self.tip.attributes("-topmost", True)
            self.tip.configure(bg="#FF7A00", padx=1, pady=1)
            self.tip_label = tk.Label(self.tip, bg="#080808", fg="#F4EEE8", font=("DejaVu Sans", 10),
                                      padx=12, pady=4)
            self.tip_label.pack()
        self.tip_label.configure(text=text[:60])
        self.tip.update_idletasks()
        root_x, root_y = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        w, h = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
        if self.side == "left":
            px = root_x + int(x + self.size * 0.62) + 10
        else:
            px = root_x + int(x - self.size * 0.62) - 10 - w
        self.tip.geometry(f"+{px}+{root_y + int(y) - h // 2}")
        self.tip.deiconify()
        self.tip.lift()

    def _hide_tip(self) -> None:
        if self.tip is not None:
            try:
                self.tip.withdraw()
            except Exception:  # noqa: BLE001
                pass


class FavDock(WaveDock):
    """Favoris à gauche : les ronds lumineux d'OnionNav, rentrés à 64 % dans le bord.
    entries : [(nom, glyphe, action, options)] — options : image, filled, dashed."""

    VISIBLE = 7

    def __init__(self, canvas, root) -> None:
        super().__init__(canvas, root, "left")

    def place(self, entries, left: int, middle: int, size: int = 58, title: str = "FAVORIS") -> None:
        height = self.canvas.winfo_height() or 800
        visible = max(3, min(self.VISIBLE, int((height - 220) // (size + 14))))
        wrapped = [(name, glyph, command, options, options.get("secondary")) for name, glyph, command, options in entries]
        self.configure(wrapped, left, middle, size, size + 14, visible, title)

    def picture(self, index: int, hover: bool, glow: float):
        _name, glyph, _command, options, _secondary = self.entries[index]
        return round_picture(glyph, self.size, hover=hover, filled=options.get("filled", False),
                             dashed=options.get("dashed", False), image=options.get("image"))

    def hidden_x(self) -> float:
        return self.edge + self.size * (0.5 - 0.64)       # 64 % dans le bord, comme .fav

    def out_x(self) -> float:
        return self.edge + self.size / 2 + 14

    def in_zone(self, x: int) -> bool:
        return x < self.edge + (self.size + 60 if self.want_out else self.size * 0.36 + 8)


class EdgeDock(WaveDock):
    """Applications ouvertes à droite (le dock de LexOS Gamer), même vague.
    entries : [(nom, image Pillow, action, clic droit)]."""

    VISIBLE = 8

    def __init__(self, canvas, root) -> None:
        super().__init__(canvas, root, "right")

    def place(self, entries, right: int, top: int, bottom: int, icon: int = 56, gap: int = 12,
              title: str = "") -> None:
        step = icon + gap + 6
        visible = max(3, min(self.VISIBLE, int((bottom - top - 60) // step)))
        wrapped = [(name, image, command, {}, secondary) for name, image, command, secondary in entries]
        self.configure(wrapped, right, (top + bottom) // 2, icon, step, visible, title)

    def picture(self, index: int, hover: bool, glow: float):
        return tile_picture(self.entries[index][1], self.size, hover=hover, glow=glow)

    def hidden_x(self) -> float:
        return self.edge - self.size * 0.25 + self.size / 2    # rentrée à 75 % (LexOS Gamer)

    def out_x(self) -> float:
        return self.edge - self.size / 2 - 16

    def in_zone(self, x: int) -> bool:
        return x > self.edge - (self.size + 60 if self.want_out else self.size * 0.25 + 10)
