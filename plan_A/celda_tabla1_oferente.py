# ============ CELDA TABLA 1 · Oferente único, mediana y proveedores y entidades distintos ============
# SOLO LECTURA: no escribe nada. No imprime RUC ni procesos. Tarda menos de un minuto.
# (A) Comprueba la huella de planA_procesos_modelo (la del preregistro) y sus 446.677 filas.
# (B) Reproduce la Tabla 1 por familia: procesos, monto, mediana y % con un solo oferente
#     (sobre los procesos con número de oferentes registrado). Valores de la tesis al lado, para comparar.
# (C) Cuenta proveedores y entidades distintos en la base y en los procesos puntuados (desde 2016).
import os, hashlib
import pandas as pd, duckdb
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

os.chdir(r'C:\SERCOP_FINAL')
PROC = 'plan_A/planA_procesos_modelo.parquet'
HUELLA = 'adb1768ebd2dd83a'
con = duckdb.connect()

# ---- (A) Huella y filas ----
h = hashlib.sha256()
with open(PROC, 'rb') as f:
    for bloque in iter(lambda: f.read(1 << 24), b''):
        h.update(bloque)
print('Huella de planA_procesos_modelo:', h.hexdigest()[:16], '| IGUAL' if h.hexdigest().startswith(HUELLA) else '| DISTINTA')
if not h.hexdigest().startswith(HUELLA):
    raise SystemExit('La huella no coincide con la del preregistro: no sigo.')
cols = con.sql(f"DESCRIBE SELECT * FROM read_parquet('{PROC}')").df().column_name.tolist()
def una(*opciones):
    for c in opciones:
        if c in cols: return c
    raise SystemExit(f'No encuentro ninguna de {opciones}. Columnas parecidas: {[c for c in cols if any(o.split("_")[0] in c for o in opciones)]}')
FAM = una('familia_procedimiento', 'familia')
OFE = una('n_oferentes', 'ind_n_oferentes', 'numberOfTenderers')
PRV = una('proveedor_ruc_final', 'proveedor_ruc')
ENT = una('entidad_ruc', 'buyer_ruc')
n = con.sql(f"SELECT count(*) AS n FROM read_parquet('{PROC}')").df().n.iloc[0]
print(f'Filas: {int(n):,} (esperado 446.677) | columnas usadas: {FAM}, monto_final, {OFE}, {PRV}, {ENT}, fecha_inicio_tender')

# ---- (B) Tabla 1 ----
TESIS = {'Subasta inversa electrónica': (26608, 22.21), 'Licitación': (93209, 24.30), 'Régimen especial': (22643, 98.57),
         'Cotización': (271879, 25.40), 'Menor cuantía': (34792, 45.41), 'Contratación directa': (12000, 100.00),
         'Lista corta': (135171, 48.47), 'Concurso público': (62833, 25.90), 'TOTAL': (28209, 46.94)}
base = f"""SELECT {FAM} AS familia, monto_final AS monto, TRY_CAST({OFE} AS DOUBLE) AS ofe FROM read_parquet('{PROC}')"""
q = f"""SELECT familia, count(*) AS procesos, round(sum(monto)/1e6, 1) AS monto_MM, median(monto) AS mediana,
          count(ofe) AS con_oferentes, count(*) FILTER (WHERE ofe = 1) AS un_oferente,
          count(*) FILTER (WHERE ofe = 0) AS cero_oferentes,
          round(100.0 * count(*) FILTER (WHERE ofe = 1) / count(ofe), 2) AS pct_un_oferente
        FROM ({base}) GROUP BY ROLLUP (familia) ORDER BY monto_MM DESC"""
t = con.sql(q).df()
t['familia'] = t['familia'].fillna('TOTAL')
t['mediana'] = t['mediana'].round(1)
t['mediana_tesis'] = t.familia.map(lambda x: TESIS.get(x, (None, None))[0])
t['pct_tesis'] = t.familia.map(lambda x: TESIS.get(x, (None, None))[1])
print('\n' + '=' * 110 + '\n(B) TABLA 1: OFERENTE ÚNICO Y MEDIANA, FRENTE A LA TESIS\n' + '=' * 110)
print(t.to_string(index=False))
print('\nNombres de familia que no coinciden con la tesis:', [f for f in t.familia if f not in TESIS] or 'ninguno')
print('Percentiles de oferentes en el total (para ver si hay valores raros):')
print(con.sql(f"SELECT min(ofe) AS min, quantile_cont(ofe, 0.5) AS mediana, max(ofe) AS max, count(*) - count(ofe) AS nulos FROM ({base})").df().to_string(index=False))

# ---- (C) Proveedores y entidades distintos ----
print('\n' + '=' * 110 + '\n(C) PROVEEDORES Y ENTIDADES DISTINTOS (solo conteos)\n' + '=' * 110)
print(con.sql(f"""SELECT 'base de modelado' AS universo, count(*) AS procesos,
        count(DISTINCT {PRV}) AS proveedores, count(DISTINCT {ENT}) AS entidades,
        count(*) - count({PRV}) AS sin_proveedor, count(*) - count({ENT}) AS sin_entidad
      FROM read_parquet('{PROC}')
      UNION ALL
      SELECT 'puntuados (desde 2016)', count(*), count(DISTINCT {PRV}), count(DISTINCT {ENT}),
        count(*) - count({PRV}), count(*) - count({ENT})
      FROM read_parquet('{PROC}') WHERE TRY_CAST(fecha_inicio_tender AS DATE) >= DATE '2016-01-01'""").df().to_string(index=False))
print('En la tesis (3.1.5 y 1.4.1): 62.613 proveedores y 3.774 entidades en la base de modelado.')
print('\nListo. No se escribió ningún archivo.')
