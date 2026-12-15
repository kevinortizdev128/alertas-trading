"""
Backtester sencillo - Cruce de medias moviles
------------------------------------------------
Prueba una estrategia con datos historicos reales y la compara contra
"comprar y mantener". NO opera con dinero real.

Instalar (una sola vez):
    pip install yfinance pandas matplotlib

Ejecutar:
    python backtest.py
"""

import sys
import pandas as pd
import matplotlib.pyplot as plt
import yfinance as yf

# ==================== CONFIGURACION ====================
SIMBOLO = "SPY"      # Ej: "BTC-USD", "ETH-USD", "AAPL", "SPY", "TSLA"
INICIO = "2005-01-01"
FIN = None               # None = hasta hoy
CAPITAL_INICIAL = 1000   # en dolares
MEDIA_CORTA = 50        # dias
MEDIA_LARGA = 200        # dias
COMISION = 0.001         # 0.1% por operacion (compra o venta)
# =======================================================


def descargar_datos(simbolo, inicio, fin):
    df = yf.download(simbolo, start=inicio, end=fin, progress=False, auto_adjust=True)
    if df.empty:
        sys.exit(f"No se pudieron descargar datos para {simbolo}. Revisa el simbolo o tu conexion.")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Close"]].dropna()


def backtest(df, corta, larga, capital, comision):
    df = df.copy()
    df["MA_corta"] = df["Close"].rolling(corta).mean()
    df["MA_larga"] = df["Close"].rolling(larga).mean()

    # Senal: 1 = estar comprado, 0 = estar fuera. Se usa la senal de AYER
    # para operar HOY (evita "ver el futuro").
    df["senal"] = (df["MA_corta"] > df["MA_larga"]).astype(int)
    df["posicion"] = df["senal"].shift(1).fillna(0)

    df["ret_mercado"] = df["Close"].pct_change().fillna(0)
    cambios = df["posicion"].diff().abs().fillna(0)
    df["ret_estrategia"] = df["posicion"] * df["ret_mercado"] - cambios * comision

    df["capital_estrategia"] = capital * (1 + df["ret_estrategia"]).cumprod()
    df["capital_mantener"] = capital * (1 + df["ret_mercado"]).cumprod()
    df["entradas"] = (df["posicion"].diff() == 1)
    df["salidas"] = (df["posicion"].diff() == -1)
    return df


def metricas(serie_capital, capital):
    final = serie_capital.iloc[-1]
    retorno = (final / capital - 1) * 100
    pico = serie_capital.cummax()
    drawdown = ((serie_capital - pico) / pico).min() * 100
    return final, retorno, drawdown


def operaciones(df):
    """Lista de operaciones cerradas con su ganancia/perdida en %."""
    ops, precio_entrada = [], None
    for fecha, fila in df.iterrows():
        if fila["entradas"]:
            precio_entrada = fila["Close"]
        elif fila["salidas"] and precio_entrada is not None:
            ops.append((fila["Close"] / precio_entrada - 1) * 100)
            precio_entrada = None
    return ops


def main():
    print(f"Descargando {SIMBOLO}...")
    df = descargar_datos(SIMBOLO, INICIO, FIN)
    df = backtest(df, MEDIA_CORTA, MEDIA_LARGA, CAPITAL_INICIAL, COMISION)

    f_e, r_e, dd_e = metricas(df["capital_estrategia"], CAPITAL_INICIAL)
    f_m, r_m, dd_m = metricas(df["capital_mantener"], CAPITAL_INICIAL)
    ops = operaciones(df)
    ganadoras = sum(1 for o in ops if o > 0)

    print("\n" + "=" * 50)
    print(f" {SIMBOLO}  |  {df.index[0].date()} a {df.index[-1].date()}")
    print("=" * 50)
    print(f"{'':22}{'Estrategia':>13}{'Mantener':>13}")
    print(f"{'Capital final ($)':22}{f_e:>13,.2f}{f_m:>13,.2f}")
    print(f"{'Retorno total (%)':22}{r_e:>13.1f}{r_m:>13.1f}")
    print(f"{'Peor caida (%)':22}{dd_e:>13.1f}{dd_m:>13.1f}")
    print("-" * 50)
    print(f"Operaciones cerradas: {len(ops)}")
    if ops:
        print(f"Ganadoras: {ganadoras} ({ganadoras / len(ops) * 100:.0f}%)")
        print(f"Mejor: {max(ops):.1f}%   Peor: {min(ops):.1f}%")
    print("=" * 50)
    if r_e > r_m:
        print("La estrategia le gano a comprar y mantener en este periodo.")
    else:
        print("Comprar y mantener le gano a la estrategia en este periodo.")
    print("Ojo: que funcione en el pasado NO garantiza que funcione en el futuro.\n")

    # Graficas
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    ax1.plot(df.index, df["Close"], label="Precio", color="#444", lw=1)
    ax1.plot(df.index, df["MA_corta"], label=f"Media {MEDIA_CORTA}", lw=1)
    ax1.plot(df.index, df["MA_larga"], label=f"Media {MEDIA_LARGA}", lw=1)
    ax1.scatter(df.index[df["entradas"]], df["Close"][df["entradas"]], marker="^", color="green", s=60, label="Compra")
    ax1.scatter(df.index[df["salidas"]], df["Close"][df["salidas"]], marker="v", color="red", s=60, label="Venta")
    ax1.set_title(f"{SIMBOLO} - Cruce de medias {MEDIA_CORTA}/{MEDIA_LARGA}")
    ax1.legend(loc="upper left")
    ax1.grid(alpha=0.3)

    ax2.plot(df.index, df["capital_estrategia"], label="Estrategia")
    ax2.plot(df.index, df["capital_mantener"], label="Comprar y mantener")
    ax2.set_title(f"Evolucion de ${CAPITAL_INICIAL:,}")
    ax2.legend(loc="upper left")
    ax2.grid(alpha=0.3)

    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    main()
