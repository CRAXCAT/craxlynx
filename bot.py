from craxlynx.sync_api import CraxLynx

with CraxLynx(os="windows", locale="es-ES") as browser:
    page = browser.new_page()
    page.goto("https://example.com")
    print(page.title())