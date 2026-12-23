"""Proteus · Anti-detect automation browser for Playwright (Python).

Uso síncrono:
    from proteus.sync_api import Proteus

    with Proteus(os="windows", locale="es-ES") as browser:
        page = browser.new_page()
        page.goto("https://example.com")

Uso asíncrono:
    from proteus.async_api import AsyncProteus
"""

from .async_api import AsyncProteus
from .config import VERSION as __version__
from .find_browser import find_browser
from .generator import LOCALES, OS_LIST, generate_fingerprint, generate_seed
from .launcher import LaunchError, build_launch_options, launch_profile
from .proxy import mask_proxy, parse_proxy
from .store import (
    ProfileError,
    create_profile,
    delete_profile,
    get_profile,
    get_user_data_dir,
    list_profiles,
    public_profile,
    update_profile,
)
from .sync_api import Proteus

__all__ = [
    "Proteus",
    "AsyncProteus",
    "__version__",
    "launch_profile",
    "build_launch_options",
    "LaunchError",
    "find_browser",
    "create_profile",
    "get_profile",
    "list_profiles",
    "update_profile",
    "delete_profile",
    "public_profile",
    "get_user_data_dir",
    "generate_fingerprint",
    "generate_seed",
    "parse_proxy",
    "mask_proxy",
    "LOCALES",
    "OS_LIST",
    "ProfileError",
]
