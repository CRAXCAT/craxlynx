from craxlynx.sync_api import CraxLynx

with CraxLynx(os="windows", locale="es-ES") as browser:
    page = browser.new_page()
    page.goto("https://sso.crunchyroll.com/es-es/register?return_url=%2Fauthorize%3Fclient_id%3Dkmj7imhjt_q90lcbzzsj%26redirect_uri%3Dhttps%253A%252F%252Fwww.crunchyroll.com%252Fpremium%252Fredirects%26response_type%3Dcookie%26state%3Dactive_promo%253Dfalse%2526ref%253D%2526selected_promotion%253D2732%2526selected_sku%253Dcr_fan_pack.1_month")
    print(page.title())
    input("Presiona Enter para cerrar...")