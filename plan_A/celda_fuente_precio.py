# ============ CELDA FUENTE DEL PRECIO · ¿De dónde sale cada precio unitario: tender.items o awards.items? ============
# No modifica ningún archivo existente. Lee los JSON crudos con la MISMA regla de p2_complemento.py y, para
# cada proceso, anota de qué lista salió el precio del ítem principal. Además busca ese mismo ítem en la
# adjudicación para comparar el precio del pliego con el adjudicado.
# Escribe solo en una carpeta nueva: 03_resultados/_verif_fuente_precio/ (un parquet por año, reanudable).
# Tarda lo mismo que p2_complemento.py (del orden de 10 a 20 minutos). No usa RUC.
import os, glob, time, re
import pandas as pd, duckdb
try:
    import ijson
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'ijson']); import ijson

os.chdir(r'C:\SERCOP_FINAL')
OUT = '03_resultados/_verif_fuente_precio'
os.makedirs(OUT, exist_ok=True)
C15 = '03_resultados/c15_complemento_json.parquet'
PROC = 'plan_A/planA_procesos_modelo.parquet'
IND = 'plan_A/planA_indicadores.parquet'

# ---- Mismas funciones que p2_complemento.py ----
def prefijo_de(ruta):
    with open(ruta, 'rb') as fh:
        while True:
            c = fh.read(1)
            if not c: return 'releases.item'
            if not c.isspace():
                return 'item.releases.item' if c == b'[' else 'releases.item'

def lista(v):
    if isinstance(v, list): return [x for x in v if isinstance(x, dict)]
    if isinstance(v, dict) and v and all(str(k).isdigit() for k in v):
        return [x for x in v.values() if isinstance(x, dict)]
    return []

def g(d, *ruta):
    for k in ruta:
        if not isinstance(d, dict): return None
        d = d.get(k)
    return d

def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def principal(items):
    """Ítem de mayor precio unitario por cantidad, igual que p2_complemento.py."""
    mejor, mejor_v = None, -1.0
    for it in items:
        pu, q = num(g(it, 'unit', 'value', 'amount')), num(it.get('quantity'))
        v = (pu or 0) * (q if q is not None else 1)
        if v > mejor_v: mejor, mejor_v = it, v
    return mejor

def fila(rel):
    t   = rel.get('tender') if isinstance(rel.get('tender'), dict) else {}
    aws = lista(rel.get('awards'))
    it_t = lista(t.get('items'))
    it_a = [i for a in aws for i in lista(a.get('items'))]
    items = it_t or it_a                                   # la regla de p2_complemento.py
    fuente = 'tender.items' if it_t else ('awards.items' if it_a else 'sin items')
    m = principal(items)
    pu = num(g(m, 'unit', 'value', 'amount')) if m else None
    # Precio adjudicado del MISMO ítem: en awards.items, mismo código de clasificación (y misma unidad si la hay)
    pu_adj = None
    if m and fuente == 'tender.items' and it_a:
        cpc, uni = g(m, 'classification', 'id'), g(m, 'unit', 'name')
        cand = [i for i in it_a if cpc is not None and g(i, 'classification', 'id') == cpc]
        if uni is not None:
            cand = [i for i in cand if g(i, 'unit', 'name') in (uni, None)] or cand
        for i in cand:
            v = num(g(i, 'unit', 'value', 'amount'))
            if v is not None: pu_adj = v; break
    return {'ocid': rel.get('ocid'), 'fuente': fuente,
            'n_items_tender': len(it_t), 'n_items_awards': len(it_a),
            'pu_reconstruido': pu, 'pu_adjudicado_mismo_item': pu_adj}

# ---- (A) Extracción, un parquet por archivo; si se interrumpe, retoma ----
archivos = sorted(glob.glob('00_json_crudo/releases_*.json'))
archivos = [a for a in archivos
            if not (a.endswith('releases_2024.json') and os.path.exists(a.replace('.json', '_reparado.json')))]
print(f'(A) {len(archivos)} archivos JSON')
for ruta in archivos:
    base = os.path.basename(ruta).replace('.json', '')
    sal = f'{OUT}/{base}.parquet'
    if os.path.exists(sal):
        print(f'  {base}: ya estaba, se salta'); continue
    t0, filas = time.time(), []
    with open(ruta, 'rb') as fh:
        for rel in ijson.items(fh, prefijo_de(ruta)):
            if isinstance(rel, dict): filas.append(fila(rel))
    pd.DataFrame(filas).to_parquet(sal, index=False)
    print(f'  {base}: {len(filas):,} procesos ({time.time()-t0:.0f} s)'); del filas

con = duckdb.connect()
# Igual que p2: si un ocid se repite, se queda la primera aparición en orden de archivo
partes = sorted(glob.glob(f'{OUT}/*.parquet'))
lista_sql = ', '.join(f"'{p}'" for p in partes)
con.sql(f"""CREATE OR REPLACE TABLE f AS
  SELECT * EXCLUDE (rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY ocid ORDER BY filename, file_row_number) AS rn
    FROM read_parquet([{lista_sql}], filename = true, file_row_number = true))
  WHERE rn = 1""")
con.sql("ALTER TABLE f DROP COLUMN filename"); con.sql("ALTER TABLE f DROP COLUMN file_row_number")
con.sql(f"""CREATE OR REPLACE VIEW b AS
  SELECT p.ocid, p.familia_procedimiento AS familia, p.monto_tender, p.monto_final, f.fuente, f.n_items_tender, f.n_items_awards,
         f.pu_reconstruido, f.pu_adjudicado_mismo_item, j.j_item_precio_unit, j.j_n_items, j.j_item_cantidad,
         (i.ind_desv_precio_unit_z IS NOT NULL) AS con_z
  FROM read_parquet('{PROC}') p
  LEFT JOIN f USING (ocid)
  LEFT JOIN read_parquet('{C15}') j USING (ocid)
  LEFT JOIN (SELECT ocid, ind_desv_precio_unit_z FROM read_parquet('{IND}')) i USING (ocid)""")

def ver(titulo, sql):
    print('\n' + '=' * 100 + '\n' + titulo + '\n' + '=' * 100)
    print(con.sql(sql).df().to_string(index=False))

# ---- (B) Control: la reconstrucción tiene que dar el mismo precio que usa el indicador ----
ver('(B) CONTROL: ¿el precio reconstruido es el mismo j_item_precio_unit del indicador? (446.677 procesos)', """
  SELECT count(*) AS procesos,
    count(*) FILTER (WHERE fuente IS NULL) AS sin_fila_en_la_verificacion,
    count(*) FILTER (WHERE pu_reconstruido IS NOT DISTINCT FROM j_item_precio_unit) AS precio_igual,
    count(*) FILTER (WHERE pu_reconstruido IS DISTINCT FROM j_item_precio_unit) AS precio_distinto
  FROM b""")

# ---- (C) De qué lista sale el precio, por familia ----
ver('(C) FUENTE DEL PRECIO por familia (todos los procesos y solo los que tienen el indicador de precio)', """
  SELECT COALESCE(familia, '== TOTAL ==') AS familia, count(*) AS procesos,
    round(100.0*count(*) FILTER (WHERE fuente = 'tender.items')/count(*), 2) AS pct_tender,
    round(100.0*count(*) FILTER (WHERE fuente = 'awards.items')/count(*), 2) AS pct_awards,
    round(100.0*count(*) FILTER (WHERE fuente = 'sin items')/count(*), 2)    AS pct_sin_items,
    count(*) FILTER (WHERE con_z) AS con_indicador,
    round(100.0*count(*) FILTER (WHERE con_z AND fuente = 'tender.items')/nullif(count(*) FILTER (WHERE con_z),0), 2) AS pct_tender_con_indicador,
    round(100.0*count(*) FILTER (WHERE con_z AND fuente = 'awards.items')/nullif(count(*) FILTER (WHERE con_z),0), 2) AS pct_awards_con_indicador
  FROM b GROUP BY ROLLUP (familia)
  ORDER BY familia = '== TOTAL ==', procesos DESC""")

# ---- (D) Precio del pliego frente al adjudicado del mismo ítem ----
ver('(D) PRECIO DEL PLIEGO FRENTE AL ADJUDICADO DEL MISMO ÍTEM (fuente tender.items, ítem hallado en la adjudicación)', """
  SELECT COALESCE(familia, '== TOTAL ==') AS familia,
    count(*) AS con_par,
    round(100.0*count(*) FILTER (WHERE abs(pu_reconstruido - pu_adjudicado_mismo_item) <= 0.005*pu_adjudicado_mismo_item)/count(*), 1) AS pct_iguales,
    round(100.0*count(*) FILTER (WHERE pu_reconstruido > pu_adjudicado_mismo_item*1.005)/count(*), 1) AS pct_pliego_mayor,
    round(100.0*count(*) FILTER (WHERE pu_reconstruido < pu_adjudicado_mismo_item*0.995)/count(*), 1) AS pct_pliego_menor,
    round(median(pu_adjudicado_mismo_item / nullif(pu_reconstruido,0)), 3) AS mediana_adjudicado_sobre_pliego
  FROM b WHERE fuente = 'tender.items' AND pu_reconstruido > 0 AND pu_adjudicado_mismo_item > 0
  GROUP BY ROLLUP (familia) ORDER BY familia = '== TOTAL ==', con_par DESC""")

# ---- (E) Por qué la subasta no apareció en la prueba de un solo ítem ----
ver('(E) SUBASTA INVERSA: número de ítems y datos disponibles', """
  SELECT count(*) AS procesos,
    count(*) FILTER (WHERE j_n_items = 1) AS un_item,
    count(*) FILTER (WHERE j_n_items > 1) AS varios_items,
    count(*) FILTER (WHERE j_n_items = 0 OR j_n_items IS NULL) AS sin_items,
    round(median(j_n_items), 0) AS mediana_items,
    count(*) FILTER (WHERE j_item_precio_unit IS NULL OR j_item_precio_unit <= 0) AS sin_precio,
    count(*) FILTER (WHERE j_item_cantidad IS NULL OR j_item_cantidad <= 0) AS sin_cantidad,
    count(*) FILTER (WHERE monto_tender IS NULL OR monto_tender <= 0) AS sin_referencial,
    count(*) FILTER (WHERE j_n_items = 1 AND j_item_precio_unit > 0 AND j_item_cantidad > 0
                     AND monto_tender > 0 AND monto_final > 0) AS entrarian_en_la_prueba_de_un_item
  FROM b WHERE familia ILIKE '%subasta%'""")
print('\nListo. No se modificó ningún archivo existente; lo nuevo está en', OUT)
