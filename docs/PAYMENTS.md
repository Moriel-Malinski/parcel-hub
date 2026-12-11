# Tax and fees to pay, and how ParcelHub keeps scams out

In many countries a parcel from abroad is taxed. The post office or the courier sends a message: pay the tax, customs or a handling fee, and the parcel is released. ParcelHub shows that request on the package, with a button that leads to the official site where it is paid.

A message that looks just like that is also the most common parcel scam: "your parcel is held at customs, pay 6 ₪ here", with a link to a page that copies the post office's and takes your card details. So this part of ParcelHub is built around one question: where may a button lead?

## The rules

1. **ParcelHub opens only addresses from its own list.** The list is in [`server/payees.py`](../server/payees.py): official sites, written there by hand, each with the day it was opened and read. A button never leads to a link that came in a message, and nothing from a message is put into an address.
2. **A link in a message is only described.** It is shown as text, never as something to tap. ParcelHub says one of four things about it: it leads to an official site, it leads to a post office site that ParcelHub has not checked itself, it is not on ParcelHub's list, or it imitates an official site.
3. **A message whose link imitates an official site is a scam, whatever it says.** It never adds a package and never moves a package's status. On a package of yours it is shown in red, as a suspected scam.
4. **A message that asks for money does not add a package by itself.** A request counts for a package that is already in ParcelHub. One exception: every link in the message leads to an official site, so it can take nobody to a scammer. Any other request about a number ParcelHub does not know is kept aside. It is listed in Settings → Messages from the phone, and the main screen says once that it came. If the parcel is yours, add it there with one tap, and the request joins it.

## What you see

On the package's page, under its status:

- **Tax or a fee to pay** (amber). The sum the message names, with "as the message says" beside it. Then what ParcelHub can say about the message's link, and a button to the official site. Where ParcelHub knows the page that takes the payment itself, the button says "Pay on …'s site". Where it knows only the organisation's own site or its page about import charges, the button says "To …'s site". A second button leads to the customs or tax authority of the country, for checking. Your tracking number is copied as you go, so you can paste it on the site. "I've paid" closes the request.
- **This looks like a scam** (red). The link imitates an official site, or the request came after a post office that is always paid first had already handed the parcel over. There is no button to pay, only buttons to check on the official sites, and "Delete this message".
- **A link ParcelHub does not know** (amber, with a question mark). The message may be honest: a courier that is not on the list, or another address of a company that is. ParcelHub says so, tells you not to pay through that link, and offers the official sites it does know.
- **Paid** (green). After "I've paid", or when a message arrives that says the payment went through. "Not paid after all" takes your own mark back.

In the list, the package's card gets a small tag: "To pay" with the sum, or "Suspected scam".

When the parcel is handed over, the request is over and the panel goes away. ParcelHub does not call that "paid": it only knows that nothing is asked any more.

## Your country

Who you pay depends on where you are: someone in France pays La Poste and the French customs, never Royal Mail. So ParcelHub wants to know the country your parcels are received in. Choose it in **Settings → Language → My country**. It decides two things:

- **Whose official sites are offered** when a message names nobody, or names a name that several countries share ("Correos" is Spain's post office, and Mexico's).
- **Whose imitations are looked for**: the post office and the customs of your country, and the couriers that work everywhere (DHL, UPS, FedEx). An address that carries another country's post office name is not called an imitation. Nobody asks you to pay that post office, and its name turns up in honest addresses, such as a seller's link to a site that follows parcels from China.

When no country is chosen, ParcelHub goes by what it has:

- the package's own destination, when the carrier's tracking tells it;
- the country the app's language belongs to, when that is one country (Hebrew: Israel, and likewise Japanese, Korean, Ukrainian, Turkish, Hindi);
- the language of the message itself, in the same way (a message in Hebrew was written for someone in Israel).

When nothing tells, it looks for imitations of every name on its list. That is the careful side: no scam passes for want of a country, but an honest address that carries some post office's name is then called an imitation too. Choosing your country ends that.

Where most of your packages go is not used as a guess. Someone who sends parcels abroad follows them in ParcelHub too.

## What counts as an imitation

Only the address a link names is judged, and of it only the host: `israelpost.co.il.pay-now.example` is not the post office's site, although it starts like it. What comes after the host proves nothing, and ParcelHub does not open links to see where they lead.

How a name counts depends on how telling it is:

| The name | Counts as an imitation | Does not |
| --- | --- | --- |
| A name nobody else has: `royalmail`, `israelpost`, `usps` | anywhere in the address (`royalmail-redelivery-fee.com`, `uspsparcel-fee.com`); with a digit or a foreign letter in place of a letter (`roya1mail.com`); misspelt by one or two letters, for a name of ten letters or more (`isrilpost.co`) | |
| A short name, or one that hides inside others: `dhl`, `ups`, `correos`, `laposte`, `anpost` | as a whole word (`la-poste.colis-frais.com`, `dhl-express.pay.info`); the shortest only at the start of a part of the address | inside another word: `japanpost.jp` is not An Post, `sign-ups.example` is not UPS, `lapostemobile.fr` is La Poste's own |
| A common word: `post`, `poste`, `gov`, `zoll`, `douane` | only together with the ending of the real address (`post-at.zustellung.info`, `gov-uk.customs-payment.com`) | anywhere else: `washingtonpost.com` |

Three kinds of address are never called an imitation:

- **A name that stands alone**: `dhl.fr`, `correos.com`, `royalmail.co.uk`. Companies hold their name in many countries, and ParcelHub cannot check them all. Such an address is one it does not know: it is not opened, and you are told not to pay through it. But when the same name is also put in front (`usps.com.usps.top`), it is an imitation.
- **An ending that belongs to the company**: `.dhl`, `.ups` and `.fedex` are run by those companies alone (the internet's root zone database, IANA, names them as managers), so `mydhl.express.dhl` is DHL's own site.
- **A post office site the Universal Postal Union lists** for some country, and any address under `.post`, the ending the UPU runs for postal services. ParcelHub has not checked these one by one, so it says exactly that: "the UPU lists it, ParcelHub has not checked it". It is not opened, and it calls for care.

A payee's name written before an "@" in an address (`israelpost.co.il@pay.example`) counts as an imitation, whatever comes after it: nobody honest writes an address that way.

## What ParcelHub can and cannot know

- **It reads what the message says.** Whether money is really owed, and how much, is shown only by the official site. That is why the button goes there and the sum is marked "as the message says".
- **A sender's name proves nothing.** Anyone can send a text message under the name "IsraelPost", and scam messages have appeared inside the same thread as real ones. ParcelHub never trusts a message because of who it claims to be from. It uses the name only to choose which official site to offer.
- **A short link** (`bit.ly/...`) hides where it leads, so it is "not on ParcelHub's list".
- **An email is read as text.** A link hidden behind a button in an email is not seen, so it is not judged. The request itself is still recognised, when it stands near the top of the email and names tax or customs.
- **Wording.** Requests are read in the app's 15 languages, and in Dutch, Polish and Swedish. English and Hebrew were tried on real wording. The other languages were written from how their post offices and customs phrase such notices, and tested on sample sentences only. A real message that is misread is a bug worth reporting, with its wording (and made-up numbers). A message in a language ParcelHub does not read is still linked to its package as a step, and its links are still judged, but it does not get the panel.
- **Text messages in other languages.** The phone helper passes on a message that carries a tracking number, whatever its language. A message with no number is passed on only when it has English or Hebrew delivery words, so a notice in another language that names no number stays on the phone. Teaching the helper more languages needs a new build of it.
- **The list is short.** 29 countries, three couriers. For a country that is not on it, ParcelHub knows no official site: a request is still shown on its package, with its link marked "not on ParcelHub's list".

## Who is on the list

Every address below was opened and read on the day written in [`server/payees.py`](../server/payees.py) (2026-12-09 for this list). The post office is the operator the Universal Postal Union names for the country. "Pay" means the page takes the payment itself. Otherwise the button leads to the post office's own page about parcels from abroad, or to its front page.

| Country | Main languages | Post office | Its button leads to | Customs or tax authority, for checking |
| --- | --- | --- | --- | --- |
| Argentina | Spanish | Correo Argentino | `correoargentino.com.ar`, front page | |
| Australia | English | Australia Post | `auspost.com.au`, front page | Australian Border Force, `abf.gov.au`: "Buying online" |
| Austria | German | Österreichische Post | `post.at`, front page | Ministry of Finance, `bmf.gv.at`: "Zoll", and its warning about internet fraud |
| Belgium | Dutch, French, German | bpost | `bpost.be`: "A parcel from outside the EU?" | Customs and Excise, `finances.belgium.be` |
| Brazil | Portuguese | Correios | `correios.com.br`: receiving international parcels | |
| Canada | English, French | Canada Post | `canadapost-postescanada.ca`: "How to pay duty and taxes" | Canada Border Services Agency, `cbsa-asfc.gc.ca`: "Importing by mail" |
| China | Chinese | China Post | `chinapost.com.cn`, front page | |
| Egypt | Arabic | Egypt Post | `egyptpost.gov.eg`, front page | |
| France | French | La Poste | **Pay**: `laposte.fr`, "Paiement des droits et taxes de douane" | Douane, `douane.gouv.fr`: "Achats en ligne" |
| Germany | German | Deutsche Post DHL | `dhl.de`: "Hilfe zu Zoll und Einfuhr" | Zoll, `zoll.de`: parcels and internet orders, and its warning about fake demands for payment |
| India | Hindi, English | India Post | `indiapost.gov.in`, front page | |
| Ireland | English | An Post | **Pay**: `anpost.com`, "Pay a Customs Charge" | Revenue, `revenue.ie`: "Customs for individuals" |
| Israel | Hebrew, Arabic | Israel Post | **Pay**: `israelpost.co.il`, "תשלום מכס" | Tax Authority, `gov.il`: **pay** at "תשלום מס על חבילות וצרורות דואר", check at "איתור סטטוס חבילה או מטען במערכות המכס" |
| Italy | Italian | Poste Italiane | `poste.it`: "Ricevere spedizioni dall'estero" | Agenzia delle Dogane e dei Monopoli, `adm.gov.it` |
| Japan | Japanese | Japan Post | `post.japanpost.jp`, front page | |
| Mexico | Spanish | Correos de México | `correosdemexico.gob.mx`, front page | |
| Netherlands | Dutch | PostNL | `postnl.nl`: "Inklaringskosten voor pakket van buiten de EU" | Douane, `douane.nl`: "Extra kosten bij online bestellingen" |
| New Zealand | English | NZ Post | `nzpost.co.nz`, front page | |
| Poland | Polish | Poczta Polska | `poczta-polska.pl`, front page | Ministry of Finance, `gov.pl` |
| Portugal | Portuguese | CTT | `ctt.pt`: "Desalfandegar Encomendas" | Portal das Finanças, `portaldasfinancas.gov.pt` |
| Russia | Russian | Russian Post | `pochta.ru`, front page | |
| South Korea | Korean | Korea Post | `koreapost.go.kr`, front page | |
| Spain | Spanish | Correos | `correos.es`: "Tramitación Aduanera en la Importación" | Agencia Tributaria, `agenciatributaria.gob.es`: "Aduanas", and its security notice |
| Sweden | Swedish | PostNord | `postnord.se`, front page | Tullverket, `tullverket.se` |
| Switzerland | German, French, Italian | Swiss Post | `post.ch`, front page | |
| Türkiye | Turkish | PTT | `ptt.gov.tr`, front page | |
| Ukraine | Ukrainian | Ukrposhta | `ukrposhta.ua`, front page | |
| United Kingdom | English | Royal Mail (and Parcelforce) | **Pay**: `royalmail.com`, "Pay a fee" | GOV.UK: "Tax and customs for goods sent from abroad" |
| United States | English | USPS | `usps.com`, front page | U.S. Customs and Border Protection, `cbp.gov`: "Internet Purchases" |

Couriers, in every country: DHL (`dhl.com`), UPS (`ups.com`), FedEx (`fedex.com`), each with its front page.

What the research found along the way, and why every address is opened before it goes in:

- The UPU's list of post office sites is not always current. It names an older address for Canada Post and for Egypt Post, and for Russia an address other than `pochta.ru`, where the post office is today.
- An address on the European Commission's list of customs sites had moved: Spain's tax agency now answers at `agenciatributaria.gob.es`, and the listed address sends on to it. An address first written down for Austria did not exist when it was opened, and two guessed addresses (Germany, Ireland) did not either.
- Two post offices could not be read and were left out: Emirates Post (its site answers with a robot check) and Saudi Post (its site did not load). Their addresses are still among those the UPU lists, so a link to them is never called an imitation.
- Russian Post's site answers with its own error page outside Russia. The address is the post office's, and the button will work for someone there.

## Adding a country, a payee or an address

A payee is a post office, a courier or a customs authority that people pay tax or fees to. To add one, add a `Payee` to `PAYEES` in `server/payees.py`:

1. **Find its site from a source you already trust**: the Universal Postal Union's page for the country names the post office and its site, and a government's own portal names its customs. Never start from a message or a search advertisement.
2. **Open every address you write down, the same day**, and read the page. An address from a list may have moved, and a guessed one usually does not exist. Write the day in a comment.
3. `domains`: the hosts it owns. Every host under one of them counts as its own, so list only domains that belong to it alone. Add another domain only when its own site sends people there (`track.bpost.be` sends on to `track.bpost.cloud`). A site that sends people *to* the official one proves nothing.
4. `site_url`: its front page, or better its page about parcels from abroad. `pay_url`: only a page that takes the payment itself. `check_url`: where to check that something is owed, for a customs authority its page about parcels or its own warning about scams. All `https`, on its own domain, with no `?` part. They are opened exactly as written.
5. How its name is found in addresses that are not its own: `brands` for a name nobody else has, `marks` for a short name or one that hides inside others, `generic` for a common word (see the table above). When in doubt choose the weaker one: a missed imitation is still an address ParcelHub does not open, and a false alarm calls an honest message a scam.
6. `words`: how messages name it, and `carriers`: its name as a package's carrier. `country`: two letters.
7. `paid_before_handover=True` if it never hands a parcel over first and bills later. Then a request that comes after delivery is treated as a scam.
8. Add its real and imitated addresses to the table of links in `tests/test_payments.py`, and run `python -m pytest -q`. One test checks every payee: `https`, its own domain, nothing added to the address, and none of its own addresses read as an imitation of another.

A language is a set of nine word lists in [`server/paywords.py`](../server/paywords.py), with sample sentences in the tests: one that asks, one that says "paid", one that says nothing is owed, one that only might be.

Never copy a real person's tracking number, message or receipt into the repository. Retype the wording with made-up numbers.

## How a message is read

Sentence by sentence, because the same words say opposite things:

| The message says | It is read as |
| --- | --- |
| "Import duty of $12.50 is due. Pay here: ..." | a request |
| "Your parcel will be released once payment is received" | a request: the payment has not happened |
| "If it is not paid within 48 hours..." | a request |
| "Payment received. Thank you" | paid |
| "No customs fees are due" | nothing |
| "You may need to pay customs duties on delivery" | nothing: it only might be |
| "Your parcel is due to arrive tomorrow" | nothing |

A request also has to say what the money is for, how much, or where to pay. In a long text (an email) the sentence that asks, or the one beside it, has to name tax or customs, because shops write "fees", "tax" and "pay" in every order email.

A message is read with the words of its own language, and the English ones, which turn up everywhere. The language is told by its letters, then by its small words.

The phone helper needs no update for any of this. It passes on messages that look like delivery notices, and the rules above are applied by ParcelHub itself.
