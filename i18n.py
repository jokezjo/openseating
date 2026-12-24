"""Interface language: tr("English text", **values) -> the text in the chosen language.

The English text is the key. A missing translation shows the English text.
Placeholders like {n} are filled in after translating, so both languages can order them freely.
"""

LANGUAGES = {"en": "English", "de": "Deutsch"}
_language = "en"


def set_language(code):
    global _language
    _language = code if code in LANGUAGES else "en"


def language():
    return _language


def import_format():
    from people import IMPORT_FORMAT
    return DE["IMPORT_FORMAT"] if _language == "de" else IMPORT_FORMAT


def tr(text, **values):
    text = DE.get(text, text) if _language == "de" else text
    return text.format(**values) if values else text


DE = {
    # main window
    "Open": "Öffnen",
    "Clear seats": "Plätze leeren",
    "How to use the room": "So bedienst du den Raum",
    "Turn the text into rules, then compute the seating": "Text in Regeln umwandeln, dann die Sitzordnung berechnen",
    "Load names (and tags) from a .csv or .txt file": "Namen (und Tags) aus einer .csv- oder .txt-Datei laden",
    "Show the name file format": "Format der Namensdatei anzeigen",
    "Use another .gguf model file": "Eine andere .gguf-Modelldatei verwenden",
    "Go back to the model that came with the program": "Zum mitgelieferten Modell zurückkehren",
    "Remove the program, the model and the settings from this computer":
        "Programm, Modell und Einstellungen von diesem Computer entfernen",
    "Open…": "Öffnen…",
    "Save": "Speichern",
    "Save as…": "Speichern unter…",
    "Open a seating plan": "Sitzordnung öffnen",
    "Save the seating plan": "Sitzordnung speichern",
    "Save in a new file": "In einer neuen Datei speichern",
    "Hide side panel": "Seitenleiste ausblenden",
    "Show side panel": "Seitenleiste einblenden",
    "Settings": "Einstellungen",
    "Add a table": "Tisch hinzufügen",
    "Show the whole room": "Ganzen Raum zeigen",
    "Zoom (or use the mouse wheel; middle button drag = pan)":
        "Zoom (oder Mausrad; mit gedrückter mittlerer Maustaste verschieben)",
    "Empty all seats": "Alle Plätze leeren",
    "Unseat everyone (also locked people)": "Alle von ihren Plätzen nehmen (auch gesperrte)",
    "Click a table to move/rotate/resize · double click to edit · Del / Ctrl+C / Ctrl+V":
        "Tisch anklicken: verschieben/drehen/Größe ändern · Doppelklick: bearbeiten · Entf / Strg+C / Strg+V",
    "unsaved": "nicht gespeichert",
    "Add table": "Tisch hinzufügen",
    "Edit table {n}": "Tisch {n} bearbeiten",
    "Table {n}, seat {s}": "Tisch {n}, Platz {s}",
    "Unseat all {n} seated people, locked ones too?": "Alle {n} sitzenden Personen von ihren Plätzen nehmen, auch gesperrte?",
    "No people": "Keine Personen",
    "Import names first (top right).": "Bitte zuerst Namen importieren (oben rechts).",
    "Cannot compute seating": "Sitzordnung kann nicht berechnet werden",
    "Interrupted.": "Abgebrochen.",
    "Seating computed.": "Sitzordnung berechnet.",
    "Something went wrong": "Etwas ist schiefgelaufen",
    "Seating plans (*.json)": "Sitzordnungen (*.json)",
    "Open failed": "Öffnen fehlgeschlagen",
    "Save failed": "Speichern fehlgeschlagen",
    "Saved {path}": "Gespeichert: {path}",
    "Unsaved changes": "Ungespeicherte Änderungen",
    "Save the changes first?": "Änderungen vorher speichern?",
    "Unexpected error": "Unerwarteter Fehler",
    "Something went wrong:\n\n{error}\n\nYour work is still open. Please save it and report this error.":
        "Etwas ist schiefgelaufen:\n\n{error}\n\nDeine Arbeit ist noch offen. Bitte speichere sie und melde diesen Fehler.",
    # text panel
    "Colored text parts not understood - please rephrase": "Farbige Textteile nicht verstanden – bitte umformulieren",
    "Who should sit where? For example:\nAnna wants to sit next to Max. Tom and Lisa must not sit at the same table.":
        "Wer soll wo sitzen? Zum Beispiel:\nAnna möchte neben Max sitzen. Tom und Lisa dürfen nicht am selben Tisch sitzen.",
    "Submit Text": "Text absenden",
    "Recompute Seating": "Sitzordnung neu berechnen",
    "Text Input": "Texteingabe",
    "Extracted rules": "Erkannte Regeln",
    "Interrupt Rule Extraction": "Regelerkennung abbrechen",
    "Interrupt Seating Search": "Platzsuche abbrechen",
    "Loading language model…": "Sprachmodell wird geladen…",
    "Extracting rules…": "Regeln werden erkannt…",
    "Rules": "Regeln",
    "Export…": "Exportieren…",
    "Export": "Export",
    "Print the seating plan or save it as PDF or picture": "Sitzplan drucken oder als PDF oder Bild speichern",
    "Table": "Tisch",
    "Last name": "Nachname",
    "First name": "Vorname",
    "Portrait": "Hochformat",
    "Landscape": "Querformat",
    "Split a large room over several pages, to be glued together": "Einen großen Raum auf mehrere Seiten zum Zusammenkleben aufteilen",
    "Add name list": "Namensliste anhängen",
    "Placeholders as empty blocks": "Platzhalter als leere Felder",
    "Leaves room to write the names in by hand": "Lässt Platz, um die Namen von Hand einzutragen",
    "Title": "Titel",
    "Paper": "Papier",
    "Orientation": "Ausrichtung",
    "Pages side by side": "Seiten nebeneinander",
    "Pages below each other": "Seiten untereinander",
    "Without a seat, so missing in the export: {n}": "Ohne Platz und deshalb nicht im Export: {n}",
    "Print…": "Drucken…",
    "Open the print window of your computer": "Das Druckfenster des Computers öffnen",
    "Save PDF…": "PDF speichern…",
    "Save all pages in one PDF file": "Alle Seiten in einer PDF-Datei speichern",
    "Save PNG…": "PNG speichern…",
    "Save every page as a picture": "Jede Seite als Bild speichern",
    "Resolution of the pictures: 300 dpi is good for printing": "Auflösung der Bilder: 300 dpi eignet sich gut zum Drucken",
    "Close this window": "Dieses Fenster schließen",
    "seating plan": "Sitzplan",
    "Export failed": "Export fehlgeschlagen",
    "Save PDF": "PDF speichern",
    "PDF files (*.pdf)": "PDF-Dateien (*.pdf)",
    "Save PNG": "PNG speichern",
    "Pictures (*.png)": "Bilder (*.png)",
    "Overwrite?": "Überschreiben?",
    "These files already exist. Overwrite them?": "Diese Dateien gibt es schon. Überschreiben?",
    "The file or printer cannot be written to. Is the file open in another program?": "Die Datei oder der Drucker ist nicht beschreibbar. Ist die Datei in einem anderen Programm geöffnet?",
    "Printing was stopped.": "Das Drucken wurde abgebrochen.",
    "Could not write {path}": "{path} konnte nicht geschrieben werden",
    "{host}'s Guest {n}": "Gast {n} von {host}",
    "Guest {n}": "Gast {n}",
    "Add a placeholder guest (name not known yet)": "Platzhalter-Gast hinzufügen (Name noch unbekannt)",
    "(nobody)": "(niemand)",
    "Add placeholder": "Platzhalter hinzufügen",
    "Placeholder guest of:": "Platzhalter-Gast von:",
    "Add a guest of {name}": "Gast von {name} hinzufügen",
    "Placeholder: rename it once the name is known": "Platzhalter: umbenennen, sobald der Name bekannt ist",
    "Seating": "Sitzordnung",
    "Computing seating…": "Sitzordnung wird berechnet…",
    "No rules yet.": "Noch keine Regeln.",
    "Problem:": "Problem:",
    "{n} rules": "{n} Regeln",
    "strength {s}": "Stärke {s}",
    "Dropped": "Verworfen",
    "next to": "neben",
    "not next to": "nicht neben",
    "same table": "am selben Tisch wie",
    "different table": "an anderem Tisch als",
    "sit alone": "möchte allein sitzen",
    "not alone": "soll nicht allein sitzen",
    "alternating": "abwechselnd mit",
    "close to": "nahe bei",
    "far from": "weit weg von",
    # people list
    "Import names": "Namen importieren",
    "File format": "Dateiformat",
    "Name file format": "Format der Namensdatei",
    "Search name or tag…": "Name oder Tag suchen…",
    "Add a person": "Person hinzufügen",
    "Name": "Name",
    "Tags (comma separated)": "Tags (mit Komma getrennt)",
    "Seat": "Platz",
    "{table} · seat {seat}": "{table} · Platz {seat}",
    "excluded": "ausgeschlossen",
    "not seated": "ohne Platz",
    "Excluded from seating (right click to include)": "Von der Sitzordnung ausgeschlossen (Rechtsklick zum Aufnehmen)",
    "Not seated": "Ohne Platz",
    "{people} people · {seats} seats · {unseated} not seated": "{people} Personen · {seats} Plätze · {unseated} ohne Platz",
    " · {n} excluded": " · {n} ausgeschlossen",
    "'{name}' is empty or already taken.": "„{name}“ ist leer oder schon vergeben.",
    "Name lists (*.csv *.txt);;All files (*)": "Namenslisten (*.csv *.txt);;Alle Dateien (*)",
    "Import failed": "Import fehlgeschlagen",
    "Replace the current list?\n\nYes = replace (seats are cleared), No = add the new names to the list.":
        "Aktuelle Liste ersetzen?\n\nJa = ersetzen (Plätze werden geleert), Nein = neue Namen zur Liste hinzufügen.",
    "Import": "Import",
    "{n} names were already in the list and were skipped.": "{n} Namen waren schon in der Liste und wurden übersprungen.",
    "Add person": "Person hinzufügen",
    "Name:": "Name:",
    "'{name}' is already in the list.": "„{name}“ ist schon in der Liste.",
    "Include in seating": "In die Sitzordnung aufnehmen",
    "Exclude from seating": "Von der Sitzordnung ausschließen",
    "Delete person": "Person löschen",
    "Export list": "Liste exportieren",
    "Remove list": "Liste entfernen",
    "Save all names and tags as a .csv or .txt file (can be imported again)":
        "Alle Namen und Tags als .csv- oder .txt-Datei speichern (kann wieder importiert werden)",
    "Remove all people from the list (tables and wishes stay)":
        "Alle Personen aus der Liste entfernen (Tische und Wünsche bleiben)",
    "Text (*.txt)": "Text (*.txt)",
    "{path} already exists. Replace it?": "{path} existiert bereits. Ersetzen?",
    "Remove all {n} people from the list?\n\nTables and wishes stay. This cannot be undone.":
        "Alle {n} Personen aus der Liste entfernen?\n\nTische und Wünsche bleiben. "
        "Das kann nicht rückgängig gemacht werden.",
    "IMPORT_FORMAT": """Eine Person pro Zeile: zuerst der Name, dann optional Tags, mit Kommas getrennt.
Funktioniert für .csv- und .txt-Dateien. Eine erste Zeile „Names,Tags“ wird übersprungen.

Anna Schmidt,Schüler
Max Müller,Schüler,Chor
Prof. Lena Wolf,Lehrer
Tom Becker""",
    # room
    "Remove from seat": "Vom Platz nehmen",
    "Unlock": "Entsperren",
    "Lock": "Sperren",
    "Press + (bottom left) to add a table": "Drücke + (unten links), um einen Tisch hinzuzufügen",
    "Delete tables": "Tische löschen",
    "{n} people sit at the selected tables and will be unseated. Delete anyway?":
        "An den ausgewählten Tischen sitzen {n} Personen, sie verlieren ihren Platz. Trotzdem löschen?",
    # table editor and person picker
    "Rectangle": "Rechteck",
    "Round": "Rund",
    "Oval": "Oval",
    "Only use the long sides": "Nur die langen Seiten nutzen",
    "Number": "Nummer",
    "Shape": "Form",
    "Length": "Länge",
    "Width": "Breite",
    "Diameter": "Durchmesser",
    "Seats": "Plätze",
    "Rotation": "Drehung",
    "Seats (assign people):": "Plätze (Personen zuweisen):",
    "Person": "Person",
    "(empty)": "(leer)",
    "Seat {n}": "Platz {n}",
    "Unknown person": "Unbekannte Person",
    "Seat {n}: there is no person '{name}'.": "Platz {n}: Es gibt keine Person „{name}“.",
    "Twice": "Doppelt",
    "'{name}' is assigned to more than one seat.": "„{name}“ ist mehr als einem Platz zugewiesen.",
    "The table needs a name.": "Der Tisch braucht einen Namen.",
    "Unseated people are listed first.": "Personen ohne Platz stehen oben.",
    "Table {n}": "Tisch {n}",
    # project checks
    "Add at least one table first.": "Bitte zuerst mindestens einen Tisch hinzufügen.",
    "{people} people but only {seats} seats: add tables or seats.":
        "{people} Personen, aber nur {seats} Plätze: Bitte Tische oder Plätze hinzufügen.",
    "The rules mention '{name}', but nobody in the list has that name.\n\nFix the name in the list or in the text, then press Submit Text again.":
        "Die Regeln nennen „{name}“, aber niemand in der Liste heißt so.\n\nKorrigiere den Namen in der Liste oder im Text und drücke dann erneut „Text absenden“.",
    # settings and model
    "Language": "Sprache",
    "The new language is used after a restart.": "Die neue Sprache gilt nach einem Neustart.",
    "Language model": "Sprachmodell",
    "Default model": "Standardmodell",
    "Choose…": "Auswählen…",
    "Use default": "Standard verwenden",
    "Choose a language model": "Sprachmodell auswählen",
    "Language models (*.gguf)": "Sprachmodelle (*.gguf)",
    "Help and project": "Hilfe und Projekt",
    "Documentation": "Dokumentation",
    "Source code on GitHub": "Quellcode auf GitHub",
    "Uninstall": "Deinstallieren",
    "Uninstall everything…": "Alles deinstallieren…",
    "The model and the settings were removed. Please drag OpenSeating from the Applications folder to the Trash yourself.":
        "Modell und Einstellungen wurden entfernt. Bitte ziehe OpenSeating selbst aus dem Programme-Ordner in den Papierkorb.",
    "Download the language model?": "Sprachmodell herunterladen?",
    "OpenSeating needs a language model to understand your wishes. It is downloaded once (2.7 GB); afterwards the program works offline.\n\nDownload it now?":
        "OpenSeating braucht ein Sprachmodell, um deine Wünsche zu verstehen. Es wird einmal heruntergeladen (2,7 GB); danach funktioniert das Programm offline.\n\nJetzt herunterladen?",
    "Downloading the language model (2.7 GB). This can take a while.":
        "Das Sprachmodell wird heruntergeladen (2,7 GB). Das kann eine Weile dauern.",
    "There is not enough free disk space.": "Es ist nicht genug Speicherplatz frei.",
    "The downloaded file is damaged (checksum does not match).":
        "Die heruntergeladene Datei ist beschädigt (Prüfsumme stimmt nicht).",
    "Cancel": "Abbrechen",
    "Download failed": "Herunterladen fehlgeschlagen",
    "The language model could not be downloaded:\n{error}\n\nPlease try again later.":
        "Das Sprachmodell konnte nicht heruntergeladen werden:\n{error}\n\nBitte versuche es später noch einmal.",
    "Only available in the installed program.": "Nur im installierten Programm verfügbar.",
    "Remove the program, the language model and all settings?\n\nYour own saved seating plans are kept.":
        "Programm, Sprachmodell und alle Einstellungen entfernen?\n\nDeine eigenen gespeicherten Sitzordnungen bleiben erhalten.",
    "Close": "Schließen",
    "Custom model missing": "Eigenes Modell fehlt",
    "The chosen language model was not found:\n{path}\n\nThe default model is used instead. You can choose the file again in the settings.":
        "Das gewählte Sprachmodell wurde nicht gefunden:\n{path}\n\nStattdessen wird das Standardmodell verwendet. Du kannst die Datei in den Einstellungen neu auswählen.",
    "Language model not found. Choose a .gguf file in the settings (⚙ top right) or reinstall the program.":
        "Sprachmodell nicht gefunden. Wähle in den Einstellungen (⚙ oben rechts) eine .gguf-Datei oder installiere das Programm neu.",
}
