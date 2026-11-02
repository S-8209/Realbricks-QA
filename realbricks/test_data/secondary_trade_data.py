TRADER_A = {"email": "sen@yopmail.com", "password": "Test@123", "pin": "0000","user_id":"3821"}  # seller
TRADER_B = {"email": "tyg@yopmail.com", "password": "Test@123", "pin": "0000","user_id":"3809"}  # buyer
# Woodside is the only property both traders hold that shows a Trade button in Portfolio → My Assets.
SM_PROPERTY_NAME = "Woodside"
SM_PROPERTY_ID = 281
TRADE_QTY = 5
# Keep below every other open ask on the property, so the buyer's bid can only match TRADER_A's ask.
TRADE_PRICE = 10.01
BUY_OWNERSHIP_EXCEEDED_MESSAGE = "You have exceeded the Buy out limit.(i.e more than 9.8%)."
SELL_OWNERSHIP_EXCEEDED_MESSAGE = "You have exceeded the sell out limit.(i.e more than {held} shares)"

# Form validation messages (shown inline on the Buy / Sell forms)
MIN_ORDER_AMOUNT_MESSAGE = "minimum transaction amount is $10"
MAX_ORDER_AMOUNT_MESSAGE = "maximum transaction amount is $10,000"
BUY_ZERO_SHARES_MESSAGE = "Please enter at least 1 share to continue."
SELL_ZERO_SHARES_MESSAGE = "Please enter at least 1 share to sell."
BUY_MIN_PRICE_MESSAGE = "minimum Limit Price is $0.01"
SELL_MIN_PRICE_MESSAGE = "minimum payment transfer limit is $0.01"
BUY_MAX_PRICE_MESSAGE = "maximum Limit Price is $10,000"
MIN_SHARE_PRICE_MESSAGE = "minimum share price for this property is $10.00"
