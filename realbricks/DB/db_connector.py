import os
import time
import logging
from dotenv import load_dotenv
from sshtunnel import SSHTunnelForwarder
import psycopg2
from psycopg2.extras import RealDictCursor

load_dotenv()

logger = logging.getLogger(__name__)


class DBConnector:
    def __init__(self):
        self.tunnel = SSHTunnelForwarder(
            (os.getenv("SSH_HOST"), int(os.getenv("SSH_PORT", 22))),
            ssh_username=os.getenv("SSH_USER"),
            ssh_pkey=os.getenv("SSH_KEY_PATH"),
            remote_bind_address=(os.getenv("DB_HOST"), int(os.getenv("DB_PORT", 5432)))
        )
        self.tunnel.start()

        self.conn = psycopg2.connect(
            host="127.0.0.1",
            port=self.tunnel.local_bind_port,
            database=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            # The link already runs inside the SSH tunnel. Postgres' own TLS handshake hangs on some networks, so it is
            # off by default; set DB_SSLMODE=require to turn it back on.
            sslmode=os.getenv("DB_SSLMODE", "disable"),
            connect_timeout=30,
            password=os.getenv("DB_PASSWORD")
        )

    def fetch_one(self, query, params=None):
        with self.conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()

    def fetch_all(self, query, params=None):
        with self.conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()

    def backdate_purchase(self, user_id: int, id: int, days_back: int = 61) -> None:
        """Move a specific PrimaryBuyOrder record's createdAt date back in time,
        to skip the 60-day resale hold for testing purposes. Targets exactly
        one row, since 'id' uniquely identifies a single purchase record."""
        with self.conn.cursor() as cursor:
            cursor.execute(
                '''UPDATE public."PrimaryBuyOrder"
                SET "createdAt" = NOW() - INTERVAL %s
                WHERE "userId" = %s AND "id" = %s;''',
                (f"{days_back} days", user_id, id)
            )
            self.conn.commit()
        logger.info(f"Backdated purchase id={id} for userId={user_id} by {days_back} days")
    def backdate_secondary_purchases(self, user_id: int, days_back: int = 61) -> int:
        """Age every Secondary purchase this user made in the last 60 days, so shares bought on the Secondary Market
        are not held back by the resale hold. Returns how many rows moved."""
        with self.conn.cursor() as cursor:
            cursor.execute(
                '''UPDATE public."SecondaryBuyOrder"
                SET "createdAt" = "createdAt" - INTERVAL %s
                WHERE "buyerId" = %s AND "deletedAt" IS NULL AND "createdAt" > NOW() - INTERVAL '60 days';''',
                (f"{days_back} days", user_id)
            )
            moved = cursor.rowcount
            self.conn.commit()
        logger.info(f"Backdated {moved} secondary purchase(s) for userId={user_id} by {days_back} days")
        return moved

    def now(self):
        """DB server time — use as a 'since' marker so app and test clocks can't drift apart."""
        return self.fetch_one("SELECT NOW() AS now;")["now"]

    def get_holding_shares(self, user_id, property_id) -> int:
        """Total shares a user holds in a property, across Primary and Secondary rows."""
        row = self.fetch_one(
            '''SELECT COALESCE(SUM("noOfShares"), 0) AS shares FROM public."UserPropertyHoldings"
            WHERE "userId" = %s AND "propertyId" = %s AND "deletedAt" IS NULL;''',
            (user_id, property_id)
        )
        return int(row["shares"])

    def _poll(self, query, params, timeout_s, interval_s):
        deadline = time.monotonic() + timeout_s
        while True:
            self.conn.rollback()  # end the previous read so the next one sees new commits
            row = self.fetch_one(query, params)
            if row or time.monotonic() >= deadline:
                return row
            time.sleep(interval_s)

    def wait_for_matched_trade(self, buyer_id, seller_id, property_id, since, timeout_s=60, interval_s=3):
        """Wait for the MatchedTradeApproval row created when the buyer's bid matched the seller's ask."""
        return self._poll(
            '''SELECT * FROM public."MatchedTradeApproval"
            WHERE "buyerId" = %s AND "sellerId" = %s AND "propertyId" = %s AND "createdAt" >= %s
            ORDER BY id DESC LIMIT 1;''',
            (buyer_id, seller_id, property_id, since), timeout_s, interval_s
        )

    def wait_for_secondary_trade(self, match_id, timeout_s=60, interval_s=3):
        """Wait for the SecondaryBuyOrder row written once a matched trade is approved."""
        return self._poll(
            'SELECT * FROM public."SecondaryBuyOrder" WHERE "matchId" = %s;',
            (match_id,), timeout_s, interval_s
        )

    def wait_for_transfer(self, match_id, user_id, transaction_type, timeout_s=60, interval_s=3):
        """Wait for a user's Transfer row for a matched trade ('Sold' = seller payout, 'Bought' = buyer charge)."""
        return self._poll(
            '''SELECT * FROM public."Transfer"
            WHERE "matchId" = %s AND "userId" = %s AND "transactionType" = %s AND "deletedAt" IS NULL
            ORDER BY id DESC LIMIT 1;''',
            (match_id, user_id, transaction_type), timeout_s, interval_s
        )

    def wait_for_admin_otp(self, since, timeout_s=30, interval_s=1):
        """Wait for the admin login OTP written to AdminOTP after 'since' (a db.now() marker). Returns the code."""
        row = self._poll(
            '''SELECT otp FROM public."AdminOTP"
            WHERE "updatedAt" >= %s AND otp IS NOT NULL AND "deletedAt" IS NULL
            ORDER BY id DESC LIMIT 1;''',
            (since,), timeout_s, interval_s
        )
        return row["otp"] if row else None

    def close(self):
        self.conn.close()
        self.tunnel.close()


if __name__ == "__main__":
    db = DBConnector()
    result = db.fetch_one("SELECT version();")
    print(result)
    db.close()

# /home/sagar/tests/realbricks/DB/run_primary_backdate.py