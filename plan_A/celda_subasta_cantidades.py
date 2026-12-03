# ============ CELDA SUBASTA · ¿Por qué en el 10 % de las subastas lo adjudicado es casi cero frente a precio x cantidad? ============
# SOLO LECTURA: no escribe nada. Tarda segundos. No usa RUC.
# La celda anterior dio p10 = 0,000 para adjudicado / (precio x cantidad): en al menos el 10 % de las subastas,
# precio x cantidad es miles de veces mayor que lo adjudicado. Aquí se ve si el problema está en la CANTIDAD
# (no afecta al indicador, que usa solo el precio unitario) o en el PRECIO UNITARIO (sí lo afectaría).
import os
import duckdb
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

os.chdir(r'C:\SERCOP_FINAL')
con = duckdb.connect()
con.sql("""CREATE OR REPLACE VIEW s AS
  SELECT p.ocid, year(p.fecha_inicio_tender) AS anio, p.monto_final,
         j.j_item_precio_unit AS pu, j.j_item_cantidad AS q, j.j_item_unidad AS unidad, j.j_item_cpc AS cpc,
         i.ind_desv_precio_unit_z AS z, i.pct_precio_alto,
         p.monto_final / (j.j_item_precio_unit * j.j_item_cantidad) AS r
  FROM read_parquet('plan_A/planA_procesos_modelo.parquet') p
  JOIN read_parquet('03_resultados/c15_complemento_json.parquet') j USING (ocid)
  LEFT JOIN read_parquet('plan_A/planA_indicadores.parquet') i USING (ocid)
  WHERE p.familia_procedimiento ILIKE '%subasta%' AND j.j_n_items = 1
    AND j.j_item_precio_unit > 0 AND j.j_item_cantidad > 0 AND p.monto_final > 0""")

TRAMO = """CASE WHEN r < 0.001 THEN 'a) menos de 0,001'
                WHEN r < 0.1   THEN 'b) 0,001 a 0,1'
                WHEN r < 0.5   THEN 'c) 0,1 a 0,5'
                WHEN r < 0.99  THEN 'd) 0,5 a 0,99'
                WHEN r <= 1.01 THEN 'e) igual (0,99 a 1,01)'
                ELSE 'f) mayor que 1,01' END"""

print('(1) Adjudicado / (precio x cantidad), por tramo')
print(con.sql(f"""SELECT {TRAMO} AS tramo, count(*) AS procesos,
     round(100.0*count(*)/sum(count(*)) OVER (), 2) AS pct,
     round(median(q), 0) AS mediana_cantidad,
     round(median(pu), 2) AS mediana_precio_unit,
     round(median(monto_final), 2) AS mediana_adjudicado,
     round(median(z), 2) AS mediana_z_precio,
     round(100.0*count(*) FILTER (WHERE z > 2)/count(*), 1) AS pct_z_mayor_2,
     round(100.0*count(*) FILTER (WHERE pct_precio_alto >= 0.99)/count(*), 1) AS pct_en_1pct_superior_de_precio
   FROM s GROUP BY 1 ORDER BY 1""").df().to_string(index=False))

print('\n(2) Tramo a): unidades de medida más frecuentes')
print(con.sql(f"""SELECT unidad, count(*) AS procesos, round(median(q),0) AS mediana_cantidad,
     round(median(pu),2) AS mediana_precio_unit, round(median(z),2) AS mediana_z
   FROM s WHERE r < 0.001 GROUP BY 1 ORDER BY 2 DESC LIMIT 10""").df().to_string(index=False))

print('\n(3) Tramo a): por año')
print(con.sql(f"""SELECT anio, count(*) AS procesos FROM s WHERE r < 0.001 GROUP BY 1 ORDER BY 1""").df().T.to_string(header=False))

print('\n(4) Diez ejemplos del tramo a) para revisar en el portal (ocid, sin RUC)')
print(con.sql("""SELECT ocid, anio, cpc, unidad, pu AS precio_unit, q AS cantidad, round(pu*q,2) AS precio_x_cantidad,
     monto_final AS adjudicado, round(z,2) AS z_precio
   FROM s WHERE r < 0.001 ORDER BY hash(ocid) LIMIT 10""").df().to_string(index=False))
print('\nLectura: si en el tramo a) la cantidad es enorme y el z del precio es normal (cerca de 0), el problema')
print('es la cantidad y el indicador de precio no se afecta. Si el z es alto, el precio unitario está inflado.')
