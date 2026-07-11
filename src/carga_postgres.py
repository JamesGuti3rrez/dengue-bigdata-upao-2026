import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text

# Conexion a PostgreSQL
engine = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)

print("Conexion a PostgreSQL establecida")

# Cargar dataset original
df = pd.read_csv('C:/Users/Usuario/Desktop/dengue_bigdata/data/dengue_peru_2021_2026.csv', sep=';')
df_regiones = df[df['geo'] != 'Total'].copy().reset_index(drop=True)

# Reshape wide a long
years = ['2021','2022','2023','2024','2025','2026']
records = []
for _, row in df_regiones.iterrows():
    for yr in years:
        records.append({
            'region'      : row['geo'],
            'anio'        : int(yr),
            'total_casos' : int(row[f'total_{yr}']),
            'casos_se15'  : int(row[f'(SE 15)_{yr}']),
            'anio_parcial': (yr == '2026')
        })

df_long = pd.DataFrame(records)

# Cargar tabla raw_casos_dengue
df_long.to_sql(
    'raw_casos_dengue',
    engine,
    if_exists='replace',
    index=False
)
print(f"Tabla raw_casos_dengue cargada: {len(df_long)} registros")

# Clasificacion endemica
regiones_low = ['MOQUEGUA','HUANCAVELICA','TACNA','PUNO','AREQUIPA','APURIMAC']
years_full = ['2021','2022','2023','2024','2025']

def nivel_nombre(p):
    if p > 15000: return 'HIPERENDEMICA'
    elif p > 5000: return 'ALTA_ENDEMIA'
    elif p > 500:  return 'ENDEMICA'
    elif p > 0:    return 'ESPORADICA'
    else:          return 'SIN_REPORTE'

registros_end = []
for _, row in df_regiones.iterrows():
    vals = [row[f'total_{yr}'] for yr in years_full]
    prom = np.mean(vals)
    cv   = np.std(vals) / prom * 100 if prom > 0 else 0
    registros_end.append({
        'region'              : row['geo'],
        'promedio_anual'      : round(float(prom), 2),
        'pico_historico'      : int(max(vals)),
        'nivel_nombre'        : nivel_nombre(prom),
        'cv_pct'              : round(float(cv), 2),
        'reporting_confidence': 'low' if row['geo'] in regiones_low else 'high'
    })

df_endemica = pd.DataFrame(registros_end)
df_endemica.to_sql(
    'raw_clasificacion_endemica',
    engine,
    if_exists='replace',
    index=False
)
print(f"Tabla raw_clasificacion_endemica cargada: {len(df_endemica)} registros")

# Verificar
with engine.connect() as conn:
    n1 = conn.execute(text("SELECT COUNT(*) FROM raw_casos_dengue")).scalar()
    n2 = conn.execute(text("SELECT COUNT(*) FROM raw_clasificacion_endemica")).scalar()
    print(f"\nVerificacion final:")
    print(f"  raw_casos_dengue            : {n1} registros")
    print(f"  raw_clasificacion_endemica  : {n2} registros")

print("\nCarga completada exitosamente")