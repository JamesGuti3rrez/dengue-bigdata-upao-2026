# ================================================
# CLIMA EN TIEMPO REAL - Open-Meteo
# Sistema Big Data - Dengue Peru
# ================================================

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
import openmeteo_requests
import requests_cache
from retry_requests import retry
import warnings
warnings.filterwarnings('ignore')

engine = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)

# Coordenadas de las 25 regiones
regiones_coords = {
    'AMAZONAS':      (-6.2333, -77.8667),
    'ANCASH':        (-9.5300, -77.5300),
    'APURIMAC':      (-13.6333, -72.8833),
    'AREQUIPA':      (-16.4090, -71.5375),
    'AYACUCHO':      (-13.1588, -74.2236),
    'CAJAMARCA':     (-7.1639,  -78.5003),
    'CALLAO':        (-12.0566, -77.1181),
    'CUSCO':         (-13.5319, -71.9675),
    'HUANCAVELICA':  (-12.7869, -74.9758),
    'HUANUCO':       (-9.9306,  -76.2422),
    'ICA':           (-14.0678, -75.7286),
    'JUNIN':         (-11.9964, -75.2494),
    'LA LIBERTAD':   (-8.1116,  -79.0289),
    'LAMBAYEQUE':    (-6.7714,  -79.8409),
    'LIMA':          (-12.0464, -77.0428),
    'LORETO':        (-3.7437,  -73.2516),
    'MADRE DE DIOS': (-12.5931, -69.1890),
    'MOQUEGUA':      (-17.1939, -70.9350),
    'PASCO':         (-10.6867, -76.2583),
    'PIURA':         (-5.1945,  -80.6328),
    'PUNO':          (-15.8402, -70.0219),
    'SAN MARTIN':    (-6.4860,  -76.3608),
    'TACNA':         (-18.0066, -70.2481),
    'TUMBES':        (-3.5669,  -80.4515),
    'UCAYALI':       (-8.3791,  -74.5539),
}

# Rango optimo para Aedes aegypti
TEMP_MIN_OPTIMA = 25.0
TEMP_MAX_OPTIMA = 30.0

def riesgo_climatico(temp, precip):
    if TEMP_MIN_OPTIMA <= temp <= TEMP_MAX_OPTIMA and precip > 2:
        return 'ALTO'
    elif TEMP_MIN_OPTIMA - 2 <= temp <= TEMP_MAX_OPTIMA + 2:
        return 'MEDIO'
    else:
        return 'BAJO'

# Configurar cliente Open-Meteo
cache_session = requests_cache.CachedSession('.cache', expire_after=1800)
retry_session = retry(cache_session, retries=3, backoff_factor=0.2)
om = openmeteo_requests.Client(session=retry_session)

print('=' * 58)
print('CLIMA EN TIEMPO REAL — Open-Meteo')
print(f'Actualizado: {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}')
print('=' * 58)

registros_actual = []
registros_pronostico = []

for region, (lat, lon) in regiones_coords.items():
    try:
        # Datos actuales + pronostico 7 dias
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": ["temperature_2m", "precipitation", "windspeed_10m",
                       "relative_humidity_2m", "weathercode"],
            "daily": ["temperature_2m_max", "temperature_2m_min",
                     "temperature_2m_mean", "precipitation_sum",
                     "precipitation_probability_max"],
            "timezone": "America/Lima",
            "forecast_days": 7
        }

        responses = om.weather_api(
            "https://api.open-meteo.com/v1/forecast",
            params=params
        )
        response = responses[0]

        # Datos actuales
        current = response.Current()
        temp_actual    = float(current.Variables(0).Value())
        precip_actual  = float(current.Variables(1).Value())
        viento_actual  = float(current.Variables(2).Value())
        humedad_actual = float(current.Variables(3).Value())

        riesgo = riesgo_climatico(temp_actual, precip_actual)

        registros_actual.append({
            'region'            : region,
            'temperatura_actual': round(temp_actual, 1),
            'precipitacion_mm'  : round(precip_actual, 1),
            'humedad_pct'       : round(humedad_actual, 1),
            'viento_kmh'        : round(viento_actual, 1),
            'riesgo_vectorial'  : riesgo,
            'en_rango_optimo'   : TEMP_MIN_OPTIMA <= temp_actual <= TEMP_MAX_OPTIMA,
            'fecha_actualizacion': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })

        # Pronostico 7 dias
        daily = response.Daily()
        fechas = pd.date_range(
            start=pd.to_datetime(daily.Time(), unit="s", utc=True),
            periods=7,
            freq="D"
        )

        for i, fecha in enumerate(fechas):
            registros_pronostico.append({
                'region'              : region,
                'fecha'               : fecha.strftime('%Y-%m-%d'),
                'temp_max'            : round(float(daily.Variables(0).ValuesAsNumpy()[i]), 1),
                'temp_min'            : round(float(daily.Variables(1).ValuesAsNumpy()[i]), 1),
                'temp_media'          : round(float(daily.Variables(2).ValuesAsNumpy()[i]), 1),
                'precipitacion_mm'    : round(float(daily.Variables(3).ValuesAsNumpy()[i]), 1),
                'prob_precipitacion'  : int(daily.Variables(4).ValuesAsNumpy()[i]),
            })

        print(f"  {region:<20} {temp_actual:>5.1f}°C  "
              f"Humedad:{humedad_actual:.0f}%  "
              f"Riesgo:{riesgo}")

    except Exception as e:
        print(f"  {region:<20} ERROR: {e}")

# Guardar en PostgreSQL
df_actual = pd.DataFrame(registros_actual)
df_actual.to_sql(
    'clima_tiempo_real',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)

df_pronostico = pd.DataFrame(registros_pronostico)
df_pronostico.to_sql(
    'clima_pronostico_7dias',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)

print()
print('=' * 58)
print('RESUMEN DE RIESGO VECTORIAL')
print('=' * 58)
print(f"  Regiones en riesgo ALTO  : "
      f"{len(df_actual[df_actual['riesgo_vectorial']=='ALTO'])}")
print(f"  Regiones en riesgo MEDIO : "
      f"{len(df_actual[df_actual['riesgo_vectorial']=='MEDIO'])}")
print(f"  Regiones en riesgo BAJO  : "
      f"{len(df_actual[df_actual['riesgo_vectorial']=='BAJO'])}")
print(f"  En rango optimo Aedes    : "
      f"{df_actual['en_rango_optimo'].sum()} regiones (25-30°C)")
print()
print(f"  Tabla clima_tiempo_real      : {len(df_actual)} registros")
print(f"  Tabla clima_pronostico_7dias : {len(df_pronostico)} registros")
print()
print(f"  Actualizado: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
print('=' * 58)