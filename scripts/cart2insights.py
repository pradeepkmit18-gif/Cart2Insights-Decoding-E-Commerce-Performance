import os
import pandas as pd
from sqlalchemy import create_engine
from urllib.parse import quote_plus

# -----------------------------
# Database Configuration
# -----------------------------

username = "root"
password = quote_plus("Guvi@2026")   # encode special chars
host = "localhost"
port = "3306"
database = "cart2insights"

engine = create_engine(
    f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"
)

# -----------------------------
# Folder Path
# -----------------------------

folder_path = r"D:\Ai&Ml\T1- Cart2Insights-Decoding E-Commerce Performance\Project\Cart2Insights\data\cleaned"

# -----------------------------
# Load All CSV Files
# -----------------------------

for file in os.listdir(folder_path):

    if file.endswith(".csv"):

        try:
            file_path = os.path.join(folder_path, file)

            # Remove .csv extension
            table_name = os.path.splitext(file)[0]

            print(f"\nLoading Table : {table_name}")

            df = pd.read_csv(file_path)

            print(f"Rows : {len(df)}")
            print(f"Columns : {len(df.columns)}")

            # Create table and insert data
            df.to_sql(
                name=table_name,
                con=engine,
                if_exists="replace",   # replace existing table
                index=False
            )

            print(f"✅ {table_name} loaded successfully")

        except Exception as e:
            print(f"❌ Error loading {table_name}")
            print(e)

print("\n🎉 All files processed.")