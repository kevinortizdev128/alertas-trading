"""
Alertas de cruce de medias por Telegram
----------------------------------------
Revisa los activos configurados con velas DIARIAS ya cerradas y te manda
un mensaje por Telegram cuando la media corta cruza a la larga (igual que
el indicador "Cruce de medias 5/100" de TradingView).

Primera vez:
  1. Abre config_telegram.json y pega tu token del bot (BotFather).
  2. En Telegram, abre tu bot y mandale cualquier mensaje (ej: "hola").
  3. Ejecuta:  uv run alertas.py --setup     (guarda tu chat_id)
  4. Ejecuta:  uv run alertas.py --prueba    (te manda el estado actual)

Uso diario (o programado en Windows):
  uv run alertas.py
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
import yfinance as yf

# ==================== CONFIGURACION ====================
# activo: (media corta, media larga)
ACTIVOS = {
    "BTC-USD": (5, 100),
    "ETH-USD": (5, 100),
}
# =======================================================

CARPETA = Path(__file__).parent
CONFIG = CARPETA / "config_telegram.json"
ESTADO = CARPETA / "estado_alertas.json"


def leer_json(ruta, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return defecto


def guardar_json(ruta, datos):
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def cargar_config():
    # En GitHub Actions (u otro servidor) se usan variables de entorno
    if os.environ.get("TELEGRAM_TOKEN"):
        return {"token": os.environ["TELEGRAM_TOKEN"],
                "chat_id": os.environ.get("TELEGRAM_CHAT_ID", "")}
    cfg = leer_json(CONFIG, None)
    if cfg is None:
        guardar_json(CONFIG, {"token": "PEGA_AQUI_TU_TOKEN", "chat_id": ""})
        sys.exit(f"Cree {CONFIG.name}. Abrelo, pega tu token del bot y vuelve a ejecutar.")
    if not cfg.get("token") or "PEGA_AQUI" in cfg["token"]:
        sys.exit(f"Falta el token en {CONFIG.name}.")
    return cfg


def telegram(cfg, metodo, **params):
    url = f"https://api.telegram.org/bot{cfg['token']}/{metodo}"
    r = requests.post(url, data=params, timeout=20)
    datos = r.json()
    if not datos.get("ok"):
        sys.exit(f"Error de Telegram: {datos.get('description', r.text)}")
    return datos["result"]


def setup(cfg):
    bot = telegram(cfg, "getMe")
    print(f"Token valido del bot: @{bot['username']}  (nombre: {bot.get('first_name')})")
    updates = telegram(cfg, "getUpdates")
    print(f"Actualizaciones recibidas: {len(updates)}")
    for u in updates:
        print("  -", [k for k in u if k != "update_id"])
    chats = []
    for u in updates:
        for k in ("message", "edited_message", "my_chat_member"):
            if k in u and "chat" in u[k]:
                chats.append(u[k]["chat"])
    if not chats:
        sys.exit(f"No encontre mensajes. Abre https://t.me/{bot['username']} , dale Start, "
                 "mandale 'hola' y vuelve a ejecutar --setup.")
    chat = chats[-1]
    cfg["chat_id"] = str(chat["id"])
    guardar_json(CONFIG, cfg)
    nombre = chat.get("first_name") or chat.get("title") or ""
    telegram(cfg, "sendMessage", chat_id=cfg["chat_id"],
             text=f"✅ Listo {nombre}. Aqui te llegaran las alertas de cruce de medias.")
    print(f"chat_id guardado ({cfg['chat_id']}). Revisa Telegram.")


def analizar(simbolo, corta, larga):
    df = yf.download(simbolo, period="1y", interval="1d", progress=False, auto_adjust=True)
    if df.empty:
        return None
    if hasattr(df.columns, "levels"):
        df.columns = df.columns.get_level_values(0)
    # Quitar la vela de HOY (todavia no cierra). Las velas diarias cripto cierran a las 00:00 UTC.
    hoy_utc = datetime.now(timezone.utc).date()
    if df.index[-1].date() >= hoy_utc:
        df = df.iloc[:-1]
    close = df["Close"]
    ma_c = close.rolling(corta).mean()
    ma_l = close.rolling(larga).mean()
    dentro_hoy = ma_c.iloc[-1] > ma_l.iloc[-1]
    dentro_ayer = ma_c.iloc[-2] > ma_l.iloc[-2]
    senal = None
    if dentro_hoy and not dentro_ayer:
        senal = "COMPRA"
    elif not dentro_hoy and dentro_ayer:
        senal = "VENTA"
    return {
        "fecha": str(df.index[-1].date()),
        "precio": float(close.iloc[-1]),
        "ma_c": float(ma_c.iloc[-1]),
        "ma_l": float(ma_l.iloc[-1]),
        "dentro": bool(dentro_hoy),
        "senal": senal,
    }


def texto_estado(simbolo, corta, larga, a):
    estado = "🟢 DENTRO (comprado)" if a["dentro"] else "🔴 FUERA (sin posicion)"
    dist = (a["ma_c"] / a["ma_l"] - 1) * 100
    return (f"{simbolo}  ({a['fecha']})\n"
            f"Precio: ${a['precio']:,.2f}\n"
            f"Media {corta}: ${a['ma_c']:,.2f}  |  Media {larga}: ${a['ma_l']:,.2f}\n"
            f"Distancia entre medias: {dist:+.1f}%\n"
            f"Estado: {estado}")


def main():
    cfg = cargar_config()
    if "--setup" in sys.argv:
        return setup(cfg)
    if not cfg.get("chat_id"):
        sys.exit("Falta el chat_id. Ejecuta primero: uv run alertas.py --setup")

    prueba = "--prueba" in sys.argv
    estado_prev = leer_json(ESTADO, {})
    mensajes, resumen = [], []

    for simbolo, (corta, larga) in ACTIVOS.items():
        a = analizar(simbolo, corta, larga)
        if a is None:
            print(f"No se pudieron descargar datos de {simbolo}")
            continue
        clave = f"{simbolo}_{corta}_{larga}"
        resumen.append(texto_estado(simbolo, corta, larga, a))
        print(f"{simbolo}: {'DENTRO' if a['dentro'] else 'FUERA'}  senal={a['senal']}  ({a['fecha']})")

        # Evita mandar la misma alerta dos veces si el script corre mas de una vez al dia
        if a["senal"] and estado_prev.get(clave) != a["fecha"]:
            icono = "🟢🚀" if a["senal"] == "COMPRA" else "🔴⚠️"
            mensajes.append(f"{icono} SEÑAL DE {a['senal']} - {simbolo}\n\n"
                            + texto_estado(simbolo, corta, larga, a)
                            + "\n\n(Recuerda: ejecútala en tu cuenta DEMO y anótala)")
            estado_prev[clave] = a["fecha"]

    guardar_json(ESTADO, estado_prev)

    for m in mensajes:
        telegram(cfg, "sendMessage", chat_id=cfg["chat_id"], text=m)
    if prueba:
        telegram(cfg, "sendMessage", chat_id=cfg["chat_id"],
                 text="📊 Estado actual\n\n" + "\n\n".join(resumen))
    print(f"Listo. Alertas enviadas: {len(mensajes)}" + (" (+ mensaje de prueba)" if prueba else ""))


if __name__ == "__main__":
    main()
