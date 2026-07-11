import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from sklearn.ensemble import RandomForestRegressor
import xgboost as xgb

# Conexion a PostgreSQL
engine = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)
print("Conexion a PostgreSQL establecida")

# ================================================
# TABLA 1: Resultados de validacion walk-forward
# ================================================
df_resultados = pd.read_csv('outputs/resultados_ml.csv')
df_resultados.to_sql(
    'ml_resultados_walkforward',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)
print(f"Tabla ml_resultados_walkforward: {len(df_resultados)} registros")

# ================================================
# TABLA 2: Prediccion vs Real 2024
# ================================================
df_pred = pd.read_csv('outputs/prediccion_vs_real_2024.csv')
df_pred.to_sql(
    'ml_prediccion_vs_real',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)
print(f"Tabla ml_prediccion_vs_real: {len(df_pred)} registros")

# ================================================
# TABLA 3: Predicciones por region con nivel alerta
# ================================================
df_ml = pd.read_csv('outputs/dataset_ml.csv')

# Reentrenar con todos los datos hasta 2024
FEATURES = ['log_casos', 'log_casos_lag1', 'early_season_ratio',
            'se15_lag1', 'nivel_endemico', 'IRR']
TARGET = 'log_casos'

df_train = df_ml[df_ml['anio'] <= 2024].dropna(subset=FEATURES + [TARGET])
X_train = df_train[FEATURES].fillna(0)
y_train = df_train[TARGET]

# Modelo XGBoost final
modelo_final = xgb.XGBRegressor(
    n_estimators=200, learning_rate=0.05,
    max_depth=3, random_state=42, verbosity=0
)
modelo_final.fit(X_train, y_train)

# Predecir para todas las regiones
df_pred_all = df_ml.copy().fillna(0)
df_pred_all['prediccion_log'] = modelo_final.predict(
    df_pred_all[FEATURES].fillna(0)
)
df_pred_all['prediccion_casos'] = np.expm1(
    df_pred_all['prediccion_log']
).astype(int)

# Calcular nivel de alerta predicho
def nivel_alerta(irr):
    if irr > 16:   return 'ROJO'
    elif irr > 13: return 'NARANJA'
    elif irr > 10: return 'AMARILLO'
    else:          return 'VERDE'

df_pred_all['nivel_alerta_pred'] = df_pred_all['IRR'].apply(nivel_alerta)

# Seleccionar columnas para PostgreSQL
df_final = df_pred_all[[
    'region', 'anio', 'total_casos',
    'prediccion_casos', 'nivel_alerta_pred',
    'IRR', 'early_season_ratio', 'nivel_endemico'
]].copy()

df_final.to_sql(
    'ml_predicciones_completas',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)
print(f"Tabla ml_predicciones_completas: {len(df_final)} registros")

# ================================================
# Verificacion final
# ================================================
with engine.connect() as conn:
    for tabla in ['ml_resultados_walkforward',
                  'ml_prediccion_vs_real',
                  'ml_predicciones_completas']:
        n = conn.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar()
        print(f"  {tabla}: {n} registros")

print("\nPredicciones cargadas exitosamente a PostgreSQL")