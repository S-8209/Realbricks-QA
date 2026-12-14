# import warnings
# warnings.filterwarnings("ignore", module=r"paramiko.*")  # hides the TripleDES warnings

# import pandas as pd            # <-- import at the top
# import psycopg2
# from psycopg2.extras import RealDictCursor
# # ...your other imports (sshtunnel, os, etc.)

# # ...your SSH tunnel / connection setup stays as it is...

# with conn.cursor(cursor_factory=RealDictCursor) as cur:
#     cur.execute('SELECT * FROM public."PrimaryBuyOrder" ORDER BY id DESC LIMIT 100')
#     rows = cur.fetchall()

#     # print(rows)   # <-- remove this line

#     # ---- paste the pandas block here ----
#     df = pd.DataFrame(rows)

#     pd.set_option("display.max_columns", None)
#     pd.set_option("display.width", 200)

#     cols = ["id", "createdAt", "userId", "propertyId", "noOfShares",
#             "pricePerShare", "totalInvestmentAmount", "equity",
#             "platformFee", "northcapTradeId"]
#     print(df[cols].to_string(index=False))

#     # Or, to see every column for the first 2 records:
#     # print(df.head(2).T)

from realbricks.DB.db_connector import DBConnector

if __name__ == "__main__":
    db = DBConnector()
    tables = db.fetch_all('SELECT * FROM public."PrimaryBuyOrder" ORDER BY id DESC LIMIT 1')
    print(tables)
    db.close()
