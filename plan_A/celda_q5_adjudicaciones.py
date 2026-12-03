# ============ CELDA Q5 · ¿Por qué las categorías de monto_final suman 4.271 y no 4.251? ============
# SOLO LECTURA: no escribe ni modifica ningún archivo. Repite la consulta (4) de la celda 26 de planA.ipynb
# (mismos archivos, mismo cruce) y le agrega dos columnas para ver cuántos procesos caen en más de una categoría.
import os
import duckdb

os.chdir(r'C:\SERCOP_FINAL')

# El P1 viejo (monto_final = una sola adjudicación) se movió a _version_1_historico en la celda 27.
# Se busca en las dos carpetas y se usa el que exista.
CANDIDATOS = ['plan_A/_version_1_historico/planA_v2_P1_modelo_sin_catalogo.parquet',
              'plan_A/planA_v2_P1_modelo_sin_catalogo.parquet']
P1 = next((r for r in CANDIDATOS if os.path.exists(r)), None)
AW = '03_resultados/c25_awards.parquet'

print('P1 usado        :', P1)
print('awards existe   :', os.path.exists(AW))
if P1 is None or not os.path.exists(AW):
    raise SystemExit('Falta un archivo. Copia aquí el mensaje y las rutas de arriba y se corrige antes de seguir.')

con = duckdb.connect()
con.sql(f"CREATE OR REPLACE VIEW p1 AS SELECT * FROM read_parquet('{P1}')")
con.sql(f"CREATE OR REPLACE VIEW a  AS SELECT * FROM read_parquet('{AW}')")

res = con.sql("""
WITH x AS (
  SELECT p1.monto_final, a.n_awards, a.suma_awards, a.max_award, a.min_award,
         abs(p1.monto_final - a.suma_awards) < 0.01 AS es_suma,
         abs(p1.monto_final - a.max_award)   < 0.01 AS es_max,
         abs(p1.monto_final - a.min_award)   < 0.01 AS es_min
  FROM p1 JOIN a ON a.ocid = p1.ocid
  WHERE a.n_awards > 1)
SELECT
  count(*)                                                             AS procesos_con_varias,
  count(*) FILTER (WHERE es_suma)                                      AS es_la_suma,
  count(*) FILTER (WHERE es_max)                                       AS es_el_mayor,
  count(*) FILTER (WHERE es_min)                                       AS es_el_menor,
  count(*) FILTER (WHERE NOT es_suma AND NOT es_max AND NOT es_min)    AS ninguno_de_los_tres,
  count(*) FILTER (WHERE es_max AND es_min)                            AS mayor_y_menor_a_la_vez,
  count(*) FILTER (WHERE abs(max_award - min_award) < 0.01)            AS adjudicaciones_de_igual_monto,
  count(*) FILTER (WHERE es_suma AND (es_max OR es_min))               AS suma_y_otra,
  count(*) FILTER (WHERE (es_suma::INT + es_max::INT + es_min::INT) >= 2) AS en_dos_o_mas_categorias,
  sum((es_suma::INT + es_max::INT + es_min::INT) - 1)
      FILTER (WHERE (es_suma::INT + es_max::INT + es_min::INT) >= 1)   AS exceso_total
FROM x""").df()

print('\n' + '=' * 70)
print(res.T.to_string(header=False))
print('=' * 70)
print('Para comparar con la celda 26: 4251 · 1 · 1710 · 1380 · 1180')
