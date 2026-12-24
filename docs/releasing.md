# Making a release

## Once: upload the language model
GitHub → Actions → **Upload model** → *Run workflow*.
It downloads the model from Hugging Face, checks its SHA-256, splits it into two parts
(GitHub allows at most 2 GB per file) and puts them on the release `model-qwen3.5-4b`.
The installer downloads from there. Only needed again for a different model
(then also change `ModelFile`, `ModelSize`, `ModelSHA256` and `ModelURL` in `packaging/openseating.iss`,
`MODEL_SIZE`, `MODEL_SHA256` and `MODEL_URL` in `model_download.py` and `MODEL_FILE` in `settings.py`;
a test checks that they match).

## Try a build without releasing it
GitHub → Actions → **Release** → *Run workflow*. It builds the Windows installer and the macOS `.dmg` as version
0.0.0 and publishes nothing. Download them from the run's page under "Artifacts".

## Each version
```
git tag v0.2.0
git push origin v0.2.0
```
The **Release** workflow then runs the tests and builds the program with PyInstaller
(`packaging/openseating.spec`), on Windows and on macOS. Windows gets an installer from Inno Setup
(`packaging/openseating.iss`), macOS a `.dmg`. If both worked, it publishes the release `v0.2.0` with
`OpenSeating-Setup-0.2.0.exe` and `OpenSeating-0.2.0.dmg`. If one fails, nothing is published.
The README's download link (`releases/latest`) points to it automatically.

## Building by hand (Windows)
```
uv sync --group build
uv run pyinstaller --noconfirm packaging/openseating.spec
iscc /DAppVersion=0.2.0 packaging\openseating.iss
```
Result: `dist\OpenSeating-Setup-0.2.0.exe`.

## Building by hand (macOS, Apple Silicon)
```
export CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_METAL=OFF" MACOSX_DEPLOYMENT_TARGET=14.0
uv sync --group build
APP_VERSION=0.2.0 uv run pyinstaller --noconfirm packaging/openseating.spec
uv run dmgbuild -s packaging/dmg_settings.py OpenSeating dist/OpenSeating-0.2.0.dmg
```
Result: `dist/OpenSeating-0.2.0.dmg`.

## macOS specifics
- the `.dmg` only contains the app and a link to the Applications folder; the program itself downloads the
  model on its first start (`model_download.py`), with the same parts and checksum as the Windows installer
- the model lies in `~/Library/Application Support/OpenSeating/models`, so updates keep it
- "Uninstall everything" in the settings deletes that folder and moves the app to the Trash
- the app is only signed "ad hoc" (no Apple Developer account), so users must allow the first start in
  System Settings → Privacy & Security

## What the Windows installer does
- installs for the current user only (no admin rights) into `%LOCALAPPDATA%\Programs\OpenSeating`
- downloads the model parts, joins them, checks the SHA-256
- no download if an intact model is already installed (updates) or the settings point to an existing custom model
- the uninstaller deletes the program folder (with the model) and the settings folder;
  files the user chose (saved plans, a custom model) stay
