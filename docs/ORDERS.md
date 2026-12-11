# Orders: a package from the moment you order

A shop confirms an order at once, by email and often by text message, and gives the order's number. The parcel's own tracking number comes days later. Some shops never send one: they hand the parcel to a local courier that tells of it by text message only.

ParcelHub used to need a tracking number to show a package, so a new order was not shown at all. Now the shop's confirmation adds the order as a package of its own:

- It is in the first chapter of the journey, **Ordered**, and its status says "Ordered".
- It carries the shop's name and the order number. Where the tracking number will be, it says "no number yet".
- Tracking sites are not asked about it, as there is no number to ask about. What is known comes from the emails and messages about it.

## What adds an order

| What arrives | What ParcelHub does |
|---|---|
| An email that opens by confirming an order and gives its number: "Order #1234 confirmed", "Thank you for your order", "קבלה עבור הזמנתך מס' 1234", "Bestellbestätigung" | adds the order |
| A text message from the phone ([the helper](HELPER.md)) that confirms an order, with the order's number or from a sender with a name: "הזמנתך 1234 התקבלה", "MyShop: your order #1234 is confirmed" | adds the order |
| The same order told again, by the other route or a second time | a step in that order's journey, not a second package |
| An email or a message that names the order and brings a tracking number | the order gets the number and is followed like any package |
| A later message with no number, from the sender whose one open package this is | a step in its journey |

An email needs the order's number. A text message needs the number or a sender's name ("MyShop"): a confirmation from a plain phone number with no order number says too little to make a package of.

## What does not

- **An order that is not a parcel.** A meal and a food app's receipt, a flight, a hotel, a table, a ticket, a subscription, a licence, an app store's receipt, a gift card, a hosting plan, a taxi. They are confirmed with the very same words, so they are told apart by other words in the message and by the sender's name (`NOT_A_PARCEL` in [`server/orders.py`](../server/orders.py)).
- **An old order.** A confirmation that is more than 7 days old when ParcelHub first reads it adds nothing: that parcel has arrived long ago, or never will. This matters when Gmail is connected for the first time and after an update, when 30 days of email are read at once. The email is kept, and joins the package if a tracking number for that order turns up.
- **An email about an old order.** "Tell us what you thought of your purchase", "your order was cancelled", "your refund".
- **A request to pay, and a scam.** See [Tax and fees to pay](PAYMENTS.md).
- **An advertisement and a sign-in code.**
- **An email you sent to yourself**: a note, or a digest of your other emails. It quotes what shops wrote and is none of them. A tracking number in it is still taken.

Something will still slip through: a small restaurant that writes "thank you for your order 1234" and nothing else looks exactly like a shop. Delete that package. ParcelHub remembers the order, and its next email does not add it again.

## The order's number

- A long number (six characters or more, five digits in a row) is taken to be this order's alone. Whatever names it joins the order, from any sender.
- A short number ("#1001") is every shop's, so it counts only together with the shop: the email's sender, or the text message's sender, has to carry the same name as the order's shop ("MYSHOP" and "MyShop" are one).
- A short number is taken only where the text says it is the order's number: after "#", "no.", "number", "מס'", "n°", "Bestellnummer", "订单号" and the like. A bare "order 12" is not a number.
- An order's number is never used as a tracking number, and it is never sent to a tracking site.

## When the tracking number comes

An email or a message that names the order and gives a tracking number hands that number to the order's package. From then on it is an ordinary package: tracking sites are asked about it, and its journey continues under the "Ordered" chapter it started with.

The join is made by the order's number only. "The same shop" is not enough to give one parcel's number to another order, because a wrong guess hides a parcel and a second entry does not. So a courier's text message that gives its own number and does not name the order adds a second package. Delete the one you do not need.

## No customs inside one country

A parcel that never leaves the country meets no customs, so its progress line has five stages and not six: Ordered, Shipped, On the way, Nearby, Delivered. ParcelHub takes a delivery to be inside one country when one of these holds:

- **The shop that confirmed the order is in your own country.** That is read from its address: who sent the email, or the link in the text message, ends with your country's own ending (`.co.il`, `.de`, `.co.uk`). Your country is the one chosen in *Settings → Language → My country*, or the one the app's language tells.
- **A courier inside the country told of the parcel by text message**, under its own number or with no number. Wherever the parcel came from, it is in the country now.
- **The carrier names the same country at both ends.**

A step at customs says otherwise and wins, and so do two different countries from the carrier. When nothing is known, the line keeps its customs stage. That includes a shop inside your country whose address ends with `.com`: nothing in its email says where it is.

## Languages

Confirmations are read in the app's 15 languages, and in Dutch, Polish and Swedish. English is tried on every text, as it turns up everywhere.

Shops confirm an order in the same few ways in every country, because most of them run on a handful of shop platforms and send what the platform sends by default. To learn those ways, two things were read:

- the community translations of Magento 2's sales emails (the `magento-l10n` projects on GitHub, which their authors publish under the Open Software License 3.0 or the Academic Free License 3.0);
- what Shopify says its default order confirmation holds, by email and by text message.

They were read to learn how each language says it. No file of theirs is part of ParcelHub. The patterns in `CONFIRMED_BY_LANGUAGE` and the sentences in the tests were written for ParcelHub. They are made of the everyday phrases every shop uses, such as "thank you for your order" and "order confirmation" in each language, so a short phrase here and there reads the same as in any shop's email.

Hebrew and English were also tried on real emails and messages. The other languages were tested on sample sentences only, so a confirmation that is not recognised is worth reporting.

### Adding a language, or a wording

1. Add the sentences to `CONFIRMED_BY_LANGUAGE` in `server/orders.py`, and the word for an order to `_WORD`, `_NAMED` and `MAIL_WORDS` there.
2. Add words for the orders that are not parcels to `NOT_A_PARCEL` (a booking, a ticket, a subscription).
3. Add sample sentences to `SAID` in `tests/test_orders.py`, and one that is about an order without confirming it to `NOT_SAID`. Run `python -m pytest -q`.
4. If the helper should pass such a text message, add the wording to `ORDER` in `helper-android/…/DeliveryFilter.kt` too. The helper's rule is deliberately simpler: it only decides what may leave the phone.

Test texts use made-up shops and numbers. Never copy a real message, order number or address into the repository.
