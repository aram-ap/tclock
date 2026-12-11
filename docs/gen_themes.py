#!/usr/bin/env python3
"""Generate themes/README.md and an image for every theme in tclock's THEMES:
themes/images/NAME.svg for a still theme, themes/images/NAME.gif for one that
moves (a background effect, the rainbow, or scrambling digits), and
themes/images/all.svg, every theme side by side.

The images are drawn with docs/gen_gallery.py's code, through tclock's own
drawing, so they show what `tclock --theme NAME` looks like on a 24-bit
terminal. The GIFs need rsvg-convert and ffmpeg.
"""
import math, os, random, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_gallery as G
T = G.T

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "themes")
START = datetime(2026, 12, 10, 12, 34, 56)
H, W = 15, 64  # each theme on a 64 x 15 screen

# where each theme's colors come from, for the README
ABOUT = {
    "dracula": "[Dracula](https://draculatheme.com): purple on its blue-gray background.",
    "nord": "[Nord](https://www.nordtheme.com): frost blue on polar night, smooth digits on a soft gradient.",
    "gruvbox": "[Gruvbox](https://github.com/morhetz/gruvbox) dark: orange fading toward its warm gray.",
    "solarized-dark": "[Solarized](https://ethanschoonover.com/solarized/) dark: blue on base03.",
    "solarized-light": "[Solarized](https://ethanschoonover.com/solarized/) light: blue on base3.",
    "catppuccin": "[Catppuccin](https://catppuccin.com) Mocha: a pastel rainbow on its base.",
    "catppuccin-latte": "[Catppuccin](https://catppuccin.com) Latte, the light flavor: a pastel rainbow on cream.",
    "tokyo-night": "[Tokyo Night](https://github.com/folke/tokyonight.nvim): blue on its night.",
    "one-dark": "[One Dark](https://github.com/atom/one-dark-syntax), from Atom: blue on its gray.",
    "monokai": "[Monokai](https://monokai.pro): its pink, drawn in outline.",
    "rose-pine": "[Rosé Pine](https://rosepinetheme.com): rose fading into its base.",
    "rose-pine-dawn": "[Rosé Pine](https://rosepinetheme.com) Dawn, the light variant: iris on cream.",
    "everforest": "[Everforest](https://github.com/sainnhe/everforest): green on its forest gray, smooth digits.",
    "kanagawa": "[Kanagawa](https://github.com/rebelot/kanagawa.nvim): crystal blue over a drifting wave.",
    "synthwave": "[SynthWave '84](https://github.com/robb0wen/synthwave-vscode): neon pink double-line digits on a purple gradient.",
    "matrix": "Green phosphor digits over the falling code.",
    "inferno": "Amber digits fading down into the fire.",
    "deep-space": "Pale starlight digits in outline, flying through the stars.",
    "amber": "An amber monochrome monitor: CRT digits on a warm black.",
    "arcade": "Cyan segment digits on deep violet, with tubes growing around them.",
    "screensaver": "White LCD digits bouncing around like a screensaver, a new color at every edge.",
    "cava-neon": "Neon pink double-line digits over cava's bars, fading from pink to cyan as they rise, with peak caps.",
    "cava-ember": "Amber digits over a wall of cava's bars burning red to yellow, packed with no gaps and smoothed.",
    "cava-aurora": "Pale green smooth digits in cava's bars growing both ways from the middle, green into sky blue.",
    "cava-mono": "White LCD digits over thin gray cava bars, spaced apart, with light peak caps.",
    "cava-wave": "A beach: sand-colored smooth digits over a sea of cava's bars, deep teal rising to white foam, with spray on the crests.",
    "cava-ice": "Frosty white outline digits under cava's bars hanging from the top like icicles, white at the root to ice blue at the tips.",
    "gruvbox-light": "[Gruvbox](https://github.com/morhetz/gruvbox) light: deep orange fading on its cream.",
    "github-dark": "[GitHub](https://primer.style/foundations/color) dark: its link blue on the dark canvas.",
    "github-light": "[GitHub](https://primer.style/foundations/color) light: its blue on white.",
    "ayu": "[Ayu](https://github.com/ayu-theme/ayu-colors) Mirage: its warm yellow accent on slate.",
    "night-owl": "[Night Owl](https://github.com/sdras/night-owl-vscode-theme): soft blue on deep navy.",
    "palenight": "[Material Palenight](https://github.com/material-theme/vsc-material-theme): purple on its muted indigo.",
    "oxocarbon": "[Oxocarbon](https://github.com/nyoom-engineering/oxocarbon.nvim), from IBM Carbon: pink on near-black.",
    "nightfox": "[Nightfox](https://github.com/EdenEast/nightfox.nvim): teal on its blue-black.",
    "vaporwave": "Pink shadowed digits in a rainbow over a gradient: the vaporwave look.",
    "blueprint": "White outline digits on blueprint blue, like a technical drawing.",
    "paper": "Ink-black smooth digits on warm off-white paper: a calm light theme.",
    "phosphor": "A green-screen monitor: green CRT digits on black, a pair for amber.",
    "lava": "Red-orange digits over a slow, warm flow.",
    "candy": "Rounded digits in a pastel rainbow on dusky purple.",
    "cava-sunset": "Peach digits over cava's bars rising from a purple dusk, orange into magenta, smoothed.",
    "cava-vapor": "Vaporwave pink shadowed digits over rainbow cava bars with peak caps.",
    "cava-forest": "Pale green smooth digits in cava's bars growing both ways from the middle, moss into lime.",
    "cava-retro": "An old stereo's display: green CRT digits over 16 chunky cava bars, green rising to red, with peak caps.",
}


def spectrum(t):
    """Made-up bar heights at time t, standing in for cava (so the images come out
    the same every time, with no sound playing): a few humps that drift and pulse
    to a beat."""
    beat = 0.6 + 0.4 * math.exp(-((t * 2) % 1) * 4)  # 120 beats a minute
    def levels(n):
        rnd = random.Random(int(t * 10))
        return [min(1, beat * (0.6 * math.exp(-((i / n - 0.2 - 0.05 * math.sin(t)) / 0.1) ** 2)
                               + 0.45 * math.exp(-((i / n - 0.55 - 0.1 * math.sin(t * 0.7)) / 0.12) ** 2)
                               + 0.3 * math.exp(-((i / n - 0.85) / 0.08) ** 2))
                    + 0.06 + 0.08 * rnd.random()) for i in range(n)]
    return levels


T.Cava.installed = staticmethod(lambda: True)  # draw the cava themes as they look with cava


def moves(name):
    th = T.THEMES[name]
    return th.get("bgfx", "none") != "none" or th.get("effect") == "rainbow" or th.get("style") == "scramble"


def tile(name, t, state):
    """The theme's screen at time t (seconds) as an SVG body at (0, 0), and its size.
    state carries the backdrop and the dvd color from frame to frame."""
    look = T.theme_look(name)
    base = look["bg"] if isinstance(look["bg"], tuple) else T.bg_rgb(look["bg"])
    if "fg" not in state:
        state["fg"] = T.fg_rgb(look["color"], look["bg"])
        state["backdrop"] = T.Backdrop(look["bgfx"]) if look["bgfx"] != "none" else None
    fg, b = state["fg"], state["backdrop"]
    T.CAVA.settings, T.CAVA.get = look["cava"], spectrum(t)
    lines = T.frame(START + timedelta(seconds=int(t)), None, None, False, False, False,
                    look["style"], 1, T.fg_attr(fg))
    bh, bw = len(lines), max(len(l[0]) for l in lines)
    rect = (*T.block_at(H, W, bh, bw, (1, 1)), bh, bw)
    if b:
        rect = b.advance(t, H, W, rect)
        if b.bounced:  # dvd: a new color at every edge, as tclock picks them
            state["fg"] = fg = random.choice([c for c in (T.fg_rgb(n, look["bg"]) for n in T.COLORS)
                                              if c != fg and T.contrast(c, base) >= 3])
            lines = T.frame(START + timedelta(seconds=int(t)), None, None, False, False, False,
                            look["style"], 1, T.fg_attr(fg))
    grid = [[(" ", 0)] * W for _ in range(H)]
    T.place(grid, lines, (1, 1), rect[:2])
    if look["effect"] != "none":
        T.effect_colors(grid, look["effect"], base, t, look["vivid"])
    if b and look["bgfx"] != "dvd":
        b.paint(grid, rect, t, fg, base, look["vivid"], look["effect"])
    tw, th = W * G.CW, H * G.CH + G.CH * 3
    cap = (110, 116, 126) if T.text_on(base) == (0, 0, 0) else (154, 165, 177)
    body = (f'<rect width="{tw}" height="{th}" rx="6" fill="{G.hexc(base)}"/>'
            + G.grid_svg(grid, 0, G.CH // 2, fg, base)
            + G.caption(f"--theme {name}", tw / 2, th - 14, cap, size=20))
    return body, tw, th


def still_svg(name):
    random.seed(name)
    body, tw, th = tile(name, 0, {})
    return G.svg(tw, th, body, f"tclock --theme {name}")


def theme_gif(name, path, fps=None):
    """The theme moving: 8 s (the rainbow's whole cycle, so it loops cleanly),
    after a few seconds to get the background effect going."""
    fps = fps or (10 if T.THEMES[name].get("bgfx") == "cava" else 5)  # cava's bars move fast
    random.seed(name)
    state, warm = {}, 4 * fps

    def frames():
        for n in range(warm + 8 * fps):
            body, tw, th = tile(name, n / fps, state)
            if n >= warm:
                yield G.svg(tw, th, body, f"tclock --theme {name}")
    G.encode_gif(path, frames(), fps, 0.75)


def overview_svg(cols=3):
    """Every theme, still, in a grid."""
    tiles = []
    for name in T.THEMES:
        random.seed(name)
        state = {}
        for n in range(30 if moves(name) else 1):  # 6 s in, so the effects are going
            body, tw, th = tile(name, n / 5, state)
        tiles.append(body)
    rows = -(-len(tiles) // cols)
    gap = G.CW
    Wt, Ht = cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap
    out = [f'<rect width="100%" height="100%" rx="8" fill="#0b0f14"/>']
    for k, body in enumerate(tiles):
        x, y = gap + k % cols * (tw + gap), gap + k // cols * (th + gap)
        out.append(f'<g transform="translate({x},{y})">{body}</g>')
    return G.svg(Wt, Ht, "\n".join(out), "tclock's themes: " + ", ".join(T.THEMES))


def settings_of(name):
    th = T.THEMES[name]
    parts = [f"`-c {th['color']}`", f"`--bg {th['bg']}`"]
    for key, opt in (("style", "-s"), ("effect", "-e"), ("bgfx", "-B"), ("vivid", "-V"), ("cava", "--cava")):
        if key in th:
            parts.append(f"`{opt} {th[key]}`")
    return " ".join(parts)


def readme(images):
    out = [f"""# tclock themes

`--theme NAME` gives tclock the colors of a popular color scheme, and some
themes a digit style and effects too. `tclock --themes` lists them, and while
tclock runs, `h` and `H` switch to the next and previous theme.

```sh
tclock --theme dracula
tclock --theme tokyo-night 5pm        # a theme with a countdown
tclock --theme inferno -s smooth      # the inferno theme with smooth digits
tclock --theme nord --useterm         # nord's style and effects in your terminal's colors
```

Anything given on the command line wins over the theme: `-c`, `--bg`, `-s`,
`-e`, `-B`, `-V` and `-r` each replace that part of it, and `--cava` changes
only the cava settings it names; `--bg clear` keeps your
terminal's own background (handy when it's transparent). `--useterm` keeps your
terminal's own text color and background instead of the theme's. Themes never
set the size, the 12/24-hour or hh:mm format, the position or alignment, `-T`,
or whether the clock and countdown show.

Names can be typed in any case, with spaces or underscores for the dashes, so
`--theme "Rosé Pine"` and `--theme tokyo_night` work too.

The `cava-` themes draw [cava](https://github.com/karlstav/cava)'s audio bars
behind the clock (`-B cava`), each with its own bar settings. They need cava
installed; without it they use a gradient background instead, and say so for
a few seconds when they start. Their images
here use made-up bar heights in place of real sound.

![Every tclock theme](images/all.svg)

## The themes
"""]
    for name in T.THEMES:
        out.append(f"### {name}\n\n{ABOUT[name]}\n\n![tclock --theme {name}](images/{images[name]})\n\n"
                   f"Sets {settings_of(name)}.\n")
    out.append("""## Making the images

`docs/gen_themes.py` draws every image here with tclock's own code, and writes
this README from tclock's list of themes. The animated ones need `rsvg-convert`
and `ffmpeg`.
""")
    return "\n".join(out)


if __name__ == "__main__":
    os.makedirs(os.path.join(OUT, "images"), exist_ok=True)
    images = {}
    for name in T.THEMES:
        assert name in ABOUT, f"gen_themes: no ABOUT entry for {name}"
        if moves(name):
            images[name] = name + ".gif"
            theme_gif(name, os.path.join(OUT, "images", images[name]))
        else:
            images[name] = name + ".svg"
            open(os.path.join(OUT, "images", images[name]), "w").write(still_svg(name))
        print("wrote", images[name])
    open(os.path.join(OUT, "images", "all.svg"), "w").write(overview_svg())
    open(os.path.join(OUT, "README.md"), "w").write(readme(images))
    print("wrote all.svg and README.md")
