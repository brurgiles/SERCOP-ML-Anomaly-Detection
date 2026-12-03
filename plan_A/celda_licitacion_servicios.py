# ============ CELDA LICITACIÓN · Qué son las licitaciones de servicios de monto bajo y por qué cae la mediana ============
# SOLO LECTURA: no escribe nada. No imprime RUC ni procesos. Tarda menos de un minuto.
# (A) Huella de planA_procesos_modelo. (B) Columnas de tipo de procedimiento que trae la base.
# (C) Licitación del período anterior por objeto y por prefijo del código del proceso (lo que va en el ocid
#     después de "ocds-5wno2w-", por ejemplo LICO, LICS, LICBS): procesos y mediana.
# (D) Lo mismo por año de inicio, para ver si la caída de 2015 a 2019 es un cambio de composición.
import os, re, hashlib
import pandas as pd, duckdb
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30); pd.set_option('display.max_rows', 200)

os.chdir(r'C:\SERCOP_FINAL')
PROC = 'plan_A/planA_procesos_modelo.parquet'
con = duckdb.connect()

h = hashlib.sha256()
with open(PROC, 'rb') as f:
    for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
print('Huella:', h.hexdigest()[:16], '| IGUAL' if h.hexdigest().startswith('adb1768ebd2dd83a') else '| DISTINTA')
if not h.hexdigest().startswith('adb1768ebd2dd83a'):
    raise SystemExit('La huella no coincide: no sigo.')

cols = con.sql(f"DESCRIBE SELECT * FROM read_parquet('{PROC}')").df().column_name.tolist()
cand = [c for c in cols if re.search(r'(method|metodo|tipo|procedim|detail)', c, re.I) and 'ruc' not in c.lower()]
print('\n(B) Columnas de tipo de procedimiento en la base:', cand)

# Prefijo del código del proceso: el primer tramo después de "ocds-5wno2w-"
base = f"""SELECT familia_procedimiento AS familia, categoria_principal AS objeto, monto_final AS monto,
             year(TRY_CAST(fecha_inicio_tender AS DATE)) AS anio,
             split_part(regexp_replace(ocid, '^ocds-[a-z0-9]+-', ''), '-', 1) AS prefijo
             {''.join(f', CAST({c} AS VARCHAR) AS {c}' for c in cand)}
           FROM read_parquet('{PROC}')
           WHERE TRY_CAST(fecha_inicio_tender AS DATE) < DATE '2025-10-07'
             AND lower(familia_procedimiento) LIKE 'licitaci%'"""
con.sql(f"CREATE OR REPLACE TABLE lic AS {base}")
print(f"\nLicitaciones del período anterior: {con.sql('SELECT count(*) n FROM lic').df().n.iloc[0]:,} (registro: 10.496)")

print('\n' + '=' * 100 + '\n(C) POR OBJETO Y PREFIJO DEL CÓDIGO\n' + '=' * 100)
print(con.sql("""SELECT objeto, prefijo, count(*) AS procesos, round(median(monto), 1) AS mediana,
                    round(100.0 * count(*) FILTER (WHERE monto < 50000) / count(*), 1) AS pct_bajo_50mil
                 FROM lic GROUP BY 1, 2 HAVING count(*) >= 20 ORDER BY objeto, procesos DESC""").df().to_string(index=False))
for c in cand:
    print(f'\nPor objeto y {c} (los 10 valores más frecuentes en servicios):')
    print(con.sql(f"""SELECT {c}, count(*) AS procesos, round(median(monto), 1) AS mediana
                      FROM lic WHERE objeto = 'services' GROUP BY 1 ORDER BY 2 DESC LIMIT 10""").df().to_string(index=False))

print('\n' + '=' * 100 + '\n(D) POR AÑO: PARTE DE SERVICIOS Y MEDIANA POR OBJETO\n' + '=' * 100)
print(con.sql("""SELECT anio, count(*) AS procesos,
                    round(100.0 * count(*) FILTER (WHERE objeto = 'services') / count(*), 1) AS pct_servicios,
                    round(median(monto), 1) AS mediana_total,
                    round(median(monto) FILTER (WHERE objeto = 'services'), 1) AS mediana_servicios,
                    round(median(monto) FILTER (WHERE objeto = 'works'), 1) AS mediana_obras,
                    round(median(monto) FILTER (WHERE objeto = 'goods'), 1) AS mediana_bienes
                 FROM lic GROUP BY 1 ORDER BY 1""").df().to_string(index=False))
print('\nPrefijos por año (procesos):')
print(con.sql("""PIVOT (SELECT anio, prefijo FROM lic WHERE prefijo IN
                   (SELECT prefijo FROM lic GROUP BY 1 ORDER BY count(*) DESC LIMIT 6))
                 ON prefijo USING count(*) GROUP BY anio ORDER BY anio""").df().to_string(index=False))
print('\nListo. No se escribió ningún archivo.')
