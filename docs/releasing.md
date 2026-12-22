# Making a release

## Once: upload the language model
GitHub → Actions → **Upload model** → *Run workflow*.
It downloads the model from Hugging Face, checks its SHA-256, splits it into two parts
(GitHub allows at most 2 GB per file) and puts them on the release `model-qwen3.5-4b`.
The installer downloads from there. Only needed again for a different model
(then also change `ModelFile`, `ModelSize`, `ModelSHA256` and `ModelURL` in `packaging/sitzordnung.iss`).

## Each version
```
git tag v0.2.0
git push origin v0.2.0
```
The **Release** workflow then runs the tests, builds the program folder with PyInstaller
(`packaging/sitzordnung.spec`), builds the installer with Inno Setup (`packaging/sitzordnung.iss`)
and publishes the release `v0.2.0` with `Sitzordnung-Setup-0.2.0.exe`.
The README's download link (`releases/latest`) points to it automatically.

## Building by hand (Windows)
```
uv sync --group build
uv run pyinstaller --noconfirm packaging/sitzordnung.spec
iscc /DAppVersion=0.2.0 packaging\sitzordnung.iss
```
Result: `dist\Sitzordnung-Setup-0.2.0.exe`.

## What the installer does
- installs for the current user only (no admin rights) into `%LOCALAPPDATA%\Programs\Sitzordnung`
- downloads the model parts, joins them, checks the SHA-256
- no download if an intact model is already installed (updates) or the settings point to an existing custom model
- the uninstaller deletes the program folder (with the model) and the settings folder;
  files the user chose (saved plans, a custom model) stay
