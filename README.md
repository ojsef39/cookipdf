# cookipdf

Turns Cookidoo recipe links into printable A4 PDFs: photo, ingredients with icons, numbered steps with the Thermomix settings in bold, and tips.

```sh
nix run github:ojsef39/cookipdf -- https://cookidoo.de/recipes/recipe/de-DE/r801943
nix run . -- URL1 URL2               # one PDF per recipe in ./Rezepte, named after the title; -o to change
```

The first run opens a browser window to log in to Cookidoo. The session is kept in `~/.local/share/cookipdf/profile` (treat it like a password), so later runs are headless. Use `--login` to log in again when the session has expired.

A saved recipe page (`.html`) works as input too, which needs no login. `--keep-html` also writes the generated HTML next to the PDF.

## Windows

Nix does not run natively on Windows. Either install the dependencies with pip:

```powershell
py -m pip install playwright
py -m playwright install chromium
py cookipdf.py https://cookidoo.de/recipes/recipe/de-DE/r801943
```

The session is then kept in `C:\Users\<name>\.local\share\cookipdf\profile`.

Or use `nix run` inside WSL as on Linux. The login window needs WSLg (included in Windows 11). Write the PDFs to the Windows side with `-o /mnt/c/Users/<name>/Documents/Rezepte`.

Both ways are untested.

## Development

`nix develop` (or direnv) puts `cookipdf` on PATH. It is the built script, so run `python3 cookipdf.py ...` to try uncommitted edits without reloading the shell.
