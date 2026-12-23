"""Verificación automática en headless: sirve el laboratorio en un puerto efímero,
abre el perfil, espera a que termine el laboratorio y devuelve el informe.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

from .launcher import launch_profile
from .server.dashboard import start_dashboard
from .store import get_profile


def run_lab_check(profile_ref: Any, executable_path: Optional[str] = None, timeout: int = 45000) -> dict:
    profile = get_profile(profile_ref)
    dashboard = start_dashboard(port=0)
    run = None
    try:
        run = launch_profile(
            profile,
            headless=True,
            executable_path=executable_path,
            url=f"{dashboard.url}/lab?profile={quote(profile['id'])}",
            timeout=timeout,
        )
        run.page.wait_for_function("() => window.__labDone === true", timeout=timeout)
        results = run.page.evaluate("() => window.__labResults")
        return {"profile": {"id": profile["id"], "name": profile["name"]}, "results": results}
    finally:
        if run is not None:
            run.close()
        dashboard.close()
