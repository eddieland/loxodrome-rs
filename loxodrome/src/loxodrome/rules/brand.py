"""The shared title mark, tab icon and palette of the offline pages."""

from __future__ import annotations

import base64
from pathlib import Path

# Keep the approved paths in one place. The dark mark only fills the ground
# behind the two inks. Inline SVG inherits its namespace from HTML.
_ICON = Path(__file__).with_name("icon.svg").read_text(encoding="utf-8").strip()
TITLE_MARK_SVG = _ICON.replace('xmlns="http://www.w3.org/2000/svg"', 'class="title-mark" aria-hidden="true"')

# Tabs can have a different ground from the page, even after a theme switch.
_TAB = _ICON.replace('viewBox="0 0 100 100"', 'viewBox="-6 -6 112 112"').replace(
    "</title>", '</title><rect x="-6" y="-6" width="112" height="112" rx="12" fill="#f7f1e6"/>'
)
FAVICON = f'<link rel="icon" href="data:image/svg+xml;base64,{base64.b64encode(_TAB.encode()).decode()}">'


def palette(*, automatic: bool = False) -> str:
    """The explanation follows the system. The report also has its own switch."""
    css = Path(__file__).with_name("palette.css").read_text(encoding="utf-8")
    if automatic:
        light, dark = css.split(':root[data-theme="dark"]')
        return light + "@media screen and (prefers-color-scheme:dark){:root" + dark + "}"
    return css
