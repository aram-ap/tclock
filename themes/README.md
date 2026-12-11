# tclock themes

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
installed; without it they use a gradient background instead. Their images
here use made-up bar heights in place of real sound.

![Every tclock theme](images/all.svg)

## The themes

### dracula

[Dracula](https://draculatheme.com): purple on its blue-gray background.

![tclock --theme dracula](images/dracula.svg)

Sets `-c #bd93f9` `--bg #282a36`.

### nord

[Nord](https://www.nordtheme.com): frost blue on polar night, smooth digits on a soft gradient.

![tclock --theme nord](images/nord.gif)

Sets `-c #88c0d0` `--bg #2e3440` `-s smooth` `-B gradient`.

### gruvbox

[Gruvbox](https://github.com/morhetz/gruvbox) dark: orange fading toward its warm gray.

![tclock --theme gruvbox](images/gruvbox.svg)

Sets `-c #fe8019` `--bg #282828` `-e gradient`.

### solarized-dark

[Solarized](https://ethanschoonover.com/solarized/) dark: blue on base03.

![tclock --theme solarized-dark](images/solarized-dark.svg)

Sets `-c #268bd2` `--bg #002b36`.

### solarized-light

[Solarized](https://ethanschoonover.com/solarized/) light: blue on base3.

![tclock --theme solarized-light](images/solarized-light.svg)

Sets `-c #268bd2` `--bg #fdf6e3`.

### catppuccin

[Catppuccin](https://catppuccin.com) Mocha: a pastel rainbow on its base.

![tclock --theme catppuccin](images/catppuccin.gif)

Sets `-c #cba6f7` `--bg #1e1e2e` `-e rainbow` `-V 30`.

### catppuccin-latte

[Catppuccin](https://catppuccin.com) Latte, the light flavor: a pastel rainbow on cream.

![tclock --theme catppuccin-latte](images/catppuccin-latte.gif)

Sets `-c #8839ef` `--bg #eff1f5` `-e rainbow` `-V 30`.

### tokyo-night

[Tokyo Night](https://github.com/folke/tokyonight.nvim): blue on its night.

![tclock --theme tokyo-night](images/tokyo-night.svg)

Sets `-c #7aa2f7` `--bg #1a1b26`.

### one-dark

[One Dark](https://github.com/atom/one-dark-syntax), from Atom: blue on its gray.

![tclock --theme one-dark](images/one-dark.svg)

Sets `-c #61afef` `--bg #282c34`.

### monokai

[Monokai](https://monokai.pro): its pink, drawn in outline.

![tclock --theme monokai](images/monokai.svg)

Sets `-c #f92672` `--bg #272822` `-s outline`.

### rose-pine

[Rosé Pine](https://rosepinetheme.com): rose fading into its base.

![tclock --theme rose-pine](images/rose-pine.svg)

Sets `-c #ebbcba` `--bg #191724` `-e gradient`.

### rose-pine-dawn

[Rosé Pine](https://rosepinetheme.com) Dawn, the light variant: iris on cream.

![tclock --theme rose-pine-dawn](images/rose-pine-dawn.svg)

Sets `-c #907aa9` `--bg #faf4ed`.

### everforest

[Everforest](https://github.com/sainnhe/everforest): green on its forest gray, smooth digits.

![tclock --theme everforest](images/everforest.svg)

Sets `-c #a7c080` `--bg #2d353b` `-s smooth`.

### kanagawa

[Kanagawa](https://github.com/rebelot/kanagawa.nvim): crystal blue over a drifting wave.

![tclock --theme kanagawa](images/kanagawa.gif)

Sets `-c #7e9cd8` `--bg #1f1f28` `-B flow`.

### synthwave

[SynthWave '84](https://github.com/robb0wen/synthwave-vscode): neon pink double-line digits on a purple gradient.

![tclock --theme synthwave](images/synthwave.gif)

Sets `-c #ff7edb` `--bg #262335` `-s double` `-B gradient`.

### matrix

Green phosphor digits over the falling code.

![tclock --theme matrix](images/matrix.gif)

Sets `-c #00ff41` `--bg #0d0208` `-B matrix`.

### inferno

Amber digits fading down into the fire.

![tclock --theme inferno](images/inferno.gif)

Sets `-c #ffb000` `--bg #140700` `-e gradient` `-B fire`.

### deep-space

Pale starlight digits in outline, flying through the stars.

![tclock --theme deep-space](images/deep-space.gif)

Sets `-c #dfe6ff` `--bg #05070f` `-s outline` `-B stars`.

### amber

An amber monochrome monitor: CRT digits on a warm black.

![tclock --theme amber](images/amber.svg)

Sets `-c #ffb000` `--bg #1a1000` `-s crt`.

### arcade

Cyan segment digits on deep violet, with tubes growing around them.

![tclock --theme arcade](images/arcade.gif)

Sets `-c #00e5ff` `--bg #120024` `-s seg` `-B tubes`.

### screensaver

White LCD digits bouncing around like a screensaver, a new color at every edge.

![tclock --theme screensaver](images/screensaver.gif)

Sets `-c white` `--bg black` `-s lcd` `-B dvd`.

### cava-neon

Neon pink double-line digits over cava's bars, fading from pink to cyan as they rise, with peak caps.

![tclock --theme cava-neon](images/cava-neon.gif)

Sets `-c #ff7edb` `--bg #1a1426` `-s double` `-B cava` `--cava fx=gradient,color=#ff7edb+#36f9f6,peaks=on`.

### cava-ember

Amber digits over a wall of cava's bars burning red to yellow, packed with no gaps and smoothed.

![tclock --theme cava-ember](images/cava-ember.gif)

Sets `-c #ffb000` `--bg #140700` `-e gradient` `-B cava` `--cava fx=fire,gap=0,smooth=70`.

### cava-aurora

Pale green smooth digits in cava's bars growing both ways from the middle, green into sky blue.

![tclock --theme cava-aurora](images/cava-aurora.gif)

Sets `-c #a3f7bf` `--bg #0b1320` `-s smooth` `-B cava` `--cava dir=center,fx=gradient,color=#5af78e+#57c7ff,smooth=60`.

### cava-mono

White LCD digits over thin gray cava bars, spaced apart, with light peak caps.

![tclock --theme cava-mono](images/cava-mono.gif)

Sets `-c white` `--bg black` `-s lcd` `-B cava` `--cava fx=solid,color=#4a4a4a,gap=2,peaks=on`.

### cava-wave

A beach: sand-colored smooth digits over a sea of cava's bars, deep teal rising to white foam, with spray on the crests.

![tclock --theme cava-wave](images/cava-wave.gif)

Sets `-c #ffd59e` `--bg #03263a` `-s smooth` `-B cava` `--cava fx=gradient,color=#0e7c86+#c8fff4,gap=0,smooth=80,peaks=on`.

### cava-ice

Frosty white outline digits under cava's bars hanging from the top like icicles, white at the root to ice blue at the tips.

![tclock --theme cava-ice](images/cava-ice.gif)

Sets `-c #eaf6ff` `--bg #06121f` `-s outline` `-B cava` `--cava dir=down,fx=gradient,color=#f2faff+#3d7fd1,peaks=on`.

## Making the images

`docs/gen_themes.py` draws every image here with tclock's own code, and writes
this README from tclock's list of themes. The animated ones need `rsvg-convert`
and `ffmpeg`.
