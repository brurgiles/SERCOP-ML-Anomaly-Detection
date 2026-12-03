# ============ CELDA SUBASTA · Último control del precio unitario en la subasta inversa ============
# SOLO LECTURA: no escribe nada. Tarda segundos (usa los parquet que ya existen).
# En la subasta no hay presupuesto referencial en los datos abiertos, así que se compara con lo adjudicado:
# como la puja baja el precio, si el ítem del pliego es el referencial, precio x cantidad debería ser
# MAYOR que el monto adjudicado; si fuera el adjudicado, debería ser IGUAL.
import os
import duckdb

os.chdir(r'C:\SERCOP_FINAL')
con = duckdb.connect()
con.sql("""CREATE OR REPLACE VIEW s AS
  SELECT p.ocid, p.monto_final, j.j_n_items, j.j_item_precio_unit AS pu, j.j_item_cantidad AS q,
         f.fuente, f.n_items_awards, f.pu_adjudicado_mismo_item
  FROM read_parquet('plan_A/planA_procesos_modelo.parquet') p
  LEFT JOIN read_parquet('03_resultados/c15_complemento_json.parquet') j USING (ocid)
  LEFT JOIN (SELECT * FROM read_parquet('03_resultados/_verif_fuente_precio/*.parquet', filename = true, file_row_number = true)
             QUALIFY row_number() OVER (PARTITION BY ocid ORDER BY filename, file_row_number) = 1) f USING (ocid)
  WHERE p.familia_procedimiento ILIKE '%subasta%'""")

print('(1) ¿Por qué la subasta no aparece en la comparación con el adjudicado del mismo ítem?')
print(con.sql("""SELECT count(*) AS procesos,
   count(*) FILTER (WHERE n_items_awards = 0)  AS adjudicacion_sin_items,
   count(*) FILTER (WHERE n_items_awards > 0)  AS adjudicacion_con_items,
   count(*) FILTER (WHERE pu_adjudicado_mismo_item IS NOT NULL) AS con_precio_adjudicado_del_mismo_item
 FROM s""").df().T.to_string(header=False))

print('\n(2) Un solo ítem con precio y cantidad: precio x cantidad frente al monto adjudicado')
print(con.sql("""SELECT count(*) AS procesos,
   round(100.0*count(*) FILTER (WHERE abs(pu*q - monto_final) <= 0.01*monto_final)/count(*),1) AS pct_igual_al_adjudicado,
   round(100.0*count(*) FILTER (WHERE pu*q > monto_final*1.01)/count(*),1) AS pct_mayor_que_adjudicado,
   round(100.0*count(*) FILTER (WHERE pu*q < monto_final*0.99)/count(*),1) AS pct_menor_que_adjudicado,
   round(quantile_cont(monto_final/(pu*q), 0.10),3) AS p10_adjudicado_sobre_item,
   round(median(monto_final/(pu*q)),3)               AS mediana_adjudicado_sobre_item,
   round(quantile_cont(monto_final/(pu*q), 0.90),3) AS p90_adjudicado_sobre_item
 FROM s WHERE j_n_items = 1 AND pu > 0 AND q > 0 AND monto_final > 0""").df().T.to_string(header=False))
print('\nLectura: si lo mayor es pct_mayor_que_adjudicado (mediana bajo 1), el precio del ítem es el referencial del pliego.')
