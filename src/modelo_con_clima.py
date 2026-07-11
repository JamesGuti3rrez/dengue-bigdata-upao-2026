import pandas as pd
import numpy as np
from sqlalchemy import create_engine
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score, mean_absolute_error
import xgboost as xgb
import warnings
warnings.filterwarnings('ignore')

engine = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)

# Cargar datos ML base
df_ml = pd.read_csv('outputs/dataset_ml.csv')

# Cargar datos climaticos desde PostgreSQL
df_clima = pd.read_sql(
    "SELECT region, anio, temp_media_anual, precipitacion_total FROM datos_climaticos_openmeteo",
    engine
)

# Cargar Google Trends
df_trends = pd.read_sql(
    "SELECT region, anio, indice_promedio as trends_dengue FROM google_trends_dengue WHERE region != 'NACIONAL'",
    engine
)

# Join con datos base
df_enriquecido = df_ml.merge(df_clima, on=['region', 'anio'], how='left')
df_enriquecido = df_enriquecido.merge(df_trends, on=['region', 'anio'], how='left')

print(f'Dataset enriquecido: {df_enriquecido.shape}')
print(f'Columnas nuevas: temp_media_anual, precipitacion_total, trends_dengue')

# Features sin clima (baseline)
FEATURES_BASE = ['log_casos', 'log_casos_lag1', 'early_season_ratio',
                 'se15_lag1', 'nivel_endemico', 'IRR']

# Features con clima
FEATURES_CLIMA = FEATURES_BASE + ['temp_media_anual', 'precipitacion_total']

# Features con clima + trends
FEATURES_FULL = FEATURES_CLIMA + ['trends_dengue']

TARGET = 'log_casos'

print()
print('=' * 65)
print('COMPARACION: Modelo base vs Con clima vs Con clima + trends')
print('=' * 65)
print(f"{'Año':<6} {'Modelo':<12} {'Features':<20} {'R²':>6} {'MAE casos':>10}")
print('-' * 65)

resultados = []
for anio_test in [2023, 2024, 2025]:
    for nombre_feat, features in [
        ('Base', FEATURES_BASE),
        ('+ Clima', FEATURES_CLIMA),
        ('+ Clima+Trends', FEATURES_FULL)
    ]:
        df_clean = df_enriquecido.dropna(subset=features + [TARGET])
        train = df_clean[df_clean['anio'] < anio_test]
        test  = df_clean[df_clean['anio'] == anio_test]

        if len(train) < 5 or len(test) < 3:
            continue

        X_train = train[features].fillna(0)
        y_train = train[TARGET]
        X_test  = test[features].fillna(0)
        y_test  = test[TARGET]

        modelo = xgb.XGBRegressor(
            n_estimators=200, learning_rate=0.05,
            max_depth=3, random_state=42, verbosity=0
        )
        modelo.fit(X_train, y_train)
        pred = modelo.predict(X_test)

        r2  = r2_score(y_test, pred)
        mae = mean_absolute_error(np.expm1(y_test), np.expm1(pred))

        print(f"{anio_test:<6} {'XGBoost':<12} {nombre_feat:<20} {r2:>6.3f} {mae:>10,.0f}")
        resultados.append({
            'anio_test': anio_test,
            'features': nombre_feat,
            'r2': round(r2, 3),
            'mae_casos': int(mae)
        })

print('=' * 65)

# Guardar resultados comparativos
df_comp = pd.DataFrame(resultados)
df_comp.to_sql(
    'ml_comparacion_features',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)
print(f'\nTabla ml_comparacion_features guardada: {len(df_comp)} registros')
print('\nModelo con clima y trends listo para exposicion')