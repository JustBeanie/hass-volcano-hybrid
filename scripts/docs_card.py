"""Publish the card's actual ES modules alongside the local docs demo."""

from pathlib import Path

from mkdocs.structure.files import File

FRONTEND = (
    Path(__file__).resolve().parents[1]
    / "custom_components/storzandbickel_ble/frontend"
)


def on_files(files, config):
    """Keep the preview in sync without maintaining a second card implementation."""
    for name in ("card-logic.js", "storzandbickel-card.js"):
        files.append(
            File.generated(config, f"assets/{name}", abs_src_path=str(FRONTEND / name))
        )
