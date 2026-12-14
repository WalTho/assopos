"""Génère assets/assopos.ico (ticket laiton sur fond vert encre). Usage : python tools/make_icon.py"""
import os
from PIL import Image, ImageDraw

S = 1024  # dessin en grand puis réduction (lissage)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.22), fill=(10, 17, 15, 255))
# ticket : rectangle laiton avec deux encoches sur les côtés
x0, y0, x1, y1 = int(S * .14), int(S * .27), int(S * .86), int(S * .73)
ticket = Image.new("RGBA", (S, S), (0, 0, 0, 0))
t = ImageDraw.Draw(ticket)
t.rounded_rectangle((x0, y0, x1, y1), radius=int(S * .06), fill=(217, 183, 121, 255))
r = int(S * .075)
cy = (y0 + y1) // 2
for cx in (x0, x1):
    t.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(0, 0, 0, 0))
# les encoches sont découpées (alpha 0)
mask = Image.new("L", (S, S), 255)
m = ImageDraw.Draw(mask)
for cx in (x0, x1):
    m.ellipse((cx - r, cy - r, cx + r, cy + r), fill=0)
ticket.putalpha(Image.composite(ticket.getchannel("A"), Image.new("L", (S, S), 0), mask))
img.alpha_composite(ticket)
# perforation pointillée
px = int(S * .64)
for y in range(y0 + int(S * .05), y1 - int(S * .03), int(S * .055)):
    d.rounded_rectangle((px - 9, y, px + 9, y + int(S * .028)), radius=9, fill=(10, 17, 15, 255))
# lignes de texte stylisées
for i, w in enumerate((.30, .22)):
    yy = int(S * (.43 + i * .09))
    d.rounded_rectangle((int(S * .24), yy, int(S * (.24 + w)), yy + int(S * .035)), radius=14, fill=(10, 17, 15, 255))
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "assopos.ico")
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("écrit", out)
