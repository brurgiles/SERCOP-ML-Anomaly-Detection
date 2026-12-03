# ============ CELDA CIERRE DE FUENTES · Catastro de inexistentes, matriz del RUC y directorio ============
# SOLO LECTURA: no escribe nada. No imprime ningún RUC ni nombre. Tarda dos a cuatro minutos.
# (A) Catastro de transacciones inexistentes: conteo correcto (UTF-8 falla; es latin-1, registros separados
#     por CRLF, con encabezado) frente al 1.041 registrado, y reproducción de la lectura que dio 1.041.
# (B) ¿Cuántos contribuyentes de ese catastro tienen procesos en el universo y en la base de modelado?
#     (lo registrado: 15 contribuyentes y 170 procesos en el universo).
# (C) Los 26 RUC sin fila de matriz (NUMERO_ESTABLECIMIENTO = 1): cuántos procesos de la base tocan y si
#     esos procesos quedaron sin antigüedad del proveedor.
# (D) Filas del directorio de la Superintendencia en el Excel original.
import os, io, glob
import pandas as pd, duckdb
pd.set_option('display.width', 250)

os.chdir(r'C:\SERCOP_FINAL')
con = duckdb.connect()
FANT = os.path.join('05_documentos', 'SRI_Catastro_Empresas_Fantasmas.csv')
UNI, PROC, IND = 'plan_A/planA_universo.parquet', 'plan_A/planA_procesos_modelo.parquet', 'plan_A/planA_indicadores.parquet'

def col_proveedor(ruta):
    cols = con.sql(f"DESCRIBE SELECT * FROM read_parquet('{ruta}')").df().column_name.tolist()
    for c in ('proveedor_ruc_final', 'proveedor_ruc'):
        if c in cols: return c
    raise SystemExit(f'No encuentro la columna del RUC del proveedor en {ruta}. Columnas con "ruc": {[c for c in cols if "ruc" in c.lower()]}')

# ---- (A) Lectura correcta del catastro ----
raw = open(FANT, 'rb').read()
try:
    raw.decode('utf-8'); print('El archivo SÍ es UTF-8 válido')
except UnicodeDecodeError:
    print('El archivo NO es UTF-8 válido: se lee como latin-1')
txt = raw.decode('latin-1')
registros = [r for r in txt.split('\r\n') if r.strip()]
campos = pd.Series([r.count('|') + 1 for r in registros]).value_counts()
print('\n' + '=' * 100 + '\n(A) CATASTRO DE TRANSACCIONES INEXISTENTES\n' + '=' * 100)
n_lf, n_crlf = raw.count(b'\n'), raw.count(b'\r\n')
print(f'Saltos de línea: {n_lf:,} en total, {n_crlf:,} de fin de registro (CRLF); '
      f'los {n_lf - n_crlf:,} restantes están dentro de un campo')
print('Registros (separados por CRLF) por número de campos:', campos.to_dict())
df = pd.DataFrame([r.split('|') for r in registros])
encabezado = df.iloc[0].str.strip().tolist()
tiene_enc = any('RUC' in str(x).upper() for x in encabezado)
print('¿La primera fila es encabezado?', 'SÍ' if tiene_enc else 'NO')
datos = df.iloc[1:] if tiene_enc else df
col_ruc = next((i for i, x in enumerate(encabezado) if 'RUC' in str(x).upper() and 'ESTADO' not in str(x).upper()), 1) if tiene_enc else 1
ruc = datos[col_ruc].str.strip()
ok = ruc.str.fullmatch(r'\d{13}').fillna(False).astype(bool)
print(f'Filas de datos: {len(datos):,} | con RUC de 13 dígitos: {int(ok.sum()):,} | RUC distintos: {ruc[ok].nunique():,} | sin RUC válido: {int((~ok).sum()):,}')
# La lectura que dio 1.041 (cuaderno 15, celda 8): UTF-8 con ignore_errors
ruta_sql = FANT.replace('\\', '/')
for enc in ('utf-8', 'latin-1'):
    try:
        n = con.sql(f"""SELECT count(*) AS n FROM read_csv('{ruta_sql}', header=true, all_varchar=true,
                       encoding='{enc}', delim='|', ignore_errors=true)""").df().n.iloc[0]
        print(f'Lectura de DuckDB con encoding={enc}, delim="|", ignore_errors=true: {int(n):,} filas')
    except Exception as e:
        print(f'Lectura con encoding={enc} falla: {str(e)[:120]}')
con.register('cat', pd.DataFrame({'ruc': ruc[ok].unique()}))

# ---- (B) Contribuyentes del catastro con procesos ----
print('\n' + '=' * 100 + '\n(B) CONTRIBUYENTES DEL CATASTRO CON PROCESOS EN SERCOP\n' + '=' * 100)
for nombre, ruta in (('universo (2.785.355 procesos)', UNI), ('base de modelado (446.677)', PROC)):
    c = col_proveedor(ruta)
    r = con.sql(f"""SELECT count(DISTINCT p.r) AS contribuyentes, count(*) AS procesos
       FROM (SELECT trim(CAST({c} AS VARCHAR)) AS r FROM read_parquet('{ruta}')) p
       JOIN cat ON cat.ruc = p.r""").df().iloc[0]
    print(f'{nombre}: {int(r.contribuyentes)} contribuyentes, {int(r.procesos):,} procesos')
print('Registrado: 15 contribuyentes y 170 procesos en el universo; 108 procesos en P1 (sección 11.11 del registro).')

# ---- (C) RUC sin fila de matriz ----
print('\n' + '=' * 100 + '\n(C) RUC DEL CATASTRO SIN FILA DE MATRIZ (NUMERO_ESTABLECIMIENTO = 1)\n' + '=' * 100)
patron = os.path.join(os.getcwd(), '05_documentos', 'SRI', 'SRI_RUC_*.csv').replace('\\', '/')
con.sql(f"""CREATE OR REPLACE TABLE sinmatriz AS
  SELECT trim(NUMERO_RUC) AS ruc FROM read_csv('{patron}', delim='|', header=true, encoding='utf-8', all_varchar=true, union_by_name=true)
  GROUP BY 1 HAVING count(*) FILTER (WHERE TRY_CAST(NUMERO_ESTABLECIMIENTO AS INTEGER) = 1) = 0""")
cp = col_proveedor(PROC)
print(con.sql(f"""SELECT (SELECT count(*) FROM sinmatriz) AS ruc_sin_matriz,
    count(DISTINCT p.r) AS proveedores_de_la_base, count(*) AS procesos_de_la_base,
    count(*) FILTER (WHERE i.ind_antiguedad_dias IS NULL) AS procesos_sin_antiguedad
  FROM (SELECT ocid, trim(CAST({cp} AS VARCHAR)) AS r FROM read_parquet('{PROC}')) p
  JOIN sinmatriz s ON s.ruc = p.r
  LEFT JOIN read_parquet('{IND}') i USING (ocid)""").df().T.to_string(header=False))

# ---- (D) Directorio de la Superintendencia (Excel original) ----
print('\n' + '=' * 100 + '\n(D) DIRECTORIO DE LA SUPERINTENDENCIA, EXCEL ORIGINAL\n' + '=' * 100)
hojas = pd.read_excel(os.path.join('05_documentos', 'directorio_companias.xlsx'), sheet_name=None, header=None, dtype=str)
for h, d in hojas.items():
    print(f'Hoja "{h}": {len(d):,} filas leídas (incluye encabezado y filas de título), {d.shape[1]} columnas')
print('Parquet del pipeline: 223.027 filas (ver la salida anterior).')
print('\nListo. No se escribió ningún archivo.')
