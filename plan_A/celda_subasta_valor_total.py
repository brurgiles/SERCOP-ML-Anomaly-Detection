# ============ CELDA SUBASTA · ¿El "precio unitario" de la subasta es en realidad el valor total del ítem? ============
# SOLO LECTURA: no escribe nada. Tarda segundos. No usa RUC.
# En la salida anterior, en todos los tramos el precio unitario de la subasta se parece a lo ADJUDICADO del proceso
# (mediana de adjudicado / precio entre 0,76 y 0,88), sin importar la cantidad: con 250.000 unidades el
# "precio unitario" era 25.000 y lo adjudicado 24.500. Eso sugiere que en la subasta el campo unit.value.amount
# guarda el valor referencial TOTAL del ítem, no el precio de una unidad.
# Prueba decisiva: solo en procesos con un ítem y CANTIDAD MAYOR QUE 1 (donde las dos lecturas difieren):
#   lectura "valor total":    adjudicado / precio            debería caer entre 0,5 y 1,01 (rebaja de la puja)
#   lectura "precio unitario": adjudicado / (precio x cant.)  debería caer entre 0,5 y 1,01
# Se hace por familia, para comparar la subasta con las demás.
import os
import duckdb
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)

os.chdir(r'C:\SERCOP_FINAL')
con = duckdb.connect()
con.sql("""CREATE OR REPLACE VIEW x AS
  SELECT p.familia_procedimiento AS familia, p.monto_final AS adj, p.monto_tender AS ref,
         j.j_item_precio_unit AS pu, j.j_item_cantidad AS q
  FROM read_parquet('plan_A/planA_procesos_modelo.parquet') p
  JOIN read_parquet('03_resultados/c15_complemento_json.parquet') j USING (ocid)
  WHERE j.j_n_items = 1 AND j.j_item_precio_unit > 0 AND j.j_item_cantidad > 1 AND p.monto_final > 0""")

print('(1) Procesos de un ítem con cantidad mayor que 1: ¿qué lectura es coherente con lo adjudicado?')
print(con.sql("""SELECT COALESCE(familia, '== TOTAL ==') AS familia, count(*) AS procesos,
     round(100.0*count(*) FILTER (WHERE adj/pu BETWEEN 0.5 AND 1.01)/count(*), 1)      AS pct_coherente_valor_total,
     round(100.0*count(*) FILTER (WHERE adj/(pu*q) BETWEEN 0.5 AND 1.01)/count(*), 1)  AS pct_coherente_precio_unitario,
     round(median(adj/pu), 3)     AS mediana_adj_sobre_precio,
     round(median(adj/(pu*q)), 4) AS mediana_adj_sobre_precio_x_cant
   FROM x GROUP BY ROLLUP (familia) ORDER BY familia = '== TOTAL ==', procesos DESC""").df().to_string(index=False))

print('\n(2) Fuera de la subasta, donde sí hay presupuesto referencial: ¿precio x cantidad = referencial? (cantidad > 1)')
print(con.sql("""SELECT familia, count(*) AS procesos,
     round(100.0*count(*) FILTER (WHERE abs(pu*q - ref) <= 0.01*ref)/count(*), 1) AS pct_precio_x_cant_igual_referencial,
     round(100.0*count(*) FILTER (WHERE abs(pu - ref)   <= 0.01*ref)/count(*), 1) AS pct_precio_igual_referencial
   FROM x WHERE ref > 0 GROUP BY 1 ORDER BY 2 DESC""").df().to_string(index=False))

print('\n(3) Subasta: cuántos procesos con indicador de precio tienen cantidad 1 y cuántos más de 1')
print(con.sql("""SELECT count(*) AS subastas_con_indicador,
     count(*) FILTER (WHERE j.j_item_cantidad = 1) AS cantidad_1,
     count(*) FILTER (WHERE j.j_item_cantidad > 1) AS cantidad_mayor_1,
     count(*) FILTER (WHERE j.j_item_cantidad < 1) AS cantidad_menor_1
   FROM read_parquet('plan_A/planA_procesos_modelo.parquet') p
   JOIN read_parquet('03_resultados/c15_complemento_json.parquet') j USING (ocid)
   JOIN read_parquet('plan_A/planA_indicadores.parquet') i USING (ocid)
   WHERE p.familia_procedimiento ILIKE '%subasta%' AND i.ind_desv_precio_unit_z IS NOT NULL""").df().T.to_string(header=False))
print('\nLectura: si en la subasta pct_coherente_valor_total es alto y pct_coherente_precio_unitario bajo, y en las demás')
print('familias es al revés, el campo de la subasta guarda el valor total del ítem y no su precio unitario.')
