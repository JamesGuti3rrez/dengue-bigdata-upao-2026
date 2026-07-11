# ================================================
# FUENTES EXTERNAS: Open-Meteo + Google Trends + RSS MINSA
# Sistema Big Data - Dengue Peru
# ================================================

import pandas as pd
import numpy as np
import time
import feedparser
import warnings
warnings.filterwarnings('ignore')

from pytrends.request import TrendReq
from sqlalchemy import create_engine, text
import openmeteo_requests
import requests_cache
from retry_requests import retry

# Conexion PostgreSQL
engine = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)

# ================================================
# COORDENADAS DE CAPITALES POR REGION
# ================================================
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

# ================================================
# PARTE 1: OPEN-METEO (equivalente SENAMHI)
# ================================================
print("=" * 55)
print("PARTE 1: Datos climaticos via Open-Meteo (SENAMHI)")
print("=" * 55)

cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
retry_session = retry(cache_session, retries=3, backoff_factor=0.2)
om = openmeteo_requests.Client(session=retry_session)

registros_clima = []

for region, (lat, lon) in regiones_coords.items():
    try:
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": "2021-01-01",
            "end_date": "2025-12-31",
            "daily": ["temperature_2m_mean", "precipitation_sum"],
            "timezone": "America/Lima"
        }
        responses = om.weather_api(
            "https://archive-api.open-meteo.com/v1/archive",
            params=params
        )
        response = responses[0]
        daily = response.Daily()

        fechas = pd.date_range(
            start=pd.to_datetime(daily.Time(), unit="s", utc=True),
            end=pd.to_datetime(daily.TimeEnd(), unit="s", utc=True),
            freq=pd.Timedelta(seconds=daily.Interval()),
            inclusive="left"
        )

        df_clima = pd.DataFrame({
            "fecha": fechas,
            "temp_media": daily.Variables(0).ValuesAsNumpy(),
            "precipitacion_mm": daily.Variables(1).ValuesAsNumpy()
        })

        df_clima['region'] = region
        df_clima['anio'] = df_clima['fecha'].dt.year
        df_clima['mes'] = df_clima['fecha'].dt.month

        # Agregar por anio
        df_anual = df_clima.groupby(['region', 'anio']).agg(
            temp_media_anual=('temp_media', 'mean'),
            precipitacion_total=('precipitacion_mm', 'sum'),
            temp_max_anual=('temp_media', 'max'),
            temp_min_anual=('temp_media', 'min')
        ).reset_index()

        registros_clima.append(df_anual)
        print(f"  {region:<20} OK — temp promedio: {df_anual['temp_media_anual'].mean():.1f}°C")
        time.sleep(0.3)

    except Exception as e:
        print(f"  {region:<20} ERROR: {e}")

df_clima_final = pd.concat(registros_clima, ignore_index=True)
df_clima_final = df_clima_final[df_clima_final['anio'] <= 2025]

df_clima_final.to_sql(
    'datos_climaticos_openmeteo',
    engine,
    if_exists='replace',
    index=False,
    schema='public'
)
print(f"\nTabla datos_climaticos_openmeteo: {len(df_clima_final)} registros")

# ================================================
# PARTE 2: GOOGLE TRENDS
# ================================================
print()
print("=" * 55)
print("PARTE 2: Google Trends — busquedas de dengue")
print("=" * 55)

pytrends = TrendReq(hl='es-PE', tz=300)

keywords = ['dengue', 'fiebre dengue', 'zancudo dengue']
registros_trends = []

# Busqueda nacional por anio
for anio in [2021, 2022, 2023, 2024, 2025]:
    try:
        timeframe = f'{anio}-01-01 {anio}-12-31'
        pytrends.build_payload(
            ['dengue'],
            cat=0,
            timeframe=timeframe,
            geo='PE'
        )
        df_trend = pytrends.interest_over_time()

        if not df_trend.empty:
            promedio = df_trend['dengue'].mean()
            maximo = df_trend['dengue'].max()
            registros_trends.append({
                'anio': anio,
                'region': 'NACIONAL',
                'keyword': 'dengue',
                'indice_promedio': round(float(promedio), 2),
                'indice_maximo': int(maximo)
            })
            print(f"  {anio} NACIONAL: indice promedio={promedio:.1f}, maximo={maximo}")
        time.sleep(1)
    except Exception as e:
        print(f"  {anio} ERROR: {e}")

# Busqueda por region (muestra de regiones principales)
regiones_geo = {
    'LIMA': 'PE-LIM',
    'PIURA': 'PE-PIU',
    'LA LIBERTAD': 'PE-LAL',
    'ICA': 'PE-ICA',
    'LORETO': 'PE-LOR'
}

for region, geo_code in regiones_geo.items():
    try:
        pytrends.build_payload(
            ['dengue'],
            cat=0,
            timeframe='2021-01-01 2025-12-31',
            geo=geo_code
        )
        df_trend = pytrends.interest_over_time()

        if not df_trend.empty:
            df_trend['anio'] = df_trend.index.year
            df_anual = df_trend.groupby('anio')['dengue'].agg(
                ['mean', 'max']
            ).reset_index()

            for _, row in df_anual.iterrows():
                registros_trends.append({
                    'anio': int(row['anio']),
                    'region': region,
                    'keyword': 'dengue',
                    'indice_promedio': round(float(row['mean']), 2),
                    'indice_maximo': int(row['max'])
                })
            print(f"  {region}: datos obtenidos")
        time.sleep(1.5)
    except Exception as e:
        print(f"  {region} ERROR: {e}")

if registros_trends:
    df_trends_final = pd.DataFrame(registros_trends)
    df_trends_final.to_sql(
        'google_trends_dengue',
        engine,
        if_exists='replace',
        index=False,
        schema='public'
    )
    print(f"\nTabla google_trends_dengue: {len(df_trends_final)} registros")

# ================================================
# PARTE 3: RSS NOTICIAS MINSA
# ================================================
print()
print("=" * 55)
print("PARTE 3: RSS Noticias MINSA y medios Peru")
print("=" * 55)

fuentes_rss = [
    ('MINSA', 'https://www.gob.pe/institucion/minsa/noticias.rss'),
    ('RPP', 'https://rpp.pe/rss/portada.xml'),
    ('El Comercio', 'https://elcomercio.pe/rss/salud.xml'),
]

keywords_dengue = ['dengue', 'brote', 'epidemia', 'aedes', 'zancudo',
                   'vector', 'fumigacion', 'alerta sanitaria']

registros_noticias = []

for fuente, url in fuentes_rss:
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries[:50]:
            titulo = entry.get('title', '').lower()
            resumen = entry.get('summary', '').lower()
            texto = titulo + ' ' + resumen

            if any(kw in texto for kw in keywords_dengue):
                fecha_str = entry.get('published', '')
                registros_noticias.append({
                    'fuente': fuente,
                    'titulo': entry.get('title', '')[:200],
                    'fecha_publicacion': fecha_str[:50],
                    'keywords_detectados': ','.join([
                        kw for kw in keywords_dengue if kw in texto
                    ]),
                    'url': entry.get('link', '')[:300]
                })
        print(f"  {fuente}: {len([r for r in registros_noticias if r['fuente']==fuente])} noticias de dengue")
    except Exception as e:
        print(f"  {fuente} ERROR: {e}")

if registros_noticias:
    df_noticias = pd.DataFrame(registros_noticias)
    df_noticias.to_sql(
        'noticias_dengue_rss',
        engine,
        if_exists='replace',
        index=False,
        schema='public'
    )
    print(f"\nTabla noticias_dengue_rss: {len(df_noticias)} registros")
else:
    print("  Sin noticias encontradas en este momento")

# ================================================
# VERIFICACION FINAL
# ================================================
print()
print("=" * 55)
print("VERIFICACION FINAL EN POSTGRESQL")
print("=" * 55)
with engine.connect() as conn:
    tablas = [
        'datos_climaticos_openmeteo',
        'google_trends_dengue',
        'noticias_dengue_rss'
    ]
    for tabla in tablas:
        try:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar()
            print(f"  {tabla}: {n} registros")
        except:
            print(f"  {tabla}: no existe aun")

print("\nFuentes externas cargadas exitosamente")