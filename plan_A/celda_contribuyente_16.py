# ============ CELDA CONTRIBUYENTE 16 · El contribuyente del catastro que la lectura anterior perdió ============
# SOLO LECTURA: no escribe nada. No imprime RUC ni nombres. Tarda menos de un minuto.
# La lectura correcta del catastro de transacciones inexistentes da 16 contribuyentes con procesos (registrado: 15).
# Esta celda identifica al que falta (sin mostrarlo), dice por qué se perdió y si sus procesos caen en el
# universo de H2 (base de modelado, inicio desde 2016 y grupos anteriores a la reforma del 7-oct-2025).
import os
import pandas as pd, duckdb
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

os.chdir(r'C:\SERCOP_FINAL')
con = duckdb.connect()
FANT = os.path.join('05_documentos', 'SRI_Catastro_Empresas_Fantasmas.csv')
UNI, PROC = 'plan_A/planA_universo.parquet', 'plan_A/planA_procesos_modelo.parquet'

txt = open(FANT, 'rb').read().decode('latin-1')
registros = [r for r in txt.split('\r\n') if r.strip()]
cab = [c.strip() for c in registros[0].split('|')]
cat = pd.DataFrame([r.split('|') for r in registros[1:]], columns=cab)
k = next(c for c in cab if 'RUC' in c.upper() and 'ESTADO' not in c.upper())
cat['ruc'] = cat[k].str.strip()
cat['tenia_salto_de_linea'] = cat.apply(lambda f: any('\n' in str(v) for v in f.values), axis=1)
con.register('cat', cat[['ruc', 'tenia_salto_de_linea']])

cols_u = con.sql(f"DESCRIBE SELECT * FROM read_parquet('{UNI}')").df().column_name.tolist()
cprov = next(c for c in ('proveedor_ruc_final', 'proveedor_ruc') if c in cols_u)
marca = next((c for c in ('proveedor_fantasma_estado', 'y_fantasma') if c in cols_u), None)
if marca is None:
    raise SystemExit(f'No encuentro la marca del SRI en el universo. Columnas con "fantasma": {[c for c in cols_u if "fantasma" in c.lower()]}')
cond_marca = f"u.{marca} IS NOT NULL" if marca == 'proveedor_fantasma_estado' else f"COALESCE(CAST(u.{marca} AS INTEGER), 0) = 1"

con.sql(f"""CREATE OR REPLACE TABLE pr AS
  SELECT u.ocid, trim(CAST(u.{cprov} AS VARCHAR)) AS ruc, ({cond_marca}) AS marcado_en_la_base,
         year(TRY_CAST(u.fecha_inicio_tender AS DATE)) AS anio,
         TRY_CAST(u.fecha_inicio_tender AS DATE) < DATE '2025-10-07' AS anterior_reforma,
         u.ocid IN (SELECT ocid FROM read_parquet('{PROC}')) AS en_base
  FROM read_parquet('{UNI}') u JOIN cat ON cat.ruc = trim(CAST(u.{cprov} AS VARCHAR))""")

print('=' * 100 + f'\n(1) CONTRIBUYENTES DEL CATASTRO CON PROCESOS, SEGÚN LA MARCA DE LA BASE ({marca})\n' + '=' * 100)
print(con.sql("""SELECT marcado, count(*) AS contribuyentes, sum(procesos) AS procesos FROM (
    SELECT ruc, bool_or(marcado_en_la_base) AS marcado, count(*) AS procesos FROM pr GROUP BY ruc)
  GROUP BY marcado ORDER BY marcado DESC""").df().to_string(index=False))

nuevos = con.sql("SELECT ruc FROM pr GROUP BY ruc HAVING NOT bool_or(marcado_en_la_base)").df().ruc.tolist()
print(f'\nContribuyentes con procesos que la base no tenía marcados: {len(nuevos)}')
for i, r in enumerate(nuevos, 1):
    fila = cat[cat.ruc == r].iloc[0]
    print(f'\n--- Contribuyente nuevo {i} (sin mostrar RUC ni nombre) ---')
    print('Su registro en el catastro tenía un salto de línea dentro de un campo:', 'SÍ' if fila.tenia_salto_de_linea else 'NO')
    sensibles = [k] + [c for c in cab if any(t in c.upper() for t in ('RAZON', 'NOMBRE', 'APELLIDO', 'REPRESENT'))]
    print('Atributos del catastro:', {c: str(fila[c]).strip()[:40] for c in cab if c not in sensibles})
    print(con.sql(f"""SELECT count(*) AS procesos_universo,
        count(*) FILTER (WHERE en_base) AS en_base_de_modelado,
        count(*) FILTER (WHERE en_base AND anio >= 2016) AS puntuados_desde_2016,
        count(*) FILTER (WHERE en_base AND anio >= 2016 AND anterior_reforma) AS en_universo_de_H2,
        min(anio) AS primer_anio, max(anio) AS ultimo_anio
      FROM pr WHERE ruc = '{r}'""").df().T.to_string(header=False))
print('\nListo. No se escribió ningún archivo.')
