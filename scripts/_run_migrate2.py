from sqlalchemy import text
from app.db.database import engine

sql = open("_migrate_documents.sql", encoding="utf-8").read()
with engine.connect() as conn:
    conn.execute(text(sql))
    conn.commit()
print("OK")
