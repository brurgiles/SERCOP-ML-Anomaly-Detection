# ============ CELDA SENSIBILIDAD · Indicador de precio de la subasta con el precio por unidad ============
# Análisis EXPLORATORIO y DESCRIPTIVO, posterior al preregistro. SOLO LECTURA: no escribe ningún archivo
# y no cambia la corrida congelada. No usa RUC. Tarda uno o dos minutos.
#
# Qué hace:
#   (A) Control: recalcula el z de precio con la regla original (referencia CPC5 x unidad x familia x año, con
#       retroceso a CPC5, CPC3 y familia si hay menos de 30 procesos; z = (ln p - mediana) / (1,4826 x MAD))
#       y su percentil a mitad de salto dentro de familia x período. Tiene que reproducir lo que hay en
#       planA_indicadores. Si no lo reproduce, se detiene y no compara nada.
#   (B) Versión corregida: en la subasta usa precio por unidad = valor del ítem / cantidad. Las demás familias
#       no cambian (la referencia se arma dentro de cada familia).
#   (C) Compara las dos versiones en la subasta: correlación de percentiles y procesos en las colas.
#   (D) Exposición de la lista del objetivo 6: cuántas subastas priorizadas mencionan el precio en "explica".
import os
import duckdb
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

os.chdir(r'C:\SERCOP_FINAL')
P = 'plan_A/planA_procesos_modelo.parquet'
J = '03_resultados/c15_complemento_json.parquet'
I = 'plan_A/planA_indicadores.parquet'
L = 'modelos/20261121_2235_objetivo6/lista_objetivo6.csv'
for f in (P, J, I, L):
    if not os.path.exists(f):
        raise SystemExit(f'Falta {f}. Copia este mensaje y se corrige antes de seguir.')

con = duckdb.connect()
con.sql(f"""CREATE OR REPLACE TABLE h AS
  SELECT i.ocid, i.familia AS fam, i.periodo, year(p.fecha_inicio_tender) AS anio,
         substr(regexp_replace(CAST(j.j_item_cpc AS VARCHAR),'[^0-9]','','g'),1,5) AS cpc5,
         substr(regexp_replace(CAST(j.j_item_cpc AS VARCHAR),'[^0-9]','','g'),1,3) AS cpc3,
         upper(trim(COALESCE(CAST(j.j_item_unidad AS VARCHAR),'(sin unidad)'))) AS unidad,
         j.j_item_precio_unit AS pu, j.j_item_cantidad AS q,
         i.ind_desv_precio_unit_z AS z_base, i.pct_precio_alto AS pct_base
  FROM read_parquet('{I}') i
  JOIN read_parquet('{P}') p USING (ocid)
  LEFT JOIN read_parquet('{J}') j USING (ocid)""")
n_h = int(con.sql("SELECT count(*) AS n FROM h").df().n.iloc[0])
print(f'Procesos: {n_h:,}')

def calcular(col_precio, sufijo):
    """Regla del precio de planA.ipynb (bloque NIV) y percentil a mitad de salto de pruebas.ipynb (celda 46)."""
    con.sql(f"""CREATE OR REPLACE TABLE b_{sufijo} AS
      SELECT ocid, fam, periodo, anio, cpc5, cpc3, unidad, {col_precio} AS precio,
             ln(greatest({col_precio}, 0.01)) AS lpu FROM h""")
    niveles = [('n1', ['cpc5', 'unidad', 'fam', 'anio']), ('n2', ['cpc5', 'fam', 'anio']),
               ('n3', ['cpc3', 'fam', 'anio']), ('n4', ['fam', 'anio'])]
    for nom, cols in niveles:
        k = ', '.join(cols); kh = ', '.join(f'b.{c}' for c in cols)
        con.sql(f"""CREATE OR REPLACE TABLE m_{nom}_{sufijo} AS
          SELECT {k}, count(lpu) AS n, median(lpu) AS md FROM b_{sufijo} WHERE precio IS NOT NULL GROUP BY {k}""")
        con.sql(f"""CREATE OR REPLACE TABLE d_{nom}_{sufijo} AS
          SELECT {kh}, any_value(x.n) AS n, any_value(x.md) AS md, median(abs(b.lpu - x.md)) AS mad
          FROM b_{sufijo} b JOIN m_{nom}_{sufijo} x USING ({k}) WHERE b.precio IS NOT NULL GROUP BY {kh}""")
    con.sql(f"""CREATE OR REPLACE TABLE z_{sufijo} AS
      WITH r AS (
        SELECT b.ocid, b.fam, b.periodo, b.precio, b.lpu,
          CASE WHEN a.n>=30 THEN a.md WHEN c2.n>=30 THEN c2.md WHEN c3.n>=30 THEN c3.md WHEN c4.n>=30 THEN c4.md END AS md,
          CASE WHEN a.n>=30 THEN a.mad WHEN c2.n>=30 THEN c2.mad WHEN c3.n>=30 THEN c3.mad WHEN c4.n>=30 THEN c4.mad END AS mad
        FROM b_{sufijo} b
        LEFT JOIN d_n1_{sufijo} a  ON a.cpc5=b.cpc5 AND a.unidad=b.unidad AND a.fam=b.fam AND a.anio=b.anio
        LEFT JOIN d_n2_{sufijo} c2 ON c2.cpc5=b.cpc5 AND c2.fam=b.fam AND c2.anio=b.anio
        LEFT JOIN d_n3_{sufijo} c3 ON c3.cpc3=b.cpc3 AND c3.fam=b.fam AND c3.anio=b.anio
        LEFT JOIN d_n4_{sufijo} c4 ON c4.fam=b.fam AND c4.anio=b.anio)
      SELECT ocid, fam, periodo,
             CASE WHEN mad > 0 AND precio IS NOT NULL THEN (lpu - md) / (1.4826 * mad) END AS z
      FROM r""")
    con.sql(f"""CREATE OR REPLACE TABLE p_{sufijo} AS
      WITH e AS (
        SELECT ocid, z AS x,
               CASE WHEN n_fp >= 30 THEN fam || '|' || periodo WHEN n_f >= 30 THEN fam ELSE 'GLOBAL' END AS grupo
        FROM (SELECT ocid, fam, periodo, z,
                     count(*) OVER (PARTITION BY fam, periodo) AS n_fp,
                     count(*) OVER (PARTITION BY fam) AS n_f
              FROM z_{sufijo} WHERE z IS NOT NULL))
      SELECT ocid,
             cume_dist() OVER (PARTITION BY grupo ORDER BY x ASC)
             - (count(*) OVER (PARTITION BY grupo, x))::DOUBLE / (2.0 * count(*) OVER (PARTITION BY grupo)) AS pct
      FROM e""")

# ---- (A) Control con el precio original ----
calcular('pu', 'orig')
print('\n' + '=' * 100 + '\n(A) CONTROL: ¿la regla recalculada reproduce el indicador congelado?\n' + '=' * 100)
ctrl = con.sql("""SELECT count(*) AS procesos,
    count(*) FILTER (WHERE (z.z IS NULL AND h.z_base IS NULL) OR abs(z.z - h.z_base) < 1e-9) AS z_igual,
    count(*) FILTER (WHERE NOT ((z.z IS NULL AND h.z_base IS NULL) OR abs(z.z - h.z_base) < 1e-9)
                     OR (z.z IS NULL) <> (h.z_base IS NULL)) AS z_distinto,
    count(*) FILTER (WHERE (p.pct IS NULL AND h.pct_base IS NULL) OR abs(p.pct - h.pct_base) < 1e-9) AS pct_igual
  FROM h JOIN z_orig z USING (ocid) LEFT JOIN p_orig p USING (ocid)""").df()
print(ctrl.to_string(index=False))
if int(ctrl.z_distinto.iloc[0]) > 0 or int(ctrl.pct_igual.iloc[0]) < n_h:
    raise SystemExit('El recálculo no reproduce el indicador congelado. No se compara nada; pega esta salida.')

# ---- (B) Versión con precio por unidad en la subasta ----
con.sql("""ALTER TABLE h ADD COLUMN pu_unidad DOUBLE""")
con.sql("""UPDATE h SET pu_unidad = CASE WHEN fam ILIKE '%subasta%' AND q > 0 THEN pu / q ELSE pu END""")
calcular('pu_unidad', 'corr')
print('\n' + '=' * 100 + '\n(B) CONTROL: fuera de la subasta nada debe cambiar\n' + '=' * 100)
print(con.sql("""SELECT count(*) AS procesos_no_subasta,
    count(*) FILTER (WHERE (a.pct IS NULL AND b.pct IS NULL) OR abs(a.pct - b.pct) < 1e-12) AS percentil_igual
  FROM h LEFT JOIN p_orig a USING (ocid) LEFT JOIN p_corr b USING (ocid)
  WHERE h.fam NOT ILIKE '%subasta%'""").df().to_string(index=False))

# ---- (C) Comparación en la subasta ----
con.sql("""CREATE OR REPLACE TABLE cmp AS
  SELECT h.ocid, h.periodo, h.q, a.pct AS pct_orig, b.pct AS pct_corr
  FROM h JOIN p_orig a USING (ocid) JOIN p_corr b USING (ocid)
  WHERE h.fam ILIKE '%subasta%'""")
print('\n' + '=' * 100 + '\n(C) SUBASTA: percentil de precio original frente al calculado con precio por unidad\n' + '=' * 100)
print(con.sql("""SELECT COALESCE(periodo, '== TOTAL ==') AS periodo, count(*) AS procesos,
    round(corr(pct_orig, pct_corr), 3) AS correlacion_percentiles,
    round(corr(pct_orig, pct_corr) FILTER (WHERE q > 1), 3) AS correlacion_solo_cantidad_mayor_1,
    round(median(abs(pct_orig - pct_corr)), 3) AS mediana_cambio_percentil,
    round(100.0 * count(*) FILTER (WHERE abs(pct_orig - pct_corr) > 0.25) / count(*), 1) AS pct_cambia_mas_de_25_puntos
  FROM cmp GROUP BY ROLLUP (periodo) ORDER BY periodo = '== TOTAL ==', periodo""").df().to_string(index=False))
for corte in (0.95, 0.99):
    print(f'\nCola superior (percentil >= {corte}):')
    print(con.sql(f"""SELECT count(*) FILTER (WHERE pct_orig >= {corte}) AS en_cola_original,
        count(*) FILTER (WHERE pct_corr >= {corte}) AS en_cola_corregida,
        count(*) FILTER (WHERE pct_orig >= {corte} AND pct_corr >= {corte}) AS en_ambas,
        round(count(*) FILTER (WHERE pct_orig >= {corte} AND pct_corr >= {corte})::DOUBLE
              / nullif(count(*) FILTER (WHERE pct_orig >= {corte} OR pct_corr >= {corte}), 0), 3) AS jaccard
      FROM cmp""").df().to_string(index=False))

# ---- (D) Exposición de la lista priorizada (3.613 procesos) ----
lista = pd.read_csv(L, encoding='utf-8-sig')
con.register('lista', lista)
print('\n' + '=' * 100 + '\n(D) LISTA DEL OBJETIVO 6: subastas priorizadas y variable de precio en "explica"\n' + '=' * 100)
print(con.sql("""SELECT count(*) AS priorizados,
    count(*) FILTER (WHERE h.fam ILIKE '%subasta%') AS subastas,
    count(*) FILTER (WHERE h.fam ILIKE '%subasta%' AND lower(CAST(l.explica AS VARCHAR)) LIKE '%precio%') AS subastas_con_precio_en_explica,
    count(*) FILTER (WHERE h.fam ILIKE '%subasta%' AND lower(split_part(CAST(l.explica AS VARCHAR), ' ', 1)) LIKE '%precio%') AS subastas_con_precio_como_primera,
    count(*) FILTER (WHERE h.fam ILIKE '%subasta%' AND lower(CAST(l.explica AS VARCHAR)) LIKE '%precio%' AND c.pct_corr >= 0.95) AS de_esas_siguen_en_5pct_superior,
    count(*) FILTER (WHERE h.fam ILIKE '%subasta%' AND h.q > 1) AS subastas_con_cantidad_mayor_1
  FROM lista l JOIN h USING (ocid) LEFT JOIN cmp c USING (ocid)""").df().T.to_string(header=False))
print('\nListo. Análisis exploratorio, posterior al preregistro; no se escribió ningún archivo.')
