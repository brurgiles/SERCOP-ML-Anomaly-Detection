# ============ CELDA MANIFIESTO · Fuentes externas (SRI y Superintendencia): archivos exactos, huellas y conteos ============
# No modifica nada existente. Escribe UN archivo nuevo:
#   plan_A/documentacion/manifiesto_fuentes_externas_AAAA-MM-DD_HHMM.csv
# Qué hace:
#   (A) Huella SHA-256, tamaño y fecha de modificación de los archivos que usó el pipeline (05_documentos y los
#       parquet de 03_resultados) y de los originales descargados (carpeta Descargas).
#   (B) Cuenta filas y RUC distintos de los 24 CSV del catastro del RUC con la misma lectura del cuaderno
#       03_cruce_ruc_sri (separador |, encabezado, UTF-8) y del parquet que usa el Plan A (sri_ruc_catastro.parquet).
#   (C) Explica la diferencia de RUC entre los CSV y el parquet: cuántos son, de qué provincia, si tienen 13 dígitos
#       y si alguno es proveedor o entidad de la base de modelado. NO imprime ningún RUC.
#   (D) Cuenta el catastro de transacciones inexistentes y el directorio de la Superintendencia.
# Tarda unos minutos (las huellas de unos 3 GB de CSV).
import os, glob, hashlib, datetime
import pandas as pd, duckdb
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

BASE = r'C:\SERCOP_FINAL'
DESC = r'C:\Users\<usuario>\Downloads'   # carpeta de Descargas (ruta personal reemplazada al publicar)
os.chdir(BASE)

def sha256(ruta, bloque=8 * 1024 * 1024):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for b in iter(lambda: f.read(bloque), b''):
            h.update(b)
    return h.hexdigest()

def fecha(ruta):
    return datetime.datetime.fromtimestamp(os.path.getmtime(ruta)).strftime('%Y-%m-%d %H:%M:%S')

# ---- (A) Archivos y huellas ----
grupos = [
    ('usado: CSV del catastro del RUC (24)', sorted(glob.glob(os.path.join('05_documentos', 'SRI', 'SRI_RUC_*.csv')))),
    ('usado: catastro de transacciones inexistentes', [os.path.join('05_documentos', 'SRI_Catastro_Empresas_Fantasmas.csv')]),
    ('usado: directorio de la Superintendencia', [os.path.join('05_documentos', 'directorio_companias.xlsx')]),
    ('derivado: parquet del catastro del RUC (Plan A)', [os.path.join('03_resultados', 'sri_ruc_catastro.parquet')]),
    ('derivado: parquet del directorio', [os.path.join('03_resultados', 'directorio_companias.parquet')]),
    ('original descargado: zip del catastro del RUC', sorted(glob.glob(os.path.join(DESC, 'SRI_RUC_*.zip')))),
    ('original descargado: otros', [os.path.join(DESC, n) for n in
        ('SRI_Catastro_Empresas_Fantasmas.csv', 'SRI_Diccionario_Catastro.xlsx', 'directorio_companias.xlsx')]),
]
filas = []
for grupo, rutas in grupos:
    for r in rutas:
        if os.path.exists(r):
            filas.append(dict(grupo=grupo, archivo=os.path.abspath(r), bytes=os.path.getsize(r),
                              modificado=fecha(r), sha256=sha256(r)))
        else:
            filas.append(dict(grupo=grupo, archivo=os.path.abspath(r), bytes=None, modificado=None, sha256='NO EXISTE'))
man = pd.DataFrame(filas)
os.makedirs(os.path.join('plan_A', 'documentacion'), exist_ok=True)
salida = os.path.join('plan_A', 'documentacion', 'manifiesto_fuentes_externas_') + datetime.datetime.now().strftime('%Y-%m-%d_%H%M') + '.csv'
man.to_csv(salida, index=False, encoding='utf-8-sig', mode='x')   # 'x': nunca sobrescribe
print('=' * 100 + '\n(A) ARCHIVOS (huella de 16 caracteres; la completa está en el manifiesto)\n' + '=' * 100)
vista = man.assign(archivo=man.archivo.map(os.path.basename), sha256_16=man.sha256.str[:16]).drop(columns='sha256')
print(vista.to_string(index=False))
print('\nManifiesto escrito en:', salida)
# ¿Los CSV usados salen de los zip descargados? Se compara por nombre de provincia y tamaño del zip no basta;
# lo que sí se puede afirmar: el CSV de 05_documentos es posterior al zip de Descargas.
zips = {os.path.basename(r).replace('.zip', ''): r for r in glob.glob(os.path.join(DESC, 'SRI_RUC_*.zip'))}
duplicados = man[man.archivo.str.contains(r'\(1\)', regex=True)]
if len(duplicados):
    print('\nCopias repetidas en Descargas (se comparan sus huellas con el original):')
    for _, d in duplicados.iterrows():
        orig = d.archivo.replace(' (1)', '')
        h0 = man.loc[man.archivo == orig, 'sha256']
        print(f'  {os.path.basename(d.archivo)}: {"IGUAL" if len(h0) and h0.iloc[0] == d.sha256 else "DISTINTA"} a {os.path.basename(orig)}')

# ---- (B) Conteos del catastro del RUC ----
con = duckdb.connect()
patron = os.path.join(BASE, os.path.join('05_documentos', 'SRI', 'SRI_RUC_*.csv')).replace('\\', '/')
con.sql(f"""CREATE OR REPLACE TABLE csv AS
  SELECT CASE WHEN regexp_full_match(trim(NUMERO_RUC), '[0-9]+') THEN lpad(trim(NUMERO_RUC), 13, '0')
              ELSE trim(NUMERO_RUC) END AS ruc, filename AS archivo
  FROM read_csv('{patron}', delim='|', header=true, encoding='utf-8', all_varchar=true,
                union_by_name=true, filename=true)""")
con.sql("""CREATE OR REPLACE TABLE pq AS
  SELECT CASE WHEN regexp_full_match(trim(CAST(NUMERO_RUC AS VARCHAR)), '[0-9]+')
              THEN lpad(trim(CAST(NUMERO_RUC AS VARCHAR)), 13, '0')
              ELSE trim(CAST(NUMERO_RUC AS VARCHAR)) END AS ruc
  FROM read_parquet('03_resultados/sri_ruc_catastro.parquet')""")
# Los RUC se comparan como texto de 13 dígitos (si el parquet los guardó como número, se recuperan los ceros a la izquierda)
print('Tipo de NUMERO_RUC en el parquet:', con.sql("SELECT typeof(NUMERO_RUC) AS t FROM read_parquet('03_resultados/sri_ruc_catastro.parquet') LIMIT 1").df().t.iloc[0])
print('\n' + '=' * 100 + '\n(B) CATASTRO DEL RUC: CSV usados frente al parquet del Plan A\n' + '=' * 100)
print(con.sql("""SELECT
   (SELECT count(*) FROM csv)                  AS filas_csv,
   (SELECT count(DISTINCT ruc) FROM csv)       AS ruc_distintos_csv,
   (SELECT count(*) FROM pq)                   AS filas_parquet,
   (SELECT count(DISTINCT ruc) FROM pq)        AS ruc_distintos_parquet,
   (SELECT count(DISTINCT ruc) FROM csv WHERE ruc NOT IN (SELECT ruc FROM pq WHERE ruc IS NOT NULL)) AS ruc_csv_no_en_parquet,
   (SELECT count(DISTINCT ruc) FROM pq  WHERE ruc NOT IN (SELECT ruc FROM csv WHERE ruc IS NOT NULL)) AS ruc_parquet_no_en_csv
""").df().T.to_string(header=False))

# ---- (C) Los RUC que están en los CSV y no en el parquet (sin imprimirlos) ----
con.sql("""CREATE OR REPLACE TABLE faltan AS
  SELECT ruc, any_value(archivo) AS archivo, count(*) AS filas
  FROM csv WHERE ruc IS NOT NULL AND ruc NOT IN (SELECT ruc FROM pq WHERE ruc IS NOT NULL) GROUP BY ruc""")
print('\n' + '=' * 100 + '\n(C) RUC DE LOS CSV QUE NO ESTÁN EN EL PARQUET\n' + '=' * 100)
print(con.sql("""SELECT
   count(*) AS ruc,
   count(*) FILTER (WHERE length(ruc) = 13 AND regexp_full_match(ruc, '[0-9]{13}')) AS con_13_digitos,
   count(*) FILTER (WHERE NOT (length(ruc) = 13 AND regexp_full_match(ruc, '[0-9]{13}'))) AS formato_distinto,
   sum(filas) AS filas_en_csv
  FROM faltan""").df().T.to_string(header=False))
print('\nPor archivo de provincia:')
print(con.sql("""SELECT regexp_extract(archivo, 'SRI_RUC_(.+)\\.csv', 1) AS provincia, count(*) AS ruc
  FROM faltan GROUP BY 1 ORDER BY 2 DESC""").df().to_string(index=False))
dimp, dime, proc = 'plan_A/planA_dim_proveedor.parquet', 'plan_A/planA_dim_entidad.parquet', 'plan_A/planA_procesos_modelo.parquet'
print('\n¿Alguno es proveedor o entidad de la base de modelado?')
print(con.sql(f"""SELECT
   count(*) FILTER (WHERE ruc IN (SELECT CAST(ruc AS VARCHAR) FROM read_parquet('{dimp}'))) AS en_dim_proveedor,
   count(*) FILTER (WHERE ruc IN (SELECT CAST(ruc AS VARCHAR) FROM read_parquet('{dime}'))) AS en_dim_entidad,
   count(*) FILTER (WHERE ruc IN (SELECT CAST(proveedor_ruc_final AS VARCHAR) FROM read_parquet('{proc}'))) AS proveedor_en_procesos
  FROM faltan""").df().T.to_string(header=False))

# ---- (D) Transacciones inexistentes y directorio ----
print('\n' + '=' * 100 + '\n(D) OTRAS FUENTES\n' + '=' * 100)
with open(os.path.join('05_documentos', 'SRI_Catastro_Empresas_Fantasmas.csv'), 'rb') as f:
    lineas = [l for l in f.read().splitlines() if l.strip()]
print('Catastro de transacciones inexistentes: líneas no vacías =', len(lineas), '(el archivo no tiene encabezado)')
print(con.sql("""SELECT count(*) AS filas_parquet, count(DISTINCT RUC) AS ruc_distintos, count(*) FILTER (WHERE RUC IS NULL) AS ruc_nulo
  FROM read_parquet('03_resultados/directorio_companias.parquet')""").df().to_string(index=False))
try:
    from openpyxl import load_workbook
    wb = load_workbook(os.path.join('05_documentos', 'directorio_companias.xlsx'), read_only=True)
    for ws in wb.worksheets:
        n = sum(1 for _ in ws.iter_rows(values_only=True))
        print(f'directorio_companias.xlsx, hoja "{ws.title}": {n:,} filas (con encabezado y las filas de título que tenga)')
except Exception as e:
    print('No se pudo leer el xlsx:', e)
print('\nListo. Lo único nuevo es el manifiesto de (A).')
