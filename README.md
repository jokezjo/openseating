# OpenSeating

**Sitzordnungen aus Wünschen erstellen · Create seating orders from wishes**

*[English below](#english)*

OpenSeating erstellt Sitzpläne aus einer Namensliste und frei geschriebenen Wünschen
wie „Marie Curie möchte neben Niels Bohr sitzen. Newton und Bohr nicht am selben Tisch.“
Ein Sprachmodell läuft **lokal auf deinem PC** und macht aus dem Text Regeln.
Danach sucht das Programm eine Sitzordnung, die möglichst viele Wünsche erfüllt.
Keine Daten verlassen deinen Computer.

![OpenSeating](docs/screenshot.png)

## ⬇ Download

**[Neueste Version herunterladen](https://github.com/jokezjo/OpenSeating/releases/latest)**

### Windows

Lade unter „Assets“ die Datei `OpenSeating-Setup-….exe` herunter und starte sie. Es werden keine Administratorrechte gebraucht.
Während der Installation wird das Sprachmodell (etwa 2,7 GB) geladen, du brauchst also einmal Internet.

Windows zeigt beim Start vielleicht „Der Computer wurde durch Windows geschützt“, weil das Programm nicht
kostenpflichtig signiert ist. Klicke dann auf **Weitere Informationen** → **Trotzdem ausführen**.

Du brauchst: Windows 10 oder 11 (64 Bit), 8 GB Arbeitsspeicher, etwa 6 GB freien Speicherplatz während der
Installation und einen Prozessor ab etwa 2013 (mit AVX2).

### macOS

1. Lade unter „Assets“ die Datei `OpenSeating-….dmg` herunter, öffne sie und ziehe OpenSeating in den Ordner **Programme**.
2. Starte OpenSeating aus dem Programme-Ordner. macOS blockiert den ersten Start, weil das Programm nicht
   kostenpflichtig bei Apple signiert ist. Schließe die Meldung (nicht in den Papierkorb legen).
3. Öffne **Systemeinstellungen → Datenschutz & Sicherheit**, scrolle nach unten und klicke bei OpenSeating auf
   **Dennoch öffnen**. Das ist nur beim ersten Start nötig (und eventuell nach einem Update).
4. Beim ersten Start lädt OpenSeating das Sprachmodell (etwa 2,7 GB), du brauchst also einmal Internet.

Du brauchst: einen Mac mit Apple-Chip (M1 oder neuer), macOS 14 oder neuer, 8 GB Arbeitsspeicher und etwa
4 GB freien Speicherplatz. Macs mit Intel-Prozessor werden nicht unterstützt.

Linux folgt.

## Erste Schritte

1. **Namen importieren** (oben rechts): eine `.csv`- oder `.txt`-Datei mit einer Person pro Zeile, siehe unten.
2. **Tags vergeben**, zum Beispiel „Studentin“ und „Professor“, direkt in der Liste.
3. **Tische hinzufügen** mit dem Tisch-Symbol unten links:
   - Klick auf einen Tisch: verschieben, drehen und Größe ändern.
   - Doppelklick: Form, Plätze und Namen bearbeiten.
4. **Personen vorab setzen** (optional): Ziehe sie aus der Liste auf einen Platz.
   Mit dem Schloss am Namen bleiben sie dort fest.
   Für Gäste ohne bekannten Namen gibt es Platzhalter (Rechtsklick auf eine Person → „Gast von … hinzufügen“).
5. **Wünsche aufschreiben** (unten rechts) und **Text absenden**.

Beispiel für Wünsche:

> Marie Curie möchte neben Niels Bohr sitzen. Isaac Newton soll nicht mit Bohr an einem Tisch sitzen.
> Professoren und Studenten sollen an verschiedenen Tischen sitzen. Wolfgang Pauli möchte allein sitzen.
> Emmy Noether soll nicht allein sitzen.

Eine fertige Beispieldatei liegt in [`examples/`](examples/): `names.txt` zum Importieren und `demo.json` zum Öffnen.

Danach kannst du Personen mit der Maus auf andere Plätze ziehen und so tauschen.
Mit **Exportieren…** (oben links) druckst du den Sitzplan mit Namensliste oder speicherst ihn als PDF oder PNG.
Rechtsklick auf einen Platz: „Vom Platz nehmen“.

### Format der Namensdatei

```
Marie Curie,Professorin,Physik,Chemie
Niels Bohr,Professor
Lise Meitner,Studentin,Physik
Tom Becker
```

Zuerst der Name, danach beliebig viele Tags, alles mit Kommas getrennt. Eine Kopfzeile `Names,Tags` wird übersprungen.

## Datenschutz (z. B. für Schulen)

OpenSeating arbeitet **komplett offline**. Namen, Tags, Wünsche und Sitzpläne werden nur auf deinem
Computer verarbeitet und gespeichert. Es gibt kein Benutzerkonto, keine Cloud, keine Statistik und keine
Übertragung an Dritte. Das Internet wird nur einmal bei der Installation (macOS: beim ersten Start) gebraucht, um das Sprachmodell
herunterzuladen. Damit eignet sich das Programm auch für personenbezogene Daten wie Schülernamen.

## Fehler gefunden?

Bitte melde ihn als [Issue auf GitHub](https://github.com/jokezjo/OpenSeating/issues/new):
Was hast du gemacht, was ist passiert, was hast du erwartet? Ein Screenshot hilft.
Bitte keine echten Namen von Schülerinnen, Schülern oder Gästen hochladen.

---

<a id="english"></a>
# English

OpenSeating builds seating plans from a list of names and freely written wishes
such as "Marie Curie wants to sit next to Niels Bohr. Newton and Bohr not at the same table."
A language model runs **locally on your PC** and turns the text into rules.
The program then searches for a seating order that fulfils as many wishes as possible.
No data leaves your computer.

## ⬇ Download

**[Download the latest version](https://github.com/jokezjo/OpenSeating/releases/latest)**

### Windows

Under "Assets", download `OpenSeating-Setup-….exe` and run it. No administrator rights are needed.
The installer downloads the language model (about 2.7 GB), so you need internet once.

Windows may show "Windows protected your PC" because the program has no paid signature.
Click **More info** → **Run anyway**.

You need: Windows 10 or 11 (64 bit), 8 GB of memory, about 6 GB of free disk space during the installation,
and a processor from about 2013 or later (with AVX2).

### macOS

1. Under "Assets", download `OpenSeating-….dmg`, open it and drag OpenSeating into the **Applications** folder.
2. Start OpenSeating from the Applications folder. macOS blocks the first start because the program has no paid
   Apple signature. Close the message (do not move the program to the Trash).
3. Open **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to OpenSeating.
   This is only needed for the first start (and possibly after an update).
4. On its first start OpenSeating downloads the language model (about 2.7 GB), so you need internet once.

You need: a Mac with an Apple chip (M1 or newer), macOS 14 or newer, 8 GB of memory and about 4 GB of free disk space.
Macs with an Intel processor are not supported.

Linux follows.

## Getting started

1. **Import names** (top right): a `.csv` or `.txt` file with one person per line, optionally followed by tags:
   `Marie Curie,professor,physics`.
2. **Add tags** such as "student" or "teacher", directly in the list.
3. **Add tables** with the table symbol at the bottom left:
   - Click a table to move, rotate or resize it.
   - Double click it to edit the shape, seats and name.
4. **Pre-seat people** (optional): drag them from the list onto a seat.
   The lock next to the name keeps them in place.
   For guests whose name is not known yet, add placeholders (right click a person → "Add a guest of …").
5. **Write the wishes** (bottom right) and press **Submit Text**.

Example wishes:

> Marie Curie wants to sit next to Niels Bohr. Isaac Newton must not share a table with Bohr.
> Professors and students should sit at different tables. Wolfgang Pauli wants to sit alone.
> Emmy Noether should not sit alone.

Ready-made examples are in [`examples/`](examples/): `names.txt` to import and `demo.json` to open.

Afterwards you can drag people onto other seats to swap them.
**Export…** (top left) prints the seating plan with a name list, or saves it as PDF or PNG.
Right click a seat to remove someone from it.

The interface language (German or English) can be changed in the settings (⚙ top right).

## Privacy (e.g. for schools)

OpenSeating works **completely offline**. Names, tags, wishes and seating plans are only processed and
stored on your computer. There is no account, no cloud, no analytics and nothing is sent to third parties.
The internet is only needed once during installation, to download the language model.
This makes the program suitable for personal data such as pupils' names.

## Found a bug?

Please report it as an [issue on GitHub](https://github.com/jokezjo/OpenSeating/issues/new):
what did you do, what happened, what did you expect? A screenshot helps.
Please do not upload real names of pupils or guests.

---

## Advanced

### Using a different language model

Any instruction-tuned model in the **GGUF** format works; how well it extracts rules depends on the model.

1. Download a `.gguf` file and put it anywhere, for example:
   - Windows: `C:\Users\<you>\Documents\Models\`
   - Linux: `~/models/`
   - macOS: `~/Documents/Models/`
2. Open the settings (⚙ top right), go to **Language model**, choose **Choose…** and pick the file.
3. To go back, press **Use default**.

The program only remembers the path. If the file is later moved or deleted, you get a warning at startup
and the default model is used until you choose the file again.
Updates don't download the default model again if it is already installed and intact.

### Running from source

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run gui.py                 # or: uv run gui.py examples/demo.json
uv run pytest                 # tests
```

The default model is looked up in `models/Qwen3.5-4B-Q4_K_M.gguf`. You can get it from
[unsloth/Qwen3.5-4B-GGUF](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF).
More background on how the program works is in [docs/design-notes.md](docs/design-notes.md).

### Where files are stored

| What | Windows | macOS | Linux |
|---|---|---|---|
| Program | `%LOCALAPPDATA%\Programs\OpenSeating` | `/Applications/OpenSeating.app` | (follows with the Linux version) |
| Default model | `models` in the program folder | `~/Library/Application Support/OpenSeating/models` | (follows with the Linux version) |
| Settings | `%APPDATA%\OpenSeating\settings.json` | `~/Library/Application Support/OpenSeating/settings.json` | `~/.config/openseating/settings.json` |
| Your seating plans | wherever you save them | wherever you save them | wherever you save them |

"Uninstall everything" in the settings, or Windows → Settings → Apps, removes the program, the model
and the settings. Your own seating plans and a custom model file stay untouched.
On macOS use the button in the settings: moving only the app to the Trash leaves the 2.7 GB model behind.

## Licence

- The program code: [MIT licence](LICENSE), © 2026 Johannes Jeutner.
- The default language model, [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) by the Qwen team (Alibaba Cloud),
  is licensed under Apache 2.0. It is distributed unchanged in the GGUF format, as converted by
  [unsloth](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF). The model is not covered by the MIT licence.

## Acknowledgements

- **Johannes Jeutner**: idea, design and maintenance.
- **[Qwen team, Alibaba Cloud](https://github.com/QwenLM)**: the Qwen3.5-4B language model.
- **[Hugging Face](https://huggingface.co)**: hosting of the model, and **[unsloth](https://unsloth.ai)** for the GGUF conversion.
- **[Claude](https://www.anthropic.com/claude) by Anthropic**: helped write the code and documentation (AI pair programming).
- Built with [llama.cpp](https://github.com/ggml-org/llama.cpp) / [llama-cpp-python](https://github.com/abetlen/llama-cpp-python),
  [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/) (LGPL), [NumPy](https://numpy.org) and [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz).
