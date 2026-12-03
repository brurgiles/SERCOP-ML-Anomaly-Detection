# ============ CELDA PRECIO UNITARIO · ¿El precio del ítem es el referencial o el adjudicado? ============
# SOLO LECTURA: no escribe ni modifica ningún archivo.
# El indicador de precio usa j_item_precio_unit de c15_complemento_json.parquet (p2_complemento.py):
# el precio unitario del ítem principal de tender.items, o de awards.items si el proceso no trae ítems en tender.
# Prueba: en procesos con UN solo ítem, precio unitario x cantidad debería igualar al presupuesto referencial
# (monto_tender) si el precio es el referencial, o al monto adjudicado (monto_final) si es el adjudicado.
import os
import duckdb

os.chdir(r'C:\SERCOP_FINAL')
J = '03_resultados/c15_complemento_json.parquet'
P = 'plan_A/planA_procesos_modelo.parquet'
print('complemento existe:', os.path.exists(J), '| procesos existe:', os.path.exists(P))
if not (os.path.exists(J) and os.path.exists(P)):
    raise SystemExit('Falta un archivo. Copia aquí estas dos líneas y se corrige antes de seguir.')

con = duckdb.connect()
res = con.sql(f"""
WITH x AS (
  SELECT p.familia_procedimiento AS familia,
         j.j_item_precio_unit * j.j_item_cantidad AS valor_item,
         p.monto_tender, p.monto_final
  FROM read_parquet('{P}') p JOIN read_parquet('{J}') j USING (ocid)
  WHERE j.j_n_items = 1 AND j.j_item_precio_unit > 0 AND j.j_item_cantidad > 0),
y AS (
  SELECT familia,
         abs(valor_item - monto_tender) <= 0.01 * monto_tender AS igual_ref,   -- tolerancia 1 %
         abs(valor_item - monto_final)  <= 0.01 * monto_final  AS igual_adj,
         abs(monto_final - monto_tender) <= 0.01 * monto_tender AS ref_igual_adj
  FROM x WHERE monto_tender > 0 AND monto_final > 0)
SELECT COALESCE(familia, '== TOTAL ==') AS familia,
       count(*) AS procesos_un_item,
       round(100.0 * count(*) FILTER (WHERE igual_ref AND NOT igual_adj) / count(*), 1) AS pct_solo_referencial,
       round(100.0 * count(*) FILTER (WHERE igual_adj AND NOT igual_ref) / count(*), 1) AS pct_solo_adjudicado,
       round(100.0 * count(*) FILTER (WHERE igual_ref AND igual_adj)     / count(*), 1) AS pct_ambos,
       round(100.0 * count(*) FILTER (WHERE NOT igual_ref AND NOT igual_adj) / count(*), 1) AS pct_ninguno,
       round(100.0 * count(*) FILTER (WHERE ref_igual_adj) / count(*), 1) AS pct_referencial_igual_adjudicado
FROM y
GROUP BY ROLLUP (familia)
ORDER BY familia = '== TOTAL ==' , procesos_un_item DESC
""").df()
print(res.to_string(index=False))
print('\nLectura: si pct_solo_referencial es alto (sobre todo en subasta, donde el adjudicado suele ser menor),')
print('el precio unitario es el referencial del pliego. Si lo alto es pct_solo_adjudicado, es el adjudicado.')
