"""Who is paid tax or fees on a parcel, and where: the only addresses ParcelHub ever opens for a payment.

Three kinds: a country's post office, its customs or tax authority, and the couriers that work
everywhere. Every entry was checked by a person or an assistant on the day written beside it: the
operator is the one the Universal Postal Union (UPU) lists for the country, and its site was opened
and seen to be its own. How to add one: docs/PAYMENTS.md. This module imports nothing of the server.
"""
import re
from dataclasses import dataclass


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.I)


@dataclass(frozen=True)
class Payee:
    id: str
    kind: str                       # "post", "customs" or "courier"
    names: dict                     # language code -> name; "en" is always there
    domains: tuple                  # its own hosts; any host under one of them is its own too
    site_url: str                   # its front page, or its page about import charges. Opened as written
    pay_url: str | None = None      # a page that takes the payment itself
    check_url: str | None = None    # where to check that something is owed, when that is another page
    words: re.Pattern | None = None  # how messages name it
    carriers: tuple = ()            # its name as a package's carrier
    # How its name is found in an address that is not its own (payments._imitated). Letters and digits only.
    brands: tuple = ()              # a name nobody else has ("royalmail"): counts anywhere inside a word, or misspelt
    marks: tuple = ()               # a short name, or one that hides in others ("anpost" in "japanpost"): a whole word only
    generic: tuple = ()             # a common word ("post", "gov"): only right before the ending of its own addresses
    country: str | None = None      # None for a courier that works everywhere
    paid_before_handover: bool = False  # it never hands a parcel over first and asks later


P, C, K = "post", "customs", "courier"

# "Correos" alone is Spain's post office, and Mexico's for someone in Mexico. With another country's name it is neither.
_CORREOS = (r"\bcorreos\b(?! del? (?:chile|costa rica|cuba|bolivia|ecuador|guatemala|el salvador|honduras|nicaragua"
            r"|panam[aá]|paraguay|per[uú]|venezuela|colombia|uruguay|m[eé]xico|espa[nñ]a))")

PAYEES: tuple[Payee, ...] = (
    # ---------- Israel ----------
    Payee(
        id="israel_post", kind=P, country="IL",
        names={"en": "Israel Post", "he": "דואר ישראל", "ar": "بريد إسرائيل", "ru": "Почта Израиля"},
        # postil.com is the post's own mail domain: its receipts and invoices come from it, and the
        # emails it sends from israelpost.co.il give postil.com addresses to write to.
        domains=("israelpost.co.il", "postil.com"),
        site_url="https://israelpost.co.il/",
        # Checked 2026-12-09: the page "תשלום מכס | דואר ישראל" asks for the parcel number, then takes the payment.
        pay_url="https://israelpost.co.il/שירותים/תשלום-מכס/",
        words=_rx(r"דואר ישראל", r"רשות הדואר", r"חברת הדואר", r"israel[ _]?post", r"\bdoar\b"),
        carriers=("israel post",),
        brands=("israelpost", "israelipost", "doarisrael", "postisrael"),
        paid_before_handover=True,
    ),
    Payee(
        id="israel_tax", kind=C, country="IL",
        names={"en": "Israel Tax Authority", "he": "רשות המסים"},
        domains=("gov.il",),
        site_url="https://www.gov.il/he/service/tax-payment-parcels-and-mail-bundles",
        # Checked 2026-12-09: "תשלום מס על חבילות וצרורות דואר", the Tax Authority's own service page.
        pay_url="https://www.gov.il/he/service/tax-payment-parcels-and-mail-bundles",
        # "איתור סטטוס חבילה או מטען במערכות המכס": says whether a parcel waits for customs and who handles it.
        check_url="https://www.gov.il/he/service/cargo-id",
        words=_rx(r"רשות המי?סים", r"המכס\b", r"tax authority", r"israel customs", r"\bgov\.il\b"),
        generic=("gov",),
        paid_before_handover=True,
    ),

    # ---------- post offices: the UPU's designated operator, site opened 2026-12-09 ----------
    Payee(
        id="royal_mail", kind=P, country="GB", names={"en": "Royal Mail"},
        # royalmail.com's own front page links to parcelforce.com and to royalmailgroup.com.
        domains=("royalmail.com", "parcelforce.com", "royalmailgroup.com"), site_url="https://www.royalmail.com/",
        # "Pay a Fee": for a "Fee to Pay" card, with a "Customs Charge" choice.
        pay_url="https://www.royalmail.com/receiving-mail/pay-a-fee",
        words=_rx(r"royal ?mail", r"parcelforce"), carriers=("royal mail", "parcelforce"),
        brands=("royalmail",), paid_before_handover=True,
    ),
    Payee(
        id="an_post", kind=P, country="IE", names={"en": "An Post"},
        domains=("anpost.com", "anpost.ie"), site_url="https://www.anpost.com/",
        # "Pay a Customs Charge": takes the tracking ID. "This must be paid within 10 working days."
        pay_url="https://www.anpost.com/Post-Parcels/Receiving/Pay-Customs-Charge",
        words=_rx(r"\ban ?post\b"), carriers=("an post",),
        marks=("anpost",), paid_before_handover=True,
    ),
    Payee(
        id="la_poste", kind=P, country="FR", names={"en": "La Poste", "fr": "La Poste"},
        domains=("laposte.fr",), site_url="https://www.laposte.fr/",
        # "Paiement des droits et taxes de douane": takes a tracking number or the number on the delivery notice.
        pay_url="https://www.laposte.fr/frais-droits-douane",
        words=_rx(r"\bla ?poste\b(?! (?:suisse|tunisienne|monaco|(?:du |de la |de |d')(?:b[eé]nin|s[eé]n[eé]gal|togo|mali|burkina|c[oô]te"
                  r"|guin[eé]e|gabon|niger|cameroun|congo|tchad|ha[iï]ti)))", r"colissimo"),
        carriers=("la poste", "colissimo"),
        brands=("colissimo",), marks=("laposte",), paid_before_handover=True,
    ),
    Payee(
        id="deutsche_post", kind=P, country="DE", names={"en": "Deutsche Post DHL"},
        domains=("deutschepost.de", "dhl.de"),
        # "Hilfe zu Zoll und Einfuhr": DHL's own help pages on import charges and how they are paid.
        site_url="https://www.dhl.de/de/privatkunden/hilfe-kundenservice/themen/international/zoll.html",
        words=_rx(r"deutsche ?post", r"dhl paket", r"\bdhl\b"), carriers=("deutsche post", "dhl paket"),
        brands=("deutschepost",),
    ),
    Payee(
        id="correos_es", kind=P, country="ES", names={"en": "Correos"},
        domains=("correos.es",),
        # "Tramitación Aduanera en la Importación"
        site_url="https://www.correos.es/es/es/particulares/recibir/tramitacion-aduanera-en-la-importacion",
        words=_rx(r"\bcorreos(?: de)? espa[nñ]a\b", _CORREOS), carriers=("correos",),
        marks=("correos",),             # a whole word only: correosdecuba.cu and correosexpress.com are not imitations of it
    ),
    Payee(
        id="poste_italiane", kind=P, country="IT", names={"en": "Poste Italiane"},
        domains=("poste.it",),
        # "Ricevere spedizioni dall'estero"
        site_url="https://www.poste.it/ricevere-spedizioni-da-estero/",
        words=_rx(r"poste ?italiane", r"\bposte\.it\b"), carriers=("poste italiane",),
        brands=("posteitaliane",), generic=("poste",),
    ),
    Payee(
        id="ctt", kind=P, country="PT", names={"en": "CTT"},
        domains=("ctt.pt",),
        # "Desalfandegar Encomendas"
        site_url="https://www.ctt.pt/particulares/receber/desalfandegar/desalfandegar-encomendas",
        words=_rx(r"\bctt\b"), carriers=("ctt",),
        generic=("ctt",),
    ),
    Payee(
        id="correios_br", kind=P, country="BR", names={"en": "Correios"},
        domains=("correios.com.br",),
        # "Recebimento de Encomendas Internacionais"
        site_url="https://www.correios.com.br/receber/encomenda/internacional",
        words=_rx(r"\bcorreios\b(?! de (?:portugal|angola|cabo verde|mo[cç]ambique|macau|s[aã]o tom[eé]|timor))"), carriers=("correios",),
        marks=("correios",),
    ),
    Payee(
        id="postnl", kind=P, country="NL", names={"en": "PostNL"},
        domains=("postnl.nl",),
        # "Inklaringskosten voor pakket van buiten de EU"
        site_url="https://www.postnl.nl/ontvangen/pakket-ontvangen/pakket-uit-het-buitenland/",
        words=_rx(r"\bpostnl\b"), carriers=("postnl",),
        marks=("postnl",),
    ),
    Payee(
        id="bpost", kind=P, country="BE", names={"en": "bpost"},
        domains=("bpost.be", "bpost.cloud"),      # track.bpost.be, its own address, sends on to track.bpost.cloud
        # "A parcel from outside the EU?"
        site_url="https://www.bpost.be/en/shopping-outside-eu",
        words=_rx(r"\bbpost\b"), carriers=("bpost",),
        marks=("bpost",),
    ),
    Payee(
        id="canada_post", kind=P, country="CA", names={"en": "Canada Post", "fr": "Postes Canada"},
        domains=("canadapost-postescanada.ca", "canadapost.ca"),
        # "How to pay duty and taxes"
        site_url="https://www.canadapost-postescanada.ca/cpc/en/support/kb/receiving/delivery-faq/how-to-pay-duty-and-taxes-online-canada-post.page",
        words=_rx(r"canada ?post", r"postes ?canada"), carriers=("canada post",),
        brands=("canadapost", "postescanada"),
    ),
    Payee(
        id="usps", kind=P, country="US", names={"en": "USPS"},
        domains=("usps.com",), site_url="https://www.usps.com/",
        words=_rx(r"\busps\b", r"(?:u\.?s\.?|united states) postal service"), carriers=("usps",),
        brands=("usps",),
    ),
    Payee(
        id="auspost", kind=P, country="AU", names={"en": "Australia Post"},
        domains=("auspost.com.au",), site_url="https://auspost.com.au/",
        words=_rx(r"australia ?post", r"\bauspost\b"), carriers=("australia post",),
        brands=("australiapost",), marks=("auspost",),
    ),
    Payee(
        id="nzpost", kind=P, country="NZ", names={"en": "NZ Post"},
        domains=("nzpost.co.nz",), site_url="https://www.nzpost.co.nz/",
        words=_rx(r"\bnz ?post\b", r"new zealand post"), carriers=("nz post", "new zealand post"),
        marks=("nzpost",),
    ),
    Payee(
        id="post_at", kind=P, country="AT", names={"en": "Austrian Post", "de": "Österreichische Post"},
        domains=("post.at",), site_url="https://www.post.at/",
        words=_rx(r"österreichische post", r"austrian post", r"\bpost\.at\b"), carriers=("austrian post", "österreichische post"),
        generic=("post",),
    ),
    Payee(
        id="swiss_post", kind=P, country="CH", names={"en": "Swiss Post", "de": "Die Post", "fr": "La Poste Suisse", "it": "La Posta"},
        domains=("post.ch", "poste.ch"), site_url="https://www.post.ch/en",
        words=_rx(r"swiss ?post", r"schweizerische post", r"poste suisse", r"\bpost\.ch\b"), carriers=("swiss post",),
        brands=("swisspost",), generic=("post", "poste"),
    ),
    Payee(
        id="japan_post", kind=P, country="JP", names={"en": "Japan Post", "ja": "日本郵便"},
        domains=("japanpost.jp",), site_url="https://www.post.japanpost.jp/",
        words=_rx(r"日本郵便", r"郵便局", r"japan ?post"), carriers=("japan post",),
        brands=("japanpost",),
    ),
    Payee(
        id="korea_post", kind=P, country="KR", names={"en": "Korea Post", "ko": "우체국"},
        domains=("koreapost.go.kr", "epost.go.kr"), site_url="https://www.koreapost.go.kr/",
        words=_rx(r"우체국", r"우정사업본부", r"korea ?post"), carriers=("korea post",),
        brands=("koreapost",),
    ),
    Payee(
        id="china_post", kind=P, country="CN", names={"en": "China Post", "zh": "中国邮政"},
        domains=("chinapost.com.cn",), site_url="https://www.chinapost.com.cn/",
        words=_rx(r"中国邮政", r"中國郵政", r"china ?post"), carriers=("china post",),
        brands=("chinapost",),
    ),
    Payee(
        id="india_post", kind=P, country="IN", names={"en": "India Post", "hi": "भारतीय डाक"},
        domains=("indiapost.gov.in",), site_url="https://www.indiapost.gov.in/",
        words=_rx(r"india ?post", r"भारतीय डाक", r"इंडिया पोस्ट"), carriers=("india post",),
        brands=("indiapost",),
    ),
    Payee(
        id="ptt", kind=P, country="TR", names={"en": "PTT"},
        domains=("ptt.gov.tr",), site_url="https://www.ptt.gov.tr/",
        words=_rx(r"\bptt\b"), carriers=("ptt",),
        generic=("ptt",),
    ),
    Payee(
        id="ukrposhta", kind=P, country="UA", names={"en": "Ukrposhta", "uk": "Укрпошта", "ru": "Укрпочта"},
        domains=("ukrposhta.ua",), site_url="https://www.ukrposhta.ua/",
        words=_rx(r"укрпошт", r"укрпочт", r"ukrposhta"), carriers=("ukrposhta",),
        brands=("ukrposhta",),
    ),
    Payee(
        # The UPU lists ruspost.eu. pochta.ru answers under the name "Почта России" (an error page from abroad).
        id="russian_post", kind=P, country="RU", names={"en": "Russian Post", "ru": "Почта России"},
        domains=("pochta.ru",), site_url="https://www.pochta.ru/",
        words=_rx(r"почта россии", r"почты россии", r"russian post", r"\bpochta\.ru\b"), carriers=("russian post",),
        brands=("pochtarossii", "russianpost"), generic=("pochta",),
    ),
    Payee(
        id="correos_mx", kind=P, country="MX", names={"en": "Correos de México"},
        domains=("correosdemexico.gob.mx", "correosdemexico.com.mx"), site_url="https://www.correosdemexico.gob.mx/",
        words=_rx(r"correos de m[eé]xico", r"servicio postal mexicano", r"sepomex", _CORREOS),
        carriers=("correos de mexico", "correos de méxico"),
        brands=("correosdemexico", "sepomex"), marks=("correos",),
    ),
    Payee(
        id="correo_ar", kind=P, country="AR", names={"en": "Correo Argentino"},
        domains=("correoargentino.com.ar",), site_url="https://www.correoargentino.com.ar/",
        words=_rx(r"correo argentino"), carriers=("correo argentino",),
        brands=("correoargentino",),
    ),
    Payee(
        id="poczta_polska", kind=P, country="PL", names={"en": "Poczta Polska"},
        domains=("poczta-polska.pl",), site_url="https://www.poczta-polska.pl/",
        words=_rx(r"poczta polska"), carriers=("poczta polska",),
        brands=("pocztapolska",),
    ),
    Payee(
        id="postnord_se", kind=P, country="SE", names={"en": "PostNord"},
        domains=("postnord.se",), site_url="https://www.postnord.se/",
        words=_rx(r"\bpostnord\b"), carriers=("postnord",),
        brands=("postnord",),
    ),
    Payee(
        # egyptpost.org, the address the UPU lists, sends on to egyptpost.gov.eg.
        id="egypt_post", kind=P, country="EG", names={"en": "Egypt Post", "ar": "البريد المصري"},
        domains=("egyptpost.gov.eg", "egyptpost.org"), site_url="https://egyptpost.gov.eg/",
        words=_rx(r"البريد المصري", r"egypt ?post"), carriers=("egypt post",),
        brands=("egyptpost",),
    ),
    # Not here: Emirates Post (emiratespost.ae answers with a robot check and could not be read) and Saudi Post
    # (sp.com.sa did not load). They stay among the addresses the UPU lists, below.

    # ---------- couriers that work everywhere, sites opened 2026-12-09 ----------
    # Each also has an ending of its own (".dhl", ".ups", ".fedex"): IANA's root zone database names the company
    # as its manager, so nobody else can have an address under it. https://mydhl.express.dhl/ is DHL's "MyDHL+".
    Payee(id="dhl", kind=K, names={"en": "DHL"}, domains=("dhl.com", "dhl"), site_url="https://www.dhl.com/",
          words=_rx(r"\bdhl\b"), carriers=("dhl",), marks=("dhl",)),
    Payee(id="ups", kind=K, names={"en": "UPS"}, domains=("ups.com", "ups"), site_url="https://www.ups.com/",
          words=_rx(r"\bUPS\b|\bups\.com\b"), carriers=("ups",), marks=("ups",)),
    Payee(id="fedex", kind=K, names={"en": "FedEx"}, domains=("fedex.com", "fedex"), site_url="https://www.fedex.com/",
          words=_rx(r"\bfedex\b", r"federal express"), carriers=("fedex",), brands=("fedex",)),

    # ---------- customs and tax authorities ----------
    # Pages opened 2026-12-09.
    Payee(id="gov_uk", kind=C, country="GB", names={"en": "GOV.UK"}, domains=("gov.uk",),
          site_url="https://www.gov.uk/goods-sent-from-abroad",
          check_url="https://www.gov.uk/goods-sent-from-abroad",       # "Tax and customs for goods sent from abroad"
          words=_rx(r"\bhmrc\b", r"hm revenue", r"border force", r"\bgov\.uk\b"), generic=("gov",)),
    Payee(id="us_cbp", kind=C, country="US", names={"en": "U.S. Customs and Border Protection"}, domains=("cbp.gov",),
          site_url="https://www.cbp.gov/trade/basic-import-export/internet-purchases",
          check_url="https://www.cbp.gov/trade/basic-import-export/internet-purchases",   # "Internet Purchases"
          words=_rx(r"customs and border protection", r"\bcbp\b")),
    Payee(id="ca_cbsa", kind=C, country="CA", names={"en": "Canada Border Services Agency", "fr": "Agence des services frontaliers du Canada"},
          domains=("cbsa-asfc.gc.ca",),
          site_url="https://www.cbsa-asfc.gc.ca/import/postal-postale/menu-eng.html",
          check_url="https://www.cbsa-asfc.gc.ca/import/postal-postale/menu-eng.html",    # "Importing by mail"
          words=_rx(r"\bcbsa\b", r"canada border services", r"\basfc\b"), brands=("cbsaasfc",)),
    Payee(id="au_abf", kind=C, country="AU", names={"en": "Australian Border Force"}, domains=("abf.gov.au",),
          site_url="https://www.abf.gov.au/buying-online/buying-online",
          check_url="https://www.abf.gov.au/buying-online/buying-online",                 # "Buying online"
          words=_rx(r"australian border force", r"\babf\b")),
    # The sites are the ones on the European Commission's list of national customs sites
    # (taxation-customs.ec.europa.eu). Each was opened 2026-12-09, and two addresses on that list had moved.
    Payee(id="de_zoll", kind=C, country="DE", names={"en": "German Customs", "de": "Zoll"}, domains=("zoll.de",),
          # "Post- oder Kuriersendungen, Internetbestellungen"
          site_url="https://www.zoll.de/DE/Privatpersonen/Postsendungen-Internetbestellungen/postsendungen-internetbestellungen_node.html",
          # "Warnhinweis: Betrugsversuche": its own warning about demands for money in the name of customs or of a parcel service.
          check_url="https://www.zoll.de/DE/Privatpersonen/Postsendungen-Internetbestellungen/Phishing-Mails-und-gefaelschte-Bescheide/"
                    "phishing-mails-und-gefaelschte-bescheide_node.html",
          words=_rx(r"\bzoll\.de\b", r"zollamt", r"hauptzollamt"), generic=("zoll",)),
    Payee(id="fr_douane", kind=C, country="FR", names={"en": "French Customs", "fr": "Douane"}, domains=("douane.gouv.fr",),
          site_url="https://www.douane.gouv.fr/particuliers/achats-en-ligne",           # "Achats en ligne"
          check_url="https://www.douane.gouv.fr/particuliers/achats-en-ligne",
          words=_rx(r"douane\.gouv", r"douane française"), generic=("douane",)),
    Payee(id="es_aeat", kind=C, country="ES", names={"en": "Spanish Tax Agency", "es": "Agencia Tributaria"},
          # agenciatributaria.es, the address on the Commission's list, sends on to sede.agenciatributaria.gob.es.
          domains=("agenciatributaria.gob.es", "agenciatributaria.es"),
          site_url="https://sede.agenciatributaria.gob.es/Sede/aduanas_.html",          # "Aduanas"
          check_url="https://sede.agenciatributaria.gob.es/Sede/condiciones-uso-sede-electronica/aviso-seguridad.html",   # "Aviso de seguridad"
          words=_rx(r"agencia tributaria", r"\baeat\b"), brands=("agenciatributaria",)),
    Payee(id="it_adm", kind=C, country="IT", names={"en": "Italian Customs Agency", "it": "Agenzia delle Dogane"}, domains=("adm.gov.it",),
          site_url="https://www.adm.gov.it/", check_url="https://www.adm.gov.it/", words=_rx(r"agenzia (?:delle )?dogane", r"\badm\.gov")),
    Payee(id="ie_revenue", kind=C, country="IE", names={"en": "Revenue"}, domains=("revenue.ie",),
          site_url="https://www.revenue.ie/en/customs/individuals/index.aspx",          # "Customs for individuals"
          check_url="https://www.revenue.ie/en/customs/individuals/index.aspx",
          words=_rx(r"irish revenue", r"\brevenue\.ie\b"), generic=("revenue",)),
    Payee(id="nl_douane", kind=C, country="NL", names={"en": "Dutch Customs", "nl": "Douane"}, domains=("douane.nl",),
          # "Extra kosten bij online bestellingen": PostNL's own page about import costs sends people here.
          site_url="https://www.douane.nl/onderwerpen/online-shoppen-en-pakketpost/shoppen-bij-een-buitenlandse-webwinkel/extra-kosten-bij-bestellen/",
          check_url="https://www.douane.nl/onderwerpen/online-shoppen-en-pakketpost/shoppen-bij-een-buitenlandse-webwinkel/extra-kosten-bij-bestellen/",
          words=_rx(r"\bdouane\.nl\b"), generic=("douane",)),
    Payee(id="be_finance", kind=C, country="BE", names={"en": "Belgian Customs", "fr": "Douanes et Accises", "nl": "Douane en Accijnzen"},
          domains=("belgium.be",),      # the federal government's own domain; customs is finances.belgium.be
          site_url="https://finances.belgium.be/fr/douanes_accises", check_url="https://finances.belgium.be/fr/douanes_accises",
          words=_rx(r"douanes et accises", r"douane en accijnzen", r"belgium\.be")),
    Payee(id="at_bmf", kind=C, country="AT", names={"en": "Austrian Ministry of Finance", "de": "Bundesministerium für Finanzen"}, domains=("bmf.gv.at",),
          site_url="https://www.bmf.gv.at/themen/zoll.html",                            # "Zoll"
          check_url="https://www.bmf.gv.at/public/informationen/aktuelle-warnungen-betrug.html",   # "BMF warnt vor Internet-Betrugsversuchen"
          words=_rx(r"\bbmf\.gv\b", r"bundesministerium für finanzen")),
    Payee(id="pt_at", kind=C, country="PT", names={"en": "Portuguese Tax Authority", "pt": "Autoridade Tributária"}, domains=("portaldasfinancas.gov.pt",),
          site_url="https://www.portaldasfinancas.gov.pt/", check_url="https://www.portaldasfinancas.gov.pt/",
          words=_rx(r"autoridade tribut[aá]ria", r"portal das finan[cç]as"), brands=("portaldasfinancas",)),
    Payee(id="pl_gov", kind=C, country="PL", names={"en": "Polish Ministry of Finance", "pl": "Ministerstwo Finansów"}, domains=("gov.pl",),
          site_url="https://www.gov.pl/web/finance", check_url="https://www.gov.pl/web/finance", words=_rx(r"\bgov\.pl\b", r"krajowa administracja skarbowa"), generic=("gov",)),
    Payee(id="se_tull", kind=C, country="SE", names={"en": "Swedish Customs", "sv": "Tullverket"}, domains=("tullverket.se",),
          site_url="https://www.tullverket.se/", check_url="https://www.tullverket.se/", words=_rx(r"tullverket"), brands=("tullverket",)),
)
BY_ID = {p.id: p for p in PAYEES}
COUNTRIES = sorted({p.country for p in PAYEES if p.country})

# Hosts the UPU lists for the post offices of its member countries (member-country pages, read 2026-12-09).
# ParcelHub has NOT checked these one by one, and a few are out of date. They are used for two things only:
# such a host is never called an imitation, and a link to it is described as "listed by the UPU".
# The first one is the ending ".post" itself: IANA names the UPU as its manager, and it gives names under it
# to postal services only ("ems.post").
UPU_HOSTS = frozenset("""
post
auspost.com.au afghanpost.gov.af correios.com.br canadapost.ca indiapost.gov.in posindonesia.co.id japanpost.jp usps.com
postashqiptare.al poste.dz correiosdeangola.ao correoargentino.com.ar haypost.am postaruba.com post.at azerpost.az
bahrainpost.gov.bh bdpost.gov.bd bps.gov.bb belpost.by bpost.be laposte.bj bhutanpost.bt correos.gob.bo botswanapost.post
post.gov.bn bgpost.bg laposte.bf poste.bi cambodiapost.com.kh campost.cm correios.cv correos.cl chinapost.com.cn 4-72.com.co
snpsf.com correos.go.cr laposte.ci posta.hr cypruspost.post cpost.cz postnord.dk inposdom.gob.do serviciopostal.gob.ec
egyptpost.org correos.gob.sv omniva.ee post.ee sptc.co.sz ethio.post postfiji.com.fj posti.fi laposte.fr gambiapost.gm
georgianpost.ge gpost.ge deutschepost.de ghanapost.com.gh elta.gr grenadapostal.com correosytelegrafos.civ.gob.gt
laposteguineenne.com guypost.gy postehaiti.gouv.ht laposte.gouv.ht honducor.gob.hn posta.hu postur.is posturinn.is post.ir
post.iq anpost.ie anpost.com israelpost.co.il poste.it jamaicapost.gov.jm jordanpost.com.jo kazpost.kz post.kz posta.co.ke
koreapost.go.kr epost.go.kr laopost.com.la pasts.lv libanpost.com post.li post.lt post.lu paositramalagasy.mg pos.com.my
maldivespost.com laposte.ml maltapost.com mauripost.mr mauritiuspost.mu correosdemexico.com.mx correosdemexico.gob.mx
posta.md lapostemonaco.mc mongolpost.mn postacg.me poste.ma myanmarpost.com.mm nampost.com.na postnl.nl nzpost.co.nz
nigerposte.net nipost.gov.ng posta.com.mk posten.no omanpost.om pakpost.gov.pk correospanama.gob.pa correoparaguayo.gov.py
serpost.com.pe phlpost.gov.ph poczta-polska.pl ctt.pt qatarpost.qa posta-romana.ro i-posita.rw post.kn stluciapostal.com
svgpost.gov.vc samoapost.ws poste.sm sp.com.sa splonline.com.sa laposte.sn posta.rs seychelles-post.com salpost.gov.sl
singpost.com posta.sk posta.si postoffice.co.za correos.es slpost.gov.lk libyapost.ly sudapost.sd surpost.com posten.se
postnord.se poste.ch post.ch posta.co.tz thailandpost.com laposte.tg tongapost.to ttpost.net poste.tn ptt.gov.tr post.tm
ugapost.co.ug ukrposhta.ua emiratespost.ae royalmail.com correo.com.uy uz.post vanuatupost.vu ipostel.gob.ve vietnampost.vn
post.ye zampost.com.zm zimpost.co.zw
""".split())
