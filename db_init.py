import sqlite3
import pandas as pd
import os
import glob
import re

DB_NAME = 'hospital.db'
EXPORTS_DIR = 'exports'

def clean_col_name(col):
    # Convert camelCase to snake_case
    s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', col)
    return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()

def init_db():
    print(f"Initializing {DB_NAME}...")
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # 1. Create Audit Log Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        user_query TEXT,
        intent TEXT,
        generated_sql TEXT,
        reasoning TEXT,
        status TEXT
    )
    ''')
    print("Created 'audit_log' table.")

    # 2. Ingest CSVs
    csv_files = glob.glob(os.path.join(EXPORTS_DIR, '*.csv'))
    
    if not csv_files:
        print(f"No CSV files found in {EXPORTS_DIR}. Please check the path.")
        return

    for file_path in csv_files:
        filename = os.path.basename(file_path)
        # Infer table name: Revenue_Fin_Scm_v1.csv -> revenue
        # Remove _Fin_Scm_v1...
        table_name = filename.split('_')[0].lower()
        if table_name == 'avgobd': table_name = 'avg_obd' # distinct structure if any
        
        try:
            print(f"Loading {filename} into table '{table_name}'...")
            df = pd.read_csv(file_path)
            
            # Clean columns
            df.columns = [clean_col_name(c) for c in df.columns]
            
            # Parse dates if 'date' column exists
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'], errors='coerce')
                # Format as string YYYY-MM-DD for SQLite
                df['date'] = df['date'].dt.strftime('%Y-%m-%d')
            
            df.to_sql(table_name, conn, if_exists='replace', index=False)
            print(f"  -> Loaded {len(df)} rows.")
            
        except Exception as e:
            print(f"Error loading {filename}: {e}")

    conn.commit()
    conn.close()
    print("Database initialization complete.")

if __name__ == '__main__':
    init_db()
