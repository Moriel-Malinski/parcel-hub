"""One status vocabulary for every provider."""

PENDING = "pending"                  # added, no data yet
NOT_FOUND = "not_found"              # carrier has no info yet
INFO_RECEIVED = "info_received"      # label created / seller shipped
IN_TRANSIT = "in_transit"
CUSTOMS = "customs"
OUT_FOR_DELIVERY = "out_for_delivery"
READY_FOR_PICKUP = "ready_for_pickup"
DELIVERED = "delivered"
EXCEPTION = "exception"              # failed attempt, returned, problem
EXPIRED = "expired"                  # carrier stopped updating

ALL = [PENDING, NOT_FOUND, INFO_RECEIVED, IN_TRANSIT, CUSTOMS,
       OUT_FOR_DELIVERY, READY_FOR_PICKUP, DELIVERED, EXCEPTION, EXPIRED]

FINAL = {DELIVERED}

# What a package says while nobody has told of it yet, or after a tracking site was asked and knows nothing.
# Neither is news: it never undoes what an email, a message or a carrier told before.
NOTHING_KNOWN = (PENDING, NOT_FOUND)

# Order used to sort and to make sure a status never "goes backwards"
# because one provider returned an older snapshot.
RANK = {s: i for i, s in enumerate(ALL)}
