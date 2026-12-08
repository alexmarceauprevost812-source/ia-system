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
            for name in ("DejaVuSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf"):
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


class EdgeDock:
    """Dock de LexOS Gamer sur le bord droit du canevas. entries : [(nom, image RGBA, action, clic droit)]."""

    def __init__(self, canvas, root) -> None:
        self.canvas, self.root = canvas, root
        self.items: list[dict] = []
        self.photos: list = []
        self.target = None
        self.job = None
        self.first = 0
        self.args = None
        canvas.bind("<MouseWheel>", lambda e: self._wheel(e, 1 if e.delta < 0 else -1), add="+")
        canvas.bind("<Button-4>", lambda e: self._wheel(e, -1), add="+")
        canvas.bind("<Button-5>", lambda e: self._wheel(e, 1), add="+")
        canvas.bind("<Motion>", self._motion, add="+")
        canvas.bind("<Leave>", lambda e: self._set_target(None), add="+")

    def place(self, entries, right: int, top: int, bottom: int, icon: int = 58, gap: int = 14,
              title: str = "") -> None:
        self.args = (entries, right, top, bottom, icon, gap, title)
        canvas = self.canvas
        canvas.delete("edgedock")
        self.photos, self.items = [], []
        heights = icon + 22
        self.visible = max(1, (bottom - top - 40) // (heights + gap))
        self.first = min(self.first, max(0, len(entries) - self.visible))
        shown = entries[self.first:self.first + self.visible]
        total = len(shown) * (heights + gap) - gap
        y = max(top + 20, top + (bottom - top - total) // 2)
        if title:
            canvas.create_text(right - 10, y - 22, text=title, anchor="e", fill="#FF7A00",
                               font=("DejaVu Sans", 9, "bold"), tags="edgedock")
        if self.first > 0:
            canvas.create_text(right - icon * PEEK / 2 - 4, y - 8, text="▲", fill="#FF7A00",
                               font=("DejaVu Sans", 9), tags="edgedock")
        if self.first + self.visible < len(entries):
            canvas.create_text(right - icon * PEEK / 2 - 4, y + total + 10, text="▼", fill="#FF7A00",
                               font=("DejaVu Sans", 9), tags="edgedock")
        for index, (name, image, command, secondary) in enumerate(shown):
            picture = image.convert("RGBA").resize((icon, icon))
            label = label_picture(name[:18])
            icon_photo, label_photo = ImageTk.PhotoImage(picture), ImageTk.PhotoImage(label)
            self.photos += [icon_photo, label_photo]
            tag = f"edgedock-{index}"
            hide = icon * (1 - PEEK)
            out_x = right - icon - 12
            item = {"y": y, "offset": hide, "hide": hide, "out_x": out_x, "icon": icon, "tag": tag,
                    "label_w": label.width}
            item["ids"] = (
                canvas.create_image(out_x + hide, y, image=icon_photo, anchor="nw", tags=("edgedock", tag)),
                canvas.create_image(right - 8, y + icon + 4, image=label_photo, anchor="ne",
                                    state="hidden", tags=("edgedock", tag)),
            )
            canvas.tag_bind(tag, "<Button-1>", lambda e, c=command: (self._set_target(None), c()))
            if secondary:
                canvas.tag_bind(tag, "<Button-3>", lambda e, c=secondary: c())
            self.items.append(item)
            y += heights + gap
        self.right, self.top, self.bottom = right, top, y
        canvas.tag_raise("edgedock")

    def _wheel(self, event, direction: int) -> None:
        if self.args is None or event.x < self.canvas.winfo_width() - 90:
            return
        entries = self.args[0]
        new = min(max(0, len(entries) - self.visible), max(0, self.first + direction))
        if new != self.first:
            self.first = new
            self.target = None
            self.place(*self.args)

    def _hovered(self, x: int, y: int):
        for item in self.items:
            visible_left = item["out_x"] + item["offset"] - 4
            if item["y"] <= y < item["y"] + item["icon"] + 22 and x >= visible_left:
                return item
        return None

    def _motion(self, event) -> None:
        self._set_target(self._hovered(event.x, event.y))

    def _set_target(self, item) -> None:
        if item is not self.target:
            self.target = item
            self.canvas.configure(cursor="hand2" if item else "")
            if self.job is None:
                self.job = self.root.after(FRAME_MS, self._animate)

    def _animate(self) -> None:
        self.job = None
        moving = False
        for item in self.items:
            goal = 0.0 if item is self.target else item["hide"]
            step = max(1.0, item["hide"] * FRAME_MS / SLIDE_MS)
            if item["offset"] != goal:
                item["offset"] = (max(goal, item["offset"] - step) if goal < item["offset"]
                                  else min(goal, item["offset"] + step))
                moving = True
            try:
                self.canvas.coords(item["ids"][0], item["out_x"] + round(item["offset"]), item["y"])
                self.canvas.itemconfigure(item["ids"][1],
                                          state="normal" if item["offset"] <= item["hide"] * 0.35 else "hidden")
            except Exception:  # noqa: BLE001 - canevas détruit (changement de mode)
                return
        if moving:
            self.job = self.root.after(FRAME_MS, self._animate)


class FavDock:
    """Favoris d'OnionNav à gauche. entries : [(nom, glyphe, action, options)]."""

    VISIBLE = 5

    def __init__(self, canvas, root) -> None:
        self.canvas, self.root = canvas, root
        self.first = 0
        self.entries: list = []
        self.photos: dict = {}
        self.hover = None
        self.out = 0.0          # 0 = rangé à 50 % dans le bord, 1 = sorti au complet
        self.want_out = False
        self.job = None
        self.slots: list = []
        canvas.bind("<Motion>", self._motion, add="+")
        canvas.bind("<Leave>", lambda e: self._set_out(False), add="+")
        canvas.bind("<Button-1>", self._click, add="+")
        canvas.bind("<MouseWheel>", self._wheel, add="+")
        canvas.bind("<Button-4>", lambda e: self._scroll(-1, e), add="+")
        canvas.bind("<Button-5>", lambda e: self._scroll(1, e), add="+")

    def place(self, entries, left: int, middle: int, size: int = 58, title: str = "IOS-IA") -> None:
        self.entries, self.left, self.middle, self.size, self.title = entries, left, middle, size, title
        self.first = min(self.first, max(0, len(entries) - self.VISIBLE))
        self.draw()

    def _photo(self, index: int, hover: bool):
        name, glyph, _, options = self.entries[index]
        key = (name, glyph, hover, self.size)
        if key not in self.photos:
            self.photos[key] = ImageTk.PhotoImage(round_picture(
                glyph, self.size, hover=hover, filled=options.get("filled", False),
                dashed=options.get("dashed", False), image=options.get("image")))
        return self.photos[key]

    def draw(self) -> None:
        canvas = self.canvas
        canvas.delete("favdock")
        step = self.size + 14
        shown = self.entries[self.first:self.first + self.VISIBLE]
        height = len(shown) * step
        top = self.middle - height // 2
        # Rangé : la moitié du rond est cachée dans le bord gauche ; sorti : tout le rond + 14 px.
        hidden_x = self.left
        out_x = self.left + self.size // 2 + 14
        x = round(hidden_x + (out_x - hidden_x) * self.out)
        if self.out > 0.6:
            canvas.create_text(x - self.size // 2, top - 34, text=self.title, anchor="w",
                               fill="#FF7A00", font=("DejaVu Sans", 10, "bold"), tags="favdock")
        if self.first > 0:
            canvas.create_text(x, top - 12, text="▲", fill="#FF7A00", font=("DejaVu Sans", 9), tags="favdock")
        if self.first + self.VISIBLE < len(self.entries):
            canvas.create_text(x, top + height + 4, text="▼", fill="#FF7A00", font=("DejaVu Sans", 9),
                               tags="favdock")
        self.slots = []
        for offset, (name, _glyph, command, _options) in enumerate(shown):
            index = self.first + offset
            y = top + offset * step + step // 2
            hovered = self.hover == index
            canvas.create_image(x, y, image=self._photo(index, hovered), tags="favdock")
            self.slots.append((index, x, y, self.size // 2 + 4))
            if hovered and self.out >= 1.0:  # bulle du nom, comme .fav-nom d'OnionNav
                text_id = canvas.create_text(x + self.size // 2 + 26, y, text=name, anchor="w",
                                             fill="#F4EEE8", font=("DejaVu Sans", 10), tags="favdock")
                x1, y1, x2, y2 = canvas.bbox(text_id)
                from .gui import round_rect
                pill = round_rect(canvas, x1 - 12, y1 - 6, x2 + 12, y2 + 6, 14, fill="#080808",
                                  outline="#FF7A00", width=1, tags="favdock")
                canvas.tag_lower(pill, text_id)
        canvas.tag_raise("favdock")

    def _slot_at(self, x: int, y: int):
        for index, cx, cy, radius in self.slots:
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2:
                return index
        return None

    def _motion(self, event) -> None:
        if self.entries:
            strip = self.size + 40 if self.want_out else self.size // 2 + 6
            self._set_out(event.x < self.left + strip)
            self._set_hover(self._slot_at(event.x, event.y) if self.out >= 0.5 else None)

    def _click(self, event) -> None:
        index = self._slot_at(event.x, event.y)
        if index is None or not self.entries:
            return
        self.hover = None
        self.want_out = False
        self.out = 0.0
        self.draw()
        self.entries[index][2]()

    def _set_out(self, wanted: bool) -> None:
        if wanted != self.want_out:
            self.want_out = wanted
            if not wanted:
                self.hover = None
            if self.job is None:
                self.job = self.root.after(FRAME_MS, self._animate)

    def _animate(self) -> None:
        self.job = None
        goal = 1.0 if self.want_out else 0.0
        step = FRAME_MS / SLIDE_MS
        self.out = min(goal, self.out + step) if goal > self.out else max(goal, self.out - step)
        try:
            self.draw()
        except Exception:  # noqa: BLE001 - canevas détruit
            return
        if self.out != goal:
            self.job = self.root.after(FRAME_MS, self._animate)

    def _set_hover(self, index) -> None:
        if index != self.hover:
            self.hover = index
            self.canvas.configure(cursor="hand2" if index is not None else "")
            if self.job is None:
                self.draw()

    def _inside(self, event) -> bool:
        return event.x < self.left + self.size + 60

    def _wheel(self, event) -> None:
        self._scroll(1 if event.delta < 0 else -1, event)

    def _scroll(self, direction: int, event) -> None:
        if not self.entries or not self._inside(event):
            return
        last = max(0, len(self.entries) - self.VISIBLE)
        new = min(last, max(0, self.first + direction))
        if new != self.first:
            self.first = new
            self.hover = None
            self.draw()
