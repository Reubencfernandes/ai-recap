# Draws the plugin icon, .claude-plugin/icon.png. Needs Pillow: python scripts/make_icon.py .claude-plugin/icon.png
import random, sys
from PIL import Image, ImageDraw

out = sys.argv[1]
S = 1024
random.seed(2026)
BG = "#a6e3ec"; INK = "#111111"
TOOLS = ["#e8825f", "#3ddc97", "#a98bff", "#f6c445", "#22d3ee", "#f472b6"]
FONT = {
 "2": ["01110","10001","00001","00010","00100","01000","11111"],
 "0": ["01110","10001","10001","10001","10001","10001","01110"],
 "6": ["00110","01000","10000","11110","10001","10001","01110"],
 "R": ["11110","10001","10001","11110","10100","10010","10001"],
 "E": ["11111","10000","10000","11110","10000","10000","11111"],
 "C": ["01110","10001","10000","10000","10000","10001","01110"],
 "A": ["01110","10001","10001","11111","10001","10001","10001"],
 "P": ["11110","10001","10001","11110","10000","10000","10000"],
}
img = Image.new("RGB", (S, S), BG)
d = ImageDraw.Draw(img)

def bold(rows):
    return ["".join("1" if (row[c] == "1" or (c > 0 and row[c - 1] == "1")) else "0" for c in range(5)) + row[4]
            for row in rows]

def cells(text, cell, gap=1):
    for i, ch in enumerate(text):
        for r, row in enumerate(bold(FONT[ch])):
            for c, bit in enumerate(row):
                if bit == "1":
                    yield i, i * (6 + gap) + c, r

def width(text, cell, gap=1):
    return (len(text) * 6 + (len(text) - 1) * gap) * cell

# faint scattered pixels in the background, like the recap's pixel art
g = 32
for y in range(0, S, g):
    for x in range(0, S, g):
        if random.random() < 0.08 and not (170 < y < 920 and 60 < x < 960):
            d.rectangle([x + 8, y + 8, x + g - 9, y + g - 9], fill=random.choice(TOOLS))

# "2026": each digit pixel is a 2x2 block of sub-pixels, mostly the digit's tool color
cell, sub = 32, 16
x0 = (S - width("2026", cell)) // 2; y0 = 212
shadow = 12
for i, cx, cy in cells("2026", cell):
    x, y = x0 + cx * cell, y0 + cy * cell
    d.rectangle([x + shadow, y + shadow, x + cell - 1 + shadow, y + cell - 1 + shadow], fill=INK)
for i, cx, cy in cells("2026", cell):
    x, y = x0 + cx * cell, y0 + cy * cell
    base = TOOLS[i]
    for sy in range(2):
        for sx in range(2):
            roll = random.random()
            col = base if roll < 0.85 else random.choice([t for t in TOOLS if t != base])
            d.rectangle([x + sx * sub, y + sy * sub, x + sx * sub + sub - 1, y + sy * sub + sub - 1], fill=col)

# "RECAP" in solid black pixels
cell2 = 24
x1 = (S - width("RECAP", cell2)) // 2; y1 = y0 + 7 * cell + 90
for i, cx, cy in cells("RECAP", cell2):
    x, y = x1 + cx * cell2, y1 + cy * cell2
    d.rectangle([x, y, x + cell2 - 1, y + cell2 - 1], fill=INK)

# a row of tool-colored pixels under the word, like the recap's legend
n = len(TOOLS); bw = 52; gap = 18
xs = (S - (n * bw + (n - 1) * gap)) // 2; yb = y1 + 7 * cell2 + 64
for k, col in enumerate(TOOLS):
    d.rectangle([xs + k * (bw + gap), yb, xs + k * (bw + gap) + bw - 1, yb + bw - 1], fill=col, outline=INK, width=4)

img.save(out)
img.resize((64, 64), Image.NEAREST).resize((256, 256), Image.NEAREST).save(out.replace(".png", "-small.png"))
print("saved", img.size)
