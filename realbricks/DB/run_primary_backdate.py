from realbricks.DB.db_connector import DBConnector

db = DBConnector()
db.backdate_purchase(user_id=4042, id=3793, days_back=61)
db.close()