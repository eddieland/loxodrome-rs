"""Build the Python manual with the same sources on Read the Docs and locally."""

import os
import sys
from pathlib import Path

from sphinx.application import Sphinx

sys.path.insert(0, str(Path(__file__).parent))
import reference  # noqa: E402

reference.load_stubs(Path(__file__).resolve().parents[2] / "loxodrome/src")

project = "loxodrome"
extensions = ["myst_parser", "sphinx.ext.autodoc"]
default_role = "literal"
autodoc_member_order = "bysource"
autodoc_typehints_format = "short"
autodoc_typehints = "signature"
add_module_names = False
python_maximum_signature_line_length = 72
toc_object_entries_show_parents = "hide"
myst_heading_anchors = 3
html_theme = "furo"
html_title = project
html_favicon = "../brand/icon.svg"
html_static_path = ["../brand", "_static"]
html_css_files = ["manual.css"]
html_show_sourcelink = False
html_copy_source = False
html_show_copyright = False
html_show_sphinx = False
templates_path = ["_templates"]
html_sidebars = {
    "**": [
        "sidebar/brand.html",
        "versions.html",
        "sidebar/search.html",
        "sidebar/scroll-start.html",
        "sidebar/navigation.html",
        "sidebar/scroll-end.html",
    ]
}
html_context = {
    "channel": os.environ.get("READTHEDOCS_VERSION", "latest"),
    "stable": os.environ.get("LOX_STABLE") == "1",
}
html_theme_options = {
    "light_logo": "icon.svg",
    "dark_logo": "icon-dark.svg",
    "light_css_variables": {
        "color-brand-primary": "#0b5266",
        "color-brand-content": "#095b75",
        "color-foreground-primary": "#122e40",
        "color-sidebar-background": "#f7f8f8",
        "color-background-secondary": "#f4f7f8",
    },
    "dark_css_variables": {
        "color-brand-primary": "#92d9dc",
        "color-brand-content": "#92d9dc",
        "color-background-primary": "#0b2130",
        "color-background-secondary": "#132e40",
        "color-sidebar-background": "#091d2b",
        "color-foreground-primary": "#f7f1e6",
    },
}


def setup(app: Sphinx) -> None:
    """Generate the command reference from the installed entry point's parser."""
    app.connect("source-read", reference.commands)
