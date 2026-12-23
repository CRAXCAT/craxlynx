"""API asíncrona de CraxLynx para Playwright Python (100 % Python, sin Node).

Uso:
    from craxlynx.async_api import AsyncCraxLynx

    async with AsyncCraxLynx(os="macos", locale="en-US") as browser:
        page = await browser.new_page()
        await page.goto("https://example.com")
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Optional, Sequence

from playwright.async_api import async_playwright

from .api_common import cleanup_dir, normalize_os, prepare_session
from .launcher import LaunchError, build_launch_options, cdp_override_params
from .stealth import build_stealth_source
from .store import get_user_data_dir


class AsyncCraxLynx:
    """Navegador anti-detección de CraxLynx para Playwright (asíncrono)."""

    def __init__(
        self,
        profile: Optional[str] = None,
        *,
        os: Optional[str] = None,
        locale: Optional[str] = None,
        timezone: Optional[str] = None,
        proxy: Any = None,
        seed: Optional[str] = None,
        name: Optional[str] = None,
        headless: bool = False,
        persist: bool = False,
        executable_path: Optional[str] = None,
        extra_args: Optional[Sequence[str]] = None,
        timeout: float = 45.0,
        slow_mo: Optional[float] = None,
        record_video_dir: Optional[str] = None,
    ) -> None:
        if profile and any(v is not None for v in (os, locale, timezone, proxy, seed, name)):
            raise ValueError(
                "Usa profile='...' para reutilizar un perfil, o los parámetros os/locale/timezone/proxy/seed/name "
                "para crear uno nuevo; no ambos a la vez."
            )
        self._requested_profile = profile
        self._os = normalize_os(os)
        self._locale = locale
        self._timezone = timezone
        self._proxy = proxy
        self._seed = seed
        self._name = name
        self._headless = bool(headless)
        self._persist = bool(persist)
        self._executable_path = executable_path
        self._extra_args = list(extra_args or [])
        self._timeout = float(timeout)
        self._slow_mo = slow_mo
        self._record_video_dir = record_video_dir

        self._pw = None
        self._context = None
        self._cdp_sessions: dict = {}
        self._pending_pages: set = set()
        self._background_tasks: set = set()
        self._cleanup_path: Optional[str] = None
        self._started = False

        self.profile: dict = {}
        self.fingerprint: dict = {}
        self.browser_info: dict = {}
        self.ephemeral: bool = False

    # ------------------------------------------------------------------ inicio
    async def start(self) -> "AsyncCraxLynx":
        if self._started:
            raise RuntimeError("AsyncCraxLynx ya está iniciado.")
        prep = prepare_session(
            self._requested_profile,
            os=self._os,
            locale=self._locale,
            timezone=self._timezone,
            proxy=self._proxy,
            seed=self._seed,
            name=self._name,
            persist=self._persist,
            executable_path=self._executable_path,
        )
        self._cleanup_path = prep.cleanup_dir
        self.profile = prep.profile
        self.fingerprint = prep.fingerprint
        self.browser_info = prep.browser
        self.ephemeral = prep.ephemeral

        user_data_dir = Path(get_user_data_dir(prep.profile, prep.data_root))
        user_data_dir.mkdir(parents=True, exist_ok=True)
        options = build_launch_options(
            prep.profile,
            prep.browser,
            headless=self._headless,
            extra_args=self._extra_args,
            timeout_ms=int(self._timeout * 1000),
            slow_mo=self._slow_mo,
            record_video_dir=self._record_video_dir,
        )

        self._pw = await async_playwright().start()
        try:
            self._context = await self._pw.chromium.launch_persistent_context(str(user_data_dir), **options)
        except Exception as exc:  # noqa: BLE001
            try:
                await self._pw.stop()
            except Exception:  # noqa: BLE001
                pass
            self._pw = None
            self._cleanup_ephemeral()
            detail = str(exc).splitlines()[0] if str(exc) else str(exc)
            raise LaunchError(f"No se pudo lanzar el navegador: {detail}") from exc

        # Parches JS en cada frame, antes de cualquier script de la página.
        source = build_stealth_source(prep.fingerprint)
        await self._context.add_init_script(script=source)

        loop = asyncio.get_running_loop()

        def on_page(page: Any) -> None:
            task = loop.create_task(self._apply_profile_cdp(page))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        self._context.on("page", on_page)

        for page in list(self._context.pages):
            await self._apply_profile_cdp(page)
            try:
                # La página inicial (about:blank) ya está cargada: aplicar también los parches JS.
                await page.evaluate(source)
            except Exception:  # noqa: BLE001
                pass

        self._started = True
        return self

    # ------------------------------------------------------------------ páginas
    async def _apply_profile_cdp(self, page: Any) -> None:
        if self._context is None or page in self._cdp_sessions or page in self._pending_pages:
            return
        self._pending_pages.add(page)
        try:
            cdp = await self._context.new_cdp_session(page)
            await cdp.send("Network.setUserAgentOverride", cdp_override_params(self.fingerprint))
            self._cdp_sessions[page] = cdp
        except Exception:  # noqa: BLE001
            pass
        finally:
            self._pending_pages.discard(page)

    async def new_page(self, **kwargs: Any) -> Any:
        """Abre una nueva pestaña en el contexto persistente del perfil y devuelve la Page de Playwright."""
        if self._context is None:
            raise RuntimeError("AsyncCraxLynx no está iniciado. Usa 'async with AsyncCraxLynx(...) as browser:'.")
        page = await self._context.new_page(**kwargs)
        await self._apply_profile_cdp(page)
        return page

    @property
    def pages(self) -> list:
        return list(self._context.pages) if self._context is not None else []

    @property
    def page(self) -> Any:
        """Primera pestaña del contexto: la que se abre al lanzar el navegador (about:blank).

        Úsala en lugar de ``new_page()`` en la primera navegación para no dejar una
        pestaña about:blank extra. ``new_page()`` sigue creando pestañas adicionales.
        """
        if self._context is None:
            return None
        pages = self._context.pages
        return pages[0] if pages else None

    @property
    def context(self) -> Any:
        return self._context

    @property
    def browser(self) -> Any:
        return self._context.browser if self._context is not None else None

    def __getattr__(self, item: str) -> Any:
        context = self.__dict__.get("_context")
        if context is not None and hasattr(context, item):
            return getattr(context, item)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{item}'")

    # ------------------------------------------------------------------ cierre
    def _cleanup_ephemeral(self) -> None:
        if self._cleanup_path:
            cleanup_dir(self._cleanup_path)
            self._cleanup_path = None

    async def close(self) -> None:
        """Cierra el navegador, limpia el perfil efímero si lo hubiera y libera recursos."""
        for task in list(self._background_tasks):
            task.cancel()
        self._background_tasks.clear()

        if self._context is not None:
            try:
                await self._context.close()
            except Exception:  # noqa: BLE001
                pass
            self._context = None
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:  # noqa: BLE001
                pass
            self._pw = None
        self._cdp_sessions.clear()
        self._started = False
        self._cleanup_ephemeral()

    async def __aenter__(self) -> "AsyncCraxLynx":
        return await self.start()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        await self.close()
        return False

    def __del__(self) -> None:  # pragma: no cover - red de seguridad
        try:
            path = self.__dict__.get("_cleanup_path")
            if path:
                cleanup_dir(path)
        except Exception:  # noqa: BLE001
            pass
