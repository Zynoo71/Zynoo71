import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, ImageEnhance, ImageOps

W, H = 800, 540
FONT = "tools/fusion-pixel-12px-monospaced-zh_hans.ttf"
BG    = (8, 22, 8)
BEZEL = (24, 30, 24)
LABEL = (200, 255, 170)
VALUE = (120, 245, 120)
DIM   = (60, 130, 60)
ART   = (150, 250, 140)

LINES = [
    ("Name:",      "Zynoo"),
    ("Uptime:",    "forever, 0 reboots"),
    ("Shell:",     "zsh (47 unused plugins)"),
    ("Memory:",    "99% used, 1% for names"),
    ("Languages:", "Python, TS, Go, Bash"),
    ("Skills:",    "Approve, Accept all,\nYes, Yes, Yes"),
    ("Motto:",     "while (true) {\n  believe();\n}"),
]
PALETTE = [(180,60,60),(80,200,80),(220,200,70),(70,110,220),(190,80,190),(70,190,200),(200,200,200),(100,100,100)]

DAYS  = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# weekly quota at the END of each day; all four are used in parallel at different rates.
# Everything is gone by Friday night, Saturday is dead, Sunday is rest and staggered reset.
CLAUDE = [65, 30,  0,  0, 0, 0, 0]
CODEX  = [80, 55, 25,  0, 0, 0, 0]
GROK   = [85, 65, 45, 20, 0, 0, 0]
AGY    = [90, 75, 55, 30, 0, 0, 0]
QUOTAS = (CLAUDE, CODEX, GROK, AGY)

RESET_FRAMES = 5                           # last frames of Sunday: staggered arcade refill
FRIDAY_ERR = "429 Too Many Requests"
SATURDAY   = ("claude", "weekly limit reached ¯\\_(ツ)_/¯")        # quota is gone, shrug
SUNDAY     = ("yes",    lambda k: " ".join("y" * (2 * k + 2)))     # real command, prints y forever
COMMANDS   = [
    "claude --dangerously-skip-permissions",
    "codex --dangerously-bypass-approvals-and-sandbox",
    "grok --permission-mode bypassPermissions",
    "agy --dangerously-skip-permissions",
]

FPS_MS = 120
TRANSITION, HOLD = 6, 7                    # 13 frames per day (91 frames / ~10.9s per loop)
PER_DAY = TRANSITION + HOLD
ZERO_FRAME = 5 * PER_DAY - 1               # last frame of Friday: all quotas hit 0%
SAT_START  = 5 * PER_DAY
SUN_START  = 6 * PER_DAY
RESET_START = 7 * PER_DAY - RESET_FRAMES

# ---------- timelines ----------
def bar_timeline():
    """Per frame: (day, (claude, codex, grok, agy), productivity, is_reset)."""
    t = []
    for d in range(len(DAYS)):
        start = [q[d - 1] if d else 100 for q in QUOTAS]
        end   = [q[d] for q in QUOTAS]
        for k in range(PER_DAY):
            f = k / (PER_DAY - 1)
            vals = [a + (b - a) * f for a, b in zip(start, end)]
            is_reset = False
            if d == len(DAYS) - 1 and k >= PER_DAY - RESET_FRAMES:
                # staggered cascade refill: Claude -> Codex -> Grok -> AGY
                r = k - (PER_DAY - RESET_FRAMES)
                vals = [min(100.0, max(0.0, (r - idx + 1) * 50.0)) for idx in range(len(QUOTAS))]
                is_reset = True
            prod = 100 if max(vals) > 0 else 0
            t.append((d, vals, prod, is_reset))
    return t

def type_cmd(cmd, hold, output=None, cps=5):
    """Frames of (typed, cursor_on, output_line). With output, the command 'runs' for `hold` frames."""
    t = [(cmd[:i], True, "") for i in range(0, len(cmd) + cps, cps)]
    if output is None:
        t += [(cmd, (k // 3) % 2 == 0, "") for k in range(hold)]
        t.append(("", True, ""))
    else:
        t += [(cmd, False, output(k) if callable(output) else output) for k in range(hold)]
    return t

def idle(n):
    return [("", (k // 3) % 2 == 0, "") for k in range(n)]

def typing_timeline():
    """Mon-Fri: four bypass commands + 429 flash as quotas die. Sat: shrug. Sun: yes."""
    t = []
    for cmd in COMMANDS[:-1]:
        t += type_cmd(cmd, 4, cps=5)
    # last weekday command stays on screen and hits 429 right as quotas reach 0%
    last_cmd = COMMANDS[-1]
    t += [(last_cmd[:i], True, "") for i in range(0, len(last_cmd) + 5, 5)]
    rem = PER_DAY * 5 - len(t)
    assert rem >= 4, f"weekday typing overflow, rem={rem}"
    err_frames = 4
    t += [(last_cmd, (k // 3) % 2 == 0, "") for k in range(rem - err_frames)]
    t += [(last_cmd, False, FRIDAY_ERR) for _ in range(err_frames)]
    assert len(t) == PER_DAY * 5, len(t)
    sat = type_cmd(SATURDAY[0], PER_DAY, SATURDAY[1], cps=4); t += sat[:PER_DAY]
    sun = type_cmd(SUNDAY[0],   PER_DAY, SUNDAY[1],   cps=4); t += sun[:PER_DAY]
    assert len(t) == PER_DAY * 7, len(t)
    return t

# ---------- avatar -> block art ----------
def remove_bubble_rgb(im):
    """Cleanly paint out the static pink bubblegum in 400x400 RGB space before block_art()."""
    px = im.load()
    pink = set()
    for y in range(178, 248):
        for x in range(64, 148):
            r, g, b = px[x, y]
            if (r > 175 and b > g + 4 and r - g > 25) or \
               (80 <= x <= 105 and 188 <= y <= 208 and r > 225 and g > 215 and b > 210):
                pink.add((x, y))

    def cheek_x(y):
        t = (y - 185) / (240 - 185)
        return 106 + 5 * t + 11 * (t ** 2)

    def in_left_lens(x, y):
        return ((x - 114) / 34.0) ** 2 + ((y - 159) / 31.0) ** 2 <= 1.0

    bubble_mask = set()
    for x, y in pink:
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                if dx * dx + dy * dy <= 64:
                    nx, ny = x + dx, y + dy
                    if 58 <= nx <= 154 and 176 <= ny <= 254:
                        bubble_mask.add((nx, ny))

    out = im.copy()
    opx = out.load()
    BG_C, SKIN_C, LENS_C, OUTLINE_C = (224, 228, 231), (246, 198, 175), (62, 69, 86), (22, 18, 18)
    for x, y in bubble_mask:
        if in_left_lens(x, y) and y <= 188:
            if (x, y) in pink:
                opx[x, y] = LENS_C
            continue
        if y >= 239 and x >= cheek_x(y) - 2:
            continue
        opx[x, y] = BG_C if x < cheek_x(y) else SKIN_C

    d = ImageDraw.Draw(out)
    d.line([(cheek_x(y), y) for y in range(185, 242, 2)], fill=OUTLINE_C, width=4)
    d.arc([114 - 34, 159 - 31, 114 + 34, 159 + 31], start=70, end=145, fill=OUTLINE_C, width=4)
    d.line([(132, 217), (140, 218), (147, 216)], fill=OUTLINE_C, width=3)
    return out

def block_art(path, cols, rows, clean_bubble=False):
    im = Image.open(path).convert("RGB")
    if clean_bubble:
        im = remove_bubble_rgb(im)
    ff = im.copy()
    for pt in [(1,1),(im.width-2,1),(1,im.height-2),(im.width-2,im.height-2)]:
        ImageDraw.floodfill(ff, pt, (255,0,255), thresh=45)
    mask = Image.new("L", im.size, 0)
    px = ff.load(); mp = mask.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x,y] == (255,0,255): mp[x,y] = 255
    gray = ImageOps.autocontrast(im.convert("L"), cutoff=2)
    edges = gray.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    # smooth knit texture so the hat reads as one shape, and lift shadowed midtones
    gray = gray.filter(ImageFilter.GaussianBlur(2.5)).point(lambda v: int(255 * (v / 255) ** 0.7))
    g = gray.resize((cols, rows), Image.BOX).load()
    m = mask.resize((cols, rows), Image.BOX).load()
    e = edges.resize((cols, rows), Image.BOX).load()
    grid = []
    for y in range(rows):
        row = []
        for x in range(cols):
            if m[x,y] > 200: row.append(0); continue
            L = g[x,y]
            lv = 4 if L > 200 else 3 if L > 150 else 2 if L > 90 else 1
            if e[x,y] > 160: lv = max(1, lv - 1)
            row.append(lv)
        grid.append(row)
    return grid

def draw_cell(px, x0, y0, level, cw, ch, color):
    for y in range(ch - 1):
        for x in range(cw - 1):
            on = (level == 4) or \
                 (level == 3 and not (x % 2 == 1 and y % 2 == 1)) or \
                 (level == 2 and (x + y) % 2 == 0) or \
                 (level == 1 and x % 2 == 0 and y % 2 == 0)
            if on: px[x0 + x, y0 + y] = color

# ---------- static layer (art) ----------
CW, CH, COLS, ROWS = 5, 10, 84, 42
AX, AY = 30, 36
GRID = block_art("tools/avatar.png", COLS, ROWS, clean_bubble=True)

# sunglasses lenses as ellipses in grid cells: (cx, cy, rx, ry)
LENSES = [(26.5, 17.5, 3.5, 2.3), (41.0, 18.0, 6.5, 2.8)]
POP_START = ZERO_FRAME                     # bubble pops right as all quotas hit 0%
POP_LEN   = 4
GLINT_START, GLINT_IN, GLINT_HOLD, GLINT_OUT = SAT_START + 2, 3, 5, 3

def lens_cells():
    cells = []
    for cx, cy, rx, ry in LENSES:
        for y in range(int(cy - ry), int(cy + ry) + 2):
            for x in range(int(cx - rx), int(cx + rx) + 2):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    cells.append((x, y))
    return cells
LENS = lens_cells()
_d = [x + y for x, y in LENS]; D0, D1 = min(_d), max(_d)

def glint_levels(frame):
    """Conan-style flash: diagonal sweep in, hold bright, sweep out. Returns {cell: level} or {}."""
    t = frame - GLINT_START
    if not (0 <= t < GLINT_IN + GLINT_HOLD + GLINT_OUT): return {}
    out = {}
    for x, y in LENS:
        pos = (x + y - D0) / max(1, D1 - D0)
        if t < GLINT_IN:                 lit = pos <= (t + 1) / GLINT_IN
        elif t < GLINT_IN + GLINT_HOLD:  lit = True
        else:                            lit = pos >= (t - GLINT_IN - GLINT_HOLD + 1) / GLINT_OUT
        if lit:
            # one thin unlit diagonal line keeps it reading as a reflection, not a blank patch
            out[(x, y)] = 2 if abs(pos - 0.62) < 0.05 else 4
    return out

# ---------- dynamic bubblegum ----------
MOUTH_X, MOUTH_Y = 29.0, 22.3
# radial burst vectors (dx, dy) in grid units (note CW=5, CH=10 so dx ~ 2*dy for circular burst)
POP_RAYS = [
    (-1.0,  0.0), (-0.85, -0.55), (-0.4, -0.9), ( 0.25, -0.85),
    (-0.9,  0.45), (-0.45,  0.85), ( 0.2,  0.8), (-0.65, -0.2),
    (-0.75, 0.25), (-0.15, -0.65), (-0.2, 0.65),
]

def draw_bubble_circle(out, scale):
    """Fill a shaded pixel-art bubblegum anchored at the mouth."""
    rx = 7.2 * scale
    ry = 3.55 * scale
    cx = MOUTH_X - rx + 0.5
    cy = MOUTH_Y
    for y in range(max(0, int(cy - ry - 1)), min(ROWS, int(cy + ry + 2))):
        for x in range(max(0, int(cx - rx - 1)), min(COLS, int(cx + rx + 2))):
            d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            if d <= 1.0:
                # specular highlight upper-left, bright body, subtle rim outline
                hd = ((x - (cx - 0.32 * rx)) / max(0.8, 0.34 * rx)) ** 2 + \
                     ((y - (cy - 0.30 * ry)) / max(0.6, 0.34 * ry)) ** 2
                if d > 0.76:
                    lv = 2 if (x - cx) + 2 * (y - cy) < 0 else 1
                elif hd <= 1.0:
                    lv = 4
                elif (x - cx) + 2 * (y - cy) < 0.25 * rx:
                    lv = 4
                else:
                    lv = 3
                out[(x, y)] = lv

def bubble_levels(frame):
    """Bubble inflates Mon->Fri, pops as quota hits 0%, stays gone Sat/Sun, re-inflates on reset."""
    out = {}
    if frame < POP_START:
        # grow across Mon->Fri in crisp steps (keeps GIF frame diffs compact while looking lively)
        step = frame // 4
        max_step = max(1, (POP_START - 1) // 4)
        prog = step / max_step
        scale = 0.56 + 0.58 * (prog ** 1.15)
        draw_bubble_circle(out, scale)
    elif frame < POP_START + POP_LEN:
        t = frame - POP_START
        cx, cy = MOUTH_X - 7.5, MOUTH_Y
        if t == 0:
            # bright comic starburst flash (filled bright core + jagged rays, never a dark hollow hole)
            for dx, dy in POP_RAYS:
                for step in (0.35, 0.7, 1.05, 1.35):
                    px = int(round(cx + dx * 6.8 * step))
                    py = int(round(cy + dy * 3.3 * step))
                    if 0 <= px < COLS and 0 <= py < ROWS:
                        out[(px, py)] = 4 if step <= 1.05 else 3
            # bright core flash
            for dy in range(-2, 3):
                for dx in range(-4, 5):
                    if (dx / 4.2) ** 2 + (dy / 2.1) ** 2 <= 1.0:
                        px, py = int(round(cx + dx)), int(round(cy + dy))
                        if 0 <= px < COLS and 0 <= py < ROWS:
                            out[(px, py)] = 4
        else:
            # radial pixel splatter flying outward & falling slightly with gravity
            dist = 0.85 + 0.35 * t
            grav = 0.30 * (t - 1)
            lv = max(1, 5 - t)
            for idx, (dx, dy) in enumerate(POP_RAYS):
                if t == 3 and idx % 2 == 1:
                    continue
                px = int(round(cx + dx * 8.2 * dist))
                py = int(round(cy + dy * 4.0 * dist + grav))
                if 0 <= px < COLS and 0 <= py < ROWS:
                    out[(px, py)] = lv
                if t == 1 and idx < 7:
                    px2 = int(round(cx + dx * 5.2 * dist))
                    py2 = int(round(cy + dy * 2.5 * dist))
                    if 0 <= px2 < COLS and 0 <= py2 < ROWS:
                        out[(px2, py2)] = 3
    elif frame >= RESET_START:
        # re-inflate smoothly during Sunday reset so the loop joins frame 0 cleanly
        r = frame - RESET_START
        scale = 0.22 + 0.36 * ((r + 1) / RESET_FRAMES)
        draw_bubble_circle(out, scale)
    return out

def draw_art(im, frame=0):
    px = im.load()
    b = bubble_levels(frame)
    g = glint_levels(frame)
    for y, row in enumerate(GRID):
        for x, lv in enumerate(row):
            if (x, y) in b:
                lv = b[(x, y)]
            if (x, y) in g:
                lv = g[(x, y)]
            if lv:
                draw_cell(px, AX + x * CW, AY + y * CH, lv, CW, CH, ART)

# ---------- right column ----------
RX, LH = 470, 22

def draw_bar(d, x, y, pct, note=""):
    seg, gap, n = 8, 1, 10
    filled = round(pct / 10)
    for i in range(n):
        c = VALUE if i < filled else (30, 60, 30)
        d.rectangle([x + i*(seg+gap), y + 4, x + i*(seg+gap) + seg - 1, y + 16], fill=c)
    tx = x + n*(seg+gap) + 8
    d.text((tx, y), f"{int(round(pct)):3d}%", font=F18, fill=VALUE)
    if note: d.text((tx + 40, y), note, font=F18, fill=DIM)

def draw_right(d, day, vals, prod, is_reset):
    # measure total height to center against art
    n_lines = sum(v.count("\n") + 1 for _, v in LINES)
    total = n_lines * LH + 10 + LH + (len(QUOTAS) + 2) * LH + 10 + 14
    art_h = ROWS * CH
    y = AY + (art_h - total) // 2
    for label, value in LINES:
        d.text((RX, y), label, font=F18, fill=LABEL)
        for i, part in enumerate(value.split("\n")):
            d.text((RX + 99, y + i * LH), part, font=F18, fill=VALUE)
        y += LH * (value.count("\n") + 1)
    y += 10
    # week strip
    x = RX
    for i, name in enumerate(DAYS):
        cur = i == day
        d.text((x, y), name, font=F18, fill=LABEL if cur else DIM)
        if cur: d.line([x, y + 20, x + 27, y + 20], fill=LABEL, width=2)
        x += 40
    y += LH
    # bars
    bx = RX + 135
    for name, pct in zip(("Claude weekly:", "Codex weekly:", "Grok weekly:", "AGY weekly:"), vals):
        d.text((RX, y), name, font=F18, fill=LABEL)
        draw_bar(d, bx, y, pct)
        y += LH
    d.text((RX, y), "Productivity:", font=F18, fill=LABEL)
    draw_bar(d, bx, y, prod)
    y += LH
    # formula line: deadpan status change on Saturday when completely out of quota
    if prod == 0 and day == 5:
        formula = "// touching grass..."
    elif prod == 0 and day == 6 and not is_reset:
        formula = "// muscle memory..."
    else:
        formula = "= any(quota) ? 100 : 0"
    d.text((RX, y), formula, font=F18, fill=DIM)
    y += LH
    y += 10
    for i, c in enumerate(PALETTE):
        d.rectangle([RX + i*26, y, RX + i*26 + 24, y + 12], fill=c)

def draw_prompt(d, typed, cursor_on, output=""):
    y = H - 76
    prompt = "zynoo@mbp$ " + typed
    d.text((40, y), prompt, font=F18, fill=VALUE)
    if output:
        d.text((40, y + 22), output, font=F18, fill=VALUE)
    if cursor_on:
        cx = 40 + d.textlength(prompt, font=F18)
        d.rectangle([cx, y, cx + 9, y + 18], fill=VALUE)

# ---------- CRT post (deterministic, so frames diff cleanly) ----------
def make_layer(kind):
    if kind == "scan":
        sl = Image.new("L", (W, H), 255); sp = sl.load()
        for y in range(H):
            v = 255 if y % 4 in (1, 2) else (140 if y % 4 == 0 else 200)
            for x in range(W): sp[x, y] = v
        return Image.merge("RGB", (sl, sl, sl))
    vg = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vg).ellipse([-W*0.15, -H*0.25, W*1.15, H*1.25], fill=255)
    vg = vg.filter(ImageFilter.GaussianBlur(90))
    vg = ImageChops.add(vg, Image.new("L", (W, H), 70))
    return Image.merge("RGB", (vg, vg, vg))

SCAN, VIG = make_layer("scan"), make_layer("vig")
MASK = Image.new("L", (W, H), 0)
ImageDraw.Draw(MASK).rounded_rectangle([14, 14, W-15, H-15], radius=28, fill=255)

def apply_glitch(im, phase):
    """Brief CRT horizontal sync tear when productivity drops to 0%."""
    out = im.copy()
    bands = [
        (72,  104,  8),
        (188, 232, -10),
        (316, 356,  7),
        (456, 504, -6),
    ] if phase == 0 else [
        (120, 152, -5),
        (244, 276,  6),
        (376, 408, -4),
    ]
    for y0, y1, dx in bands:
        strip = im.crop((0, y0, W, y1))
        out.paste(strip, (dx, y0))
    return out

def draw_bezel_led(out, day, prod, is_reset, frame):
    """Tiny CRT power/status LED embedded in the bottom-right bezel."""
    d = ImageDraw.Draw(out)
    lx, ly = W - 62, H - 10
    if is_reset:
        core, halo = (90, 245, 110), (35, 95, 45)
    elif prod > 0:
        # steady green with subtle activity flutter
        bright = (frame % 7) != 0
        core = (80, 220, 90) if bright else (55, 165, 65)
        halo = (32, 75, 36)
    elif day in (4, 5):
        # Friday 0% cliff & Saturday: slow blinking alert red
        on = (frame // 3) % 2 == 0
        core = (220, 65, 60) if on else (75, 32, 32)
        halo = (85, 34, 34) if on else BEZEL
    else:
        # Sunday idle: slow blinking amber
        on = (frame // 3) % 2 == 0
        core = (220, 195, 70) if on else (75, 68, 34)
        halo = (80, 72, 34) if on else BEZEL
    d.rectangle([lx - 2, ly - 2, lx + 11, ly + 5], fill=halo)
    d.rectangle([lx, ly, lx + 9, ly + 3], fill=core)

def crt(im, day, prod, is_reset, frame, glitch_phase=None):
    if glitch_phase is not None:
        im = apply_glitch(im, glitch_phase)
    glow = ImageEnhance.Brightness(im.filter(ImageFilter.GaussianBlur(5))).enhance(0.8)
    im = ImageChops.add(im, glow)
    im = ImageChops.multiply(im, SCAN)
    im = ImageChops.multiply(im, VIG)
    out = Image.new("RGB", (W, H), BEZEL)
    out.paste(im, (0, 0), MASK)
    draw_bezel_led(out, day, prod, is_reset, frame)
    return out

# ---------- render ----------
F18 = ImageFont.truetype(FONT, 18)
bars, typing = bar_timeline(), typing_timeline()
N = len(bars)                              # one loop = one week
assert len(typing) == N
frames = []
for i in range(N):
    day, vals, prod, is_reset = bars[i]
    typed, cur, out = typing[i]
    im = Image.new("RGB", (W, H), BG)
    draw_art(im, i)
    d = ImageDraw.Draw(im)
    draw_right(d, day, vals, prod, is_reset)
    draw_prompt(d, typed, cur, out)
    glitch_phase = i - ZERO_FRAME if ZERO_FRAME <= i <= ZERO_FRAME + 1 else None
    frames.append(crt(im, day, prod, is_reset, i, glitch_phase=glitch_phase))

# weight the palette toward the colour swatches, which are tiny and would otherwise be merged into greens
pal_src = frames[0].copy()
sw = frames[0].crop((RX - 4, H - 110, RX + 8*26 + 4, H - 60)).resize((400, 300), Image.NEAREST)
pal_src.paste(sw, (AX, AY))
pal = pal_src.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
out = [q[0]]
for prev, cur in zip(q, q[1:]):
    diff = ImageChops.difference(prev.convert("RGB"), cur.convert("RGB")).convert("L").point(lambda v: 255 if v else 0)
    fr = cur.copy()
    fr.paste(255, mask=ImageChops.invert(diff))   # unchanged -> transparent index
    out.append(fr)
out[0].save("assets/neofetch.gif", save_all=True, append_images=out[1:],
            duration=FPS_MS, loop=0, transparency=255, disposal=1, optimize=False)

# save key preview frames for visual inspection
frames[0].save("/tmp/neofetch-mon.png")
frames[50].save("/tmp/neofetch-agy.png")
frames[ZERO_FRAME].save("/tmp/neofetch-pop0.png")
frames[ZERO_FRAME + 1].save("/tmp/neofetch-pop1.png")
frames[GLINT_START + GLINT_IN + 2].save("/tmp/neofetch-sat-glint.png")
frames[SUN_START + 4].save("/tmp/neofetch-sun-yes.png")
frames[RESET_START + 2].save("/tmp/neofetch-reset.png")
print("frames", N, "bytes", os.path.getsize("assets/neofetch.gif"))
