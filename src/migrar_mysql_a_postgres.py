import pandas as pd
from sqlalchemy import create_engine

print("Conectando a MySQL...")
engine_mysql = create_engine(
    'mysql+mysqlconnector://root:root@localhost:3306/dengue_bigdata'
)

print("Leyendo tabla registros_dengue desde MySQL...")
df = pd.read_sql("SELECT * FROM registros_dengue", engine_mysql)
print(f"Registros leidos: {len(df)}")

print("Conectando a PostgreSQL...")
engine_postgres = create_engine(
    'postgresql+psycopg2://dengue_user:dengue2026@localhost:5432/dengue_bigdata'
)

print("Cargando tabla a PostgreSQL...")
df.to_sql(
    'raw_registros_dengue',
    engine_postgres,
    if_exists='replace',
    index=False
)

print(f"Migracion completada: {len(df)} registros en raw_registros_dengue")