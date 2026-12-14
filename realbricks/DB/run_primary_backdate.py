from realbricks.DB.db_connector import DBConnector

if __name__ == "__main__":  # changes a staging row: run it by hand, never on import or collection
    db = DBConnector()
    db.backdate_purchase(user_id=4042, id=3793, days_back=61)
    db.close()
