"""
Prueba fuera de muestra (walk-forward) - Cruce de medias moviles
-----------------------------------------------------------------
1) ENTRENAMIENTO: con datos SOLO hasta FIN_ENTRENAMIENTO, busca la mejor
   combinacion de medias para cada activo (la que mas gano en ese periodo).
2) PRUEBA: usa esa combinacion en datos que "no conocia" (desde
   INICIO_PRUEBA hasta hoy) y la compara contra comprar y mantener.

Asi se simula lo que te habria pasado de verdad si hubieras elegido la
estrategia en 2021 y la hubieras usado desde 2022.

Necesita backtest.py en la misma carpeta.

Ejecutar:
    uv run optimizar.py
"""

import itertools
import pandas as pd
import matplotlib.pyplot as plt
from backtest import descargar_datos, backtest

# ==================== CONFIGURACION ====================
SIMBOLOS = ["SPY", "QQQ", "AAPL", "BTC-USD", "ETH-USD"]
INICIO = "2010-01-01"
FIN_ENTRENAMIENTO = "2021-12-31"
INICIO_PRUEBA = "2022-01-01"
MEDIAS_CORTAS = [5, 10, 20, 50]
MEDIAS_LARGAS = [20, 50, 100, 200]
CAPITAL = 1000
COMISION = 0.001
# =======================================================


def rendimiento(df, desde, hasta):
    """Capital, retorno y peor caida de estrategia y de mantener en un rango."""
    v = df.loc[desde:hasta]
    out = {}
    for nombre, col in (("est", "ret_estrategia"), ("hold", "ret_mercado")):
        cap = CAPITAL * (1 + v[col]).cumprod()
        out[f"curva_{nombre}"] = cap
        out[f"ret_{nombre}"] = (cap.iloc[-1] / CAPITAL - 1) * 100
        out[f"dd_{nombre}"] = ((cap - cap.cummax()) / cap.cummax()).min() * 100
    return out


def main():
    combos = [(c, l) for c, l in itertools.product(MEDIAS_CORTAS, MEDIAS_LARGAS) if c < l]
    # Se empieza a medir 1 ano despues del inicio de los datos, para que la
    # media de 200 dias ya este calculada.
    resultados, curvas = [], {}

    for simbolo in SIMBOLOS:
        print(f"Descargando {simbolo}...")
        datos = descargar_datos(simbolo, INICIO, None)
        inicio_ent = f"{datos.index[0].year + 1}-01-01"

        # --- Entrenamiento: evaluar todas las combinaciones ---
        entreno, dfs = [], {}
        for corta, larga in combos:
            df = backtest(datos, corta, larga, CAPITAL, COMISION)
            dfs[(corta, larga)] = df
            r_ent = rendimiento(df, inicio_ent, FIN_ENTRENAMIENTO)
            r_pru = rendimiento(df, INICIO_PRUEBA, None)
            entreno.append({"combo": (corta, larga),
                            "ret_ent": r_ent["ret_est"],
                            "ret_pru": r_pru["ret_est"]})

        tabla = pd.DataFrame(entreno)
        elegida = tabla.sort_values("ret_ent", ascending=False).iloc[0]["combo"]
        tabla["rank_pru"] = tabla["ret_pru"].rank(ascending=False).astype(int)
        puesto = int(tabla.loc[tabla["combo"] == elegida, "rank_pru"].iloc[0])

        ent = rendimiento(dfs[elegida], inicio_ent, FIN_ENTRENAMIENTO)
        pru = rendimiento(dfs[elegida], INICIO_PRUEBA, None)
        curvas[simbolo] = (pru["curva_est"], pru["curva_hold"], elegida)

        resultados.append({
            "Activo": simbolo,
            "Elegida": f"{elegida[0]}/{elegida[1]}",
            "Ent. estr %": ent["ret_est"],
            "Ent. mant %": ent["ret_hold"],
            "Prueba estr %": pru["ret_est"],
            "Prueba mant %": pru["ret_hold"],
            "Caida estr %": pru["dd_est"],
            "Caida mant %": pru["dd_hold"],
            "Puesto en prueba": f"{puesto}/{len(combos)}",
            "gana": pru["ret_est"] > pru["ret_hold"],
        })

    r = pd.DataFrame(resultados)
    pd.set_option("display.width", 160)
    print("\n" + "=" * 110)
    print(f" ENTRENAMIENTO: hasta {FIN_ENTRENAMIENTO}   |   PRUEBA: {INICIO_PRUEBA} a hoy (datos que no conocia)")
    print(" Puesto en prueba = que lugar ocupo la combinacion elegida entre todas en el periodo de prueba")
    print("=" * 110)
    print(r.drop(columns="gana").round(1).to_string(index=False))
    print("-" * 110)

    ganadas = int(r["gana"].sum())
    print(f"La estrategia elegida en 2021 le gano a mantener en {ganadas} de {len(r)} activos desde {INICIO_PRUEBA[:4]}.")
    for _, f in r.iterrows():
        signo = "GANO " if f["gana"] else "PERDIO"
        print(f"  {signo} {f['Activo']:8} ({f['Elegida']}): "
              f"{f['Prueba estr %']:+.1f}% vs {f['Prueba mant %']:+.1f}% manteniendo")
    print("\nSi la combinacion que mejor funcionaba en el pasado no funciona en el futuro,")
    print("la estrategia no tiene ventaja real: era suerte con las fechas.\n")
    r.drop(columns="gana").to_csv("resultados_walkforward.csv", index=False)
    print("Detalle guardado en resultados_walkforward.csv\n")

    # --- Grafica: periodo de prueba de cada activo ---
    n = len(curvas)
    fig, axes = plt.subplots(n, 1, figsize=(12, 2.6 * n), sharex=True)
    if n == 1:
        axes = [axes]
    for ax, (simbolo, (est, hold, combo)) in zip(axes, curvas.items()):
        ax.plot(est.index, est, label=f"Estrategia {combo[0]}/{combo[1]}")
        ax.plot(hold.index, hold, label="Comprar y mantener")
        ax.axhline(CAPITAL, color="gray", lw=0.8, ls="--")
        ax.set_title(f"{simbolo} - periodo de prueba (${CAPITAL:,} iniciales)", fontsize=10)
        ax.legend(loc="upper left", fontsize=8)
        ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()


if __name__ == "__main__":
    main()
