# dmgbuild settings: the macOS disk image (OpenSeating-<version>.dmg) with the app and a link to Applications.
# Run from the repository root after PyInstaller has made dist/OpenSeating.app:
#   uv run dmgbuild -s packaging/dmg_settings.py OpenSeating dist/OpenSeating-1.2.3.dmg
files = ["dist/OpenSeating.app"]
symlinks = {"Applications": "/Applications"}
icon = "packaging/icon/setup.icns"  # of the opened disk image; the app inside keeps its own icon

# the window: app on the left, Applications on the right. No background picture, because Finder
# then always writes black file names, also in dark mode.
window_rect = ((200, 200), (540, 320))
icon_size = 128
icon_locations = {"OpenSeating.app": (140, 130), "Applications": (400, 130)}
