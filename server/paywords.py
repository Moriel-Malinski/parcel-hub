"""The words a message uses to ask for money for a parcel, language by language (see payments.py).

For every language, nine lists of patterns:

  plain     asking in plain words: an order to pay, or something that waits for a payment
  unpaid    a payment that was not made ("if it is not paid within 48 hours"). It asks, even after an "if"
  named     naming a payment without asking for it ("customs fee"). In a text that also says "paid", a receipt
  nothing   saying that nothing is owed
  maybe     "you may have to pay customs": written about what might be. With one of these earlier in the sentence
            a `plain` asks for nothing, and so does a `named` with one anywhere in the sentence
  paid      saying that it was paid ...
  not_yet   ... unless one of these stands before it in the sentence: then the payment has not happened
  customs   tax and customs, named exactly: what a long text (an email) has to name where it asks
  owed      what the money can be for, loosely: enough in a short message

The app's own 15 languages are here, and three more that are only read (Dutch, Polish, Swedish).
English and Hebrew were tried on real wording. The other languages were written from how their post
offices and couriers phrase such notices, and tested on sample sentences only: a real message that is
misread is a bug worth reporting with its wording. In the languages where "not" comes after the verb
(Japanese, Korean, Turkish, Hindi, Chinese) the patterns themselves look ahead for it.

This module imports nothing of the server.
"""
import re

_HE = "א-ת"

WORDS: dict[str, dict[str, list[str]]] = {
    "en": {
        "plain": [
            r"(?<!apple )(?<!google )(?<!samsung )\bpay\b(?! attention| later|pal)",
            r"\bpayment (?:is |of .{0,40}? is )?(?:required|due|pending|needed|outstanding|overdue)\b",
            r"\boutstanding (?:customs|duty|duties|tax(?:es)?|fees?|charges?|balance|amount|payment)\b",
            r"\bamount (?:due|payable|owed)\b", r"\b(?:is|are) (?:now |still )?(?:payable|owed)\b",
            r"(?:\d|\b(?:fees?|charges?|duty|duties|tax(?:es)?|vat|customs|amount|balance|payment|ils|nis|usd|eur|gbp)) (?:is |are )?(?:now |still )?due\b(?! to\b)",
            r"\b(?:fees?|charges?|duty|duties|tax(?:es)?) (?:of .{0,25}? )?(?:is|are) (?:required|needed|payable|owed|outstanding)\b",
            r"\bmust be paid\b", r"\bneeds? to be paid\b",
            r"\b(?:awaiting|pending|requires?|required|waiting for) (?:your |the |a )?payment\b",
            r"\b(?:unless|until|once|after|upon) (?:the |your |full |this )?payment\b",
            r"\bsettle (?:the|your|this)\b", r"\bcomplete (?:the |your )?payment\b",
        ],
        "unpaid": [
            r"\bunpaid\b", r"\b(?:has|have|is|was|were) not (?:yet )?(?:been )?(?:paid|received|made|settled)\b", r"\bnot (?:yet )?paid\b",
            r"\b(?:not|n't|cannot|can't) be \w+ (?:without|until|unless)\b",
        ],
        "named": [
            r"\b(?:customs|import|duty|duties|tax|vat|handling|clearance|release|redelivery) (?:fees?|charges?|payment)\b",
            r"\bpayment of (?:the )?(?:charges?|fees?|duty|duties|tax(?:es)?|customs)\b",
        ],
        "nothing": [
            r"\bno (?:payment|charges?|fees?|duty|duties|tax(?:es)?|customs|amount)\b", r"\bno .{0,30}?(?:is|are) (?:due|required|payable|owed)\b",
            r"\bnothing (?:is |to |more to )?(?:due|owed|pay)\b", r"\bfree of charge\b", r"\bexempt\b", r"\bnot (?:required|needed|due)\b",
            r"\bno need to pay\b", r"\b(?:don't|do not|won't|will not) (?:need|have) to pay\b",
            r"\bpay (?:nothing|no (?:extra|more|additional))\b", r"\bnothing (?:extra |more |else )?to pay\b",
        ],
        "maybe": [
            r"\b(?:may|might|could|if|should|whether|responsible|applicable|sometimes|usually|typically|normally)\b", r"\bin case\b",
            r"\bhow (?:to|do|can)\b",
        ],
        "paid": [
            r"\bpayment (?:of .{0,40}? )?(?:was |has been |is )?(?:received|confirmed|successful|completed?|accepted|processed)\b",
            r"\b(?:has|have) been paid\b", r"\b(?:was|were) paid\b", r"\bpaid (?:successfully|in full)\b", r"\bsuccessfully paid\b",
            r"\bthank you for (?:your |the )?payment\b", r"\bpayment receipt\b", r"\breceipt (?:for|of) (?:your |the )?payment\b",
        ],
        "not_yet": [
            r"\b(?:not|no|never|unless|until|once|after|when|if|upon|before|without|pending|awaiting)\b", r"n't\b", r"\bas soon as\b",
        ],
        "customs": [r"customs", r"\bduty\b", r"\bduties\b", r"\bimport (?:tax(?:es)?|vat|fees?|charges?)\b", r"\bclearance\b"],
        "owed": [r"customs", r"\bduty\b", r"\bduties\b", r"\btax(?:es)?\b", r"\bvat\b", r"\bfees?\b", r"\bcharges?\b"],
    },
    "he": {
        "plain": [
            rf"(?<![{_HE}])לשלם(?![{_HE}])", r"נדרש(?:ת)? (?:ה)?תשלום", r"דרוש(?:ה)? (?:ה)?תשלום",
            r"ממתינ?(?:ה|ים|ות|ן)? ל(?:ה)?תשלום", r"חייב(?:ת|ים)? ב(?:תשלום|מס|מכס|מיסים|מסים|אגרה|עמלה)",
            r"לאשר (?:את )?(?:ה)?תשלום", r"לאישור (?:ה)?תשלום", r"להסדיר (?:את )?(?:ה)?(?:תשלום|חוב)", r"להסדרת (?:ה)?(?:תשלום|חוב)",
            r"(?:השלם|השלימו|להשלים|להשלמת|השלמת) (?:את )?(?:ה)?תשלום",
            r"(?:לאחר|אחרי|עם קבלת|בכפוף ל|כנגד) ?(?:ה|ל)?תשלום",
            r"(?<!אסמכתא )(?<!אסמכתה )(?<!קבלה )(?<!אישור )(?<!חשבונית )לתשלום"
            r"(?:$|\s*[:>»←]|\s+(?:לח[צץ]|הקל[קד]|הקש|היכנס|כנס|בקישור|בלינק|באתר|כאן|עכשיו|מיידי|מאובטח|מקוון|אונליין))",
        ],
        "unpaid": [
            rf"(?:לא|טרם) (?:י|ת)?שול(?:ם|מה|מו)(?![{_HE}])", r"אי[- ]?תשלום",
            rf"(?<![{_HE}])לא (?:[{_HE}]+ ){{1,4}}(?:ללא|בלי|עד) ?(?:ה|ל)?תשלום",
        ],
        "named": [r"לתשלום", r"תשלום (?:ה)?(?:מס|מיסים|מסים|מכס|מע[\"״']מ|עמלה|עמלות|עמלת|אגרה|אגרת|דמי)"],
        "nothing": [
            r"ללא (?:צורך ב)?(?:תשלום|עלות|חיוב|מכס)", r"בלי לשלם", r"אין צורך (?:לשלם|בתשלום)", r"אין (?:חובת |צורך ב)תשלום",
            r"לא נדרש(?:ת)? (?:ה)?תשלום", r"(?:לא|אינך|אינכם) (?:צריך|צריכה|נדרש|נדרשת|נדרשים|חייב|חייבת) לשלם", r"פטור(?:ה|ים)? מ",
        ],
        "maybe": [r"ייתכן|יתכן|עשוי|עלול|במידה|באחריות|לעיתים|בדרך כלל", rf"(?<![{_HE}])אם(?![{_HE}])"],
        "paid": [
            rf"(?<![{_HE}])שול(?:ם|מה|מו)(?![{_HE}])",
            rf"(?:ה)?תשלו(?:ם|מך|מכם)(?: .{{0,80}}?)? (?:התקבל|בוצע|אושר|נקלט|עבר בהצלחה)(?![{_HE}])",
            r"בוצע (?:ה)?תשלום", rf"(?<![{_HE}])אישור (?:ה)?(?:תשלום|עסקה)", r"תודה על (?:ה)?תשלום", r"קבלה (?:על|עבור) (?:ה)?תשלום",
        ],
        "not_yet": [
            rf"(?<![{_HE}])(?:לא|טרם|אם|עד|לאחר|אחרי|כאשר|ברגע|במידה|בטרם|לפני|ללא|בלי|אין|כדי)(?![{_HE}])", rf"(?<![{_HE}])(?:כש|לכש)[{_HE}]",
        ],
        "customs": [r"מכס", r"מי?סים", r"מס קני", r"מסי יבוא", r"מע[\"״']מ", r"עמיל", r"דמי (?:טיפול|שחרור|אחסנה)", r"אגרת"],
        "owed": [r"מכס", r"מי?סים", rf"(?<![{_HE}])מסי?(?![{_HE}])", r"מע[\"״']מ", r"עמיל", r"עמל(?:ה|ות|ת)", r"אגר(?:ה|ות|ת)",
                 r"דמי (?:טיפול|שחרור|אחסנה|משלוח)"],
    },
    "es": {
        "plain": [
            r"\bpagar\b", r"\bpague\b", r"\babon(?:ar|e)\b", r"\bpago (?:pendiente|requerido|necesario|obligatorio)\b", r"\bpendientes? de pago\b",
            r"\b(?:realice|realizar|efectúe|efectuar|completar|complete) (?:el|su) pago\b", r"\bse requiere (?:el |un )?pago\b",
            r"\ba la espera de(?:l)? pago\b", r"\bimporte (?:a pagar|pendiente|adeudado)\b", r"\ba pagar\b",
        ],
        "unpaid": [r"\bno (?:ha sido |se ha |fue |han sido )?(?:pagad[oa]s?|abonad[oa]s?)\b", r"\bimpag[oa]s?\b", r"\bsin pagar\b", r"\bfalta de pago\b"],
        "named": [
            r"\b(?:tasas?|impuestos?|aranceles?|derechos|gastos|cargos) (?:de |en )?(?:aduanas?|importación|gestión|despacho)\b",
            r"\bpago de (?:las |los )?(?:tasas|impuestos|aranceles|aduanas|derechos)\b",
        ],
        "nothing": [
            r"\bsin (?:coste|costo|cargo|pago|gastos)\b", r"\bno (?:tiene|hay|es necesario|necesita|debe) (?:que )?(?:pagar|abonar)\b",
            r"\bno (?:se )?requiere (?:ningún )?pago\b", r"\bexent[oa]s?\b", r"\bgratis\b", r"\bgratuit[oa]\b", r"\bnada que pagar\b",
            r"\bno (?:hay|tiene) (?:tasas|impuestos|cargos|aranceles)\b",
        ],
        "maybe": [r"\b(?:puede|podría|pueden|podrían|posible|posiblemente|quizás?|si)\b", r"\ben caso de\b", r"\bcómo pagar\b", r"\bresponsab\w+"],
        "paid": [
            r"\bpago (?:ha sido |se ha |fue )?(?:recibido|confirmado|realizado|completado|aceptado|efectuado)\b",
            r"\b(?:ha sido|fue|han sido|fueron) (?:pagad[oa]s?|abonad[oa]s?)\b", r"\bhemos recibido (?:su|tu|el) pago\b",
            r"\bgracias por (?:su|tu|el) pago\b", r"\bpagado correctamente\b", r"\b(?:recibo|justificante|comprobante) de(?:l)? pago\b",
        ],
        "not_yet": [r"\b(?:no|sin|hasta|cuando|tras|si|pendiente)\b", r"\buna vez\b", r"\bdespués de\b", r"\bantes de\b", r"\ba la espera\b"],
        "customs": [r"aduan", r"arancel", r"\bIVA\b", r"impuestos? de importación", r"\bdespacho\b"],
        "owed": [r"aduan", r"arancel", r"\bIVA\b", r"\btasas?\b", r"\bimpuestos?\b", r"\bcargos?\b", r"\bgastos\b", r"\bderechos\b"],
    },
    "pt": {
        "plain": [
            r"\bpagar\b", r"\bpague\b", r"\bpagamento (?:pendente|necessário|obrigatório|em falta|em atraso)\b", r"\baguarda(?:ndo)? (?:o )?pagamento\b",
            r"\b(?:efetue|efetuar|efectue|efectuar|realize|realizar|conclua|concluir) o pagamento\b",
            r"\bvalor (?:a pagar|em dívida|pendente)\b", r"\ba pagar\b", r"\bdesalfandeg(?:ue|ar)\b",
        ],
        "unpaid": [r"\bnão (?:foi |foram )?pag[oa]s?\b", r"\bpagamento não (?:efetuado|efectuado|realizado|recebido|confirmado)\b", r"\bpor pagar\b"],
        "named": [
            r"\b(?:taxas?|impostos?|tributos?|direitos|encargos) (?:aduaneir[oa]s?|alfandegári[oa]s?|de importação|de alfândega|de desalfandegamento|de despacho)\b",
            r"\bpagamento d[eo]s? (?:taxas?|impostos?|tributos?|direitos|despacho)\b", r"\bdespacho postal\b",
        ],
        "nothing": [
            r"\bsem (?:custos?|encargos|pagamento|taxas?)\b", r"\bnão (?:tem|há|é necessário|precisa) (?:de |que )?pagar\b", r"\bisent[oa]s?\b",
            r"\bgrátis\b", r"\bgratuit[oa]\b", r"\bnada a pagar\b",
        ],
        "maybe": [r"\b(?:pode|poderá|podem|poderão|possível|possivelmente|talvez|caso|se)\b", r"\bcomo pagar\b", r"\bresponsab\w+"],
        "paid": [
            r"\bpagamento (?:foi )?(?:recebido|confirmado|efetuado|efectuado|realizado|concluído|aprovado)\b", r"\b(?:foi|foram) pag[oa]s?\b",
            r"\brecebemos o (?:seu )?pagamento\b", r"\bobrigado pelo (?:seu )?pagamento\b", r"\bpago com sucesso\b",
            r"\b(?:comprovativo|comprovante|recibo) de pagamento\b",
        ],
        "not_yet": [r"\b(?:não|sem|até|quando|após|se|caso|pendente|aguarda(?:ndo)?)\b", r"\bassim que\b", r"\bdepois de\b", r"\bantes de\b"],
        "customs": [r"alf[aâ]ndeg", r"aduaneir", r"\bIVA\b", r"\bICMS\b", r"imposto de importação", r"tribut", r"desalfandeg", r"despacho postal"],
        "owed": [r"alf[aâ]ndeg", r"aduaneir", r"\bIVA\b", r"tribut", r"\btaxas?\b", r"\bimpostos?\b", r"\bencargos\b", r"despacho postal"],
    },
    "fr": {
        "plain": [
            r"\bpayer\b", r"\bpayez\b", r"\bréglez\b", r"\bà régler\b", r"\bà payer\b", r"\bacquitt(?:er|ez)\b",
            r"\bpaiement (?:requis|nécessaire|en attente|attendu|dû)\b", r"\ben attente de (?:votre |de )?(?:paiement|règlement)\b",
            r"\b(?:procéder au|effectuer le|effectuez le) (?:paiement|règlement)\b", r"\bmontant (?:dû|restant)\b",
            r"\b(?:est|sont|reste|restent) (?:dus?|dues?|exigibles?)\b",
        ],
        "unpaid": [r"\bimpay[ée]e?s?\b", r"\bn'(?:a|ont) pas été (?:pay|régl|acquitt)[ée]e?s?\b", r"\bnon (?:pay|régl|acquitt)[ée]e?s?\b", r"\bdéfaut de paiement\b"],
        "named": [
            r"\b(?:frais|droits|taxes?) (?:de |d')(?:douane|dédouanement|importation|gestion|dossier)\b", r"\bdroits et taxes\b",
            r"\bpaiement des (?:frais|droits|taxes)\b",
        ],
        "nothing": [
            r"\bsans frais\b", r"\baucun(?:e)? (?:frais|paiement|taxe|droit)\b", r"\brien à payer\b", r"\bgratuit(?:e|ement)?\b", r"\bexonér[ée]e?s?\b",
            r"\bpas (?:de frais|besoin de payer|à payer)\b",
        ],
        "maybe": [r"\b(?:peut|peuvent|pourrait|pourraient|éventuel\w*|si|susceptibles?)\b", r"\ben cas de\b", r"\bcomment payer\b", r"\bresponsab\w+", r"\bà la charge\b"],
        "paid": [
            r"\bpaiement (?:a bien été |a été |bien )?(?:reçu|confirmé|effectué|accepté|validé|enregistré)\b",
            r"\b(?:a|ont) (?:bien )?été (?:pay|régl|acquitt)[ée]e?s?\b", r"\bmerci (?:pour|de) votre paiement\b",
            r"\b(?:reçu|confirmation|justificatif) de paiement\b",
        ],
        "not_yet": [r"\b(?:ne|pas|sans|lorsque|quand|après|avant|si)\b", r"\bn'", r"\bjusqu'", r"\bdès que\b", r"\bune fois\b", r"\ben attente\b"],
        "customs": [r"douan", r"dédouan", r"\bTVA\b", r"droits et taxes", r"taxes? d'importation"],
        "owed": [r"douan", r"dédouan", r"\bTVA\b", r"\bfrais\b", r"\btaxes?\b", r"\bdroits\b"],
    },
    "de": {
        "plain": [
            r"\b(?:be)?zahlen\b", r"\bbegleichen\b", r"\bentrichten\b", r"\bZahlung (?:ist )?(?:erforderlich|ausstehend|offen|fällig|notwendig)\b",
            r"\b(?:ist|sind) (?:noch )?(?:fällig|offen|zu entrichten)\b", r"\bwartet auf (?:Ihre |die )?(?:Zahlung|Bezahlung)\b",
            r"\boffener Betrag\b", r"\bzahlbar\b", r"\bzur Zahlung\b",
        ],
        "unpaid": [r"\bunbezahlt\w*", r"\b(?:noch )?nicht (?:be)?zahlt\b", r"\bZahlung (?:ist |wurde )?(?:noch )?nicht (?:eingegangen|erfolgt)\b"],
        "named": [
            r"\b(?:Zoll|Einfuhr|Import)(?:gebühr(?:en)?|abgaben|kosten|steuern?)\b", r"\bEinfuhrumsatzsteuer\b", r"\bAuslagepauschale\b",
            r"\bZahlung der (?:Gebühr(?:en)?|Abgaben|Zollgebühren|Einfuhrabgaben)\b",
        ],
        "nothing": [
            r"\bkostenlos\b", r"\bkostenfrei\b", r"\bgebührenfrei\b", r"\bkeine (?:Gebühr(?:en)?|Kosten|Zahlung|Zollgebühren|Abgaben|Einfuhrabgaben)\b",
            r"\bnichts (?:zu )?(?:be)?zahlen\b", r"\bzollfrei\b", r"\bbefreit\b",
        ],
        "maybe": [r"\b(?:kann|können|könnte|könnten|möglicherweise|eventuell|gegebenenfalls|ggf|falls|wenn|sofern)\b", r"\bwie (?:Sie )?(?:be)?zahlen\b"],
        "paid": [
            r"\bZahlung (?:ist |wurde )?(?:eingegangen|erhalten|bestätigt|erfolgreich|abgeschlossen|erfolgt)\b",
            r"\b(?:wurde|wurden|ist|sind) (?:erfolgreich )?(?:be)?zahlt\b", r"\bvielen Dank für Ihre Zahlung\b", r"\bZahlungsbestätigung\b",
            r"\bZahlungseingang\b", r"\berfolgreich bezahlt\b",
        ],
        "not_yet": [r"\b(?:nicht|keine?n?|ohne|bis|sobald|nachdem|wenn|falls|bevor|ausstehend)\b"],
        "customs": [r"\bZoll", r"Einfuhr", r"\bEUSt\b", r"Verzollung"],
        "owed": [r"\bZoll", r"Einfuhr", r"\bGebühr(?:en)?\b", r"\bAbgaben\b", r"\bSteuern?\b", r"\bKosten\b", r"Auslagepauschale"],
    },
    "it": {
        "plain": [
            r"\bpagare\b", r"\bpaghi\b", r"\bsaldare\b", r"\bversare\b", r"\bpagamento (?:richiesto|necessario|in sospeso|in attesa|dovuto)\b",
            r"\bin attesa d(?:i|el) pagamento\b", r"\beffettu(?:a|are|i) il pagamento\b", r"\bimporto dovuto\b", r"\bda pagare\b",
        ],
        "unpaid": [r"\bnon (?:è stat[oa] |sono stat[ie] )?pagat[oaie]\b", r"\bmancato pagamento\b", r"\binsolut[oaie]\b"],
        "named": [
            r"\b(?:oneri|dazi|diritti|spese|tasse|costi) (?:doganali|di sdoganamento|di importazione|di dogana)\b",
            r"\bpagamento d(?:ei|egli|elle|i) (?:oneri|dazi|diritti|spese|tasse)\b",
        ],
        "nothing": [
            r"\bsenza (?:costi|spese|oneri|pagamento)\b", r"\bnessun (?:costo|pagamento|onere)\b", r"\b(?:nulla|niente) da pagare\b",
            r"\bgratuit[oa]\b", r"\besent[ei]\b", r"\bnon (?:deve|devi|è necessario|occorre) pagare\b",
        ],
        "maybe": [r"\b(?:può|possono|potrebbe|potrebbero|eventual\w+|se|qualora)\b", r"\bin caso di\b", r"\bcome pagare\b", r"\bresponsabil\w+", r"\ba carico\b"],
        "paid": [
            r"\bpagamento (?:è stato |è andato a buon fine|ricevuto|confermato|effettuato|completato|accettato|riuscito)",
            r"\b(?:è stat[oa]|sono stat[ie]) pagat[oaie]\b", r"\bgrazie per il (?:tuo |suo )?pagamento\b", r"\bricevuta di pagamento\b",
            r"\bpagato con successo\b",
        ],
        "not_yet": [r"\b(?:non|senza|fino|finché|quando|appena|dopo|prima|se|qualora)\b", r"\buna volta\b", r"\bin attesa\b"],
        "customs": [r"dogan", r"sdogan", r"\bIVA\b", r"\bdaz[io]\b"],
        "owed": [r"dogan", r"sdogan", r"\bIVA\b", r"\bdaz[io]\b", r"\boneri\b", r"\btasse\b", r"\bspese\b", r"\bdiritti\b"],
    },
    "tr": {
        "plain": [
            r"\böde(?:yin|yiniz)\b", r"\bödeme(?:niz|nizi|si|yi)? (?:gerek\w*|bekle\w*|yapılmalı\w*|yap(?:ın|ınız|manız)\w*)",
            r"\bödenmesi gerek\w*", r"\bödenecek tutar\b", r"\bborcunuz\b",
        ],
        "unpaid": [r"\bödenmedi\w*", r"\bödenmemiş\w*", r"\bödenmemesi\w*", r"\bödeme yapılma(?:dı|mış|zsa)\w*"],
        "named": [r"\bgümrük (?:vergisi|ücreti|masrafı|bedeli|harcı|ödemesi)\b", r"\b(?:vergi|ücret|masraf) ödemesi\b"],
        "nothing": [r"\bücretsiz\b", r"\bödeme (?:gerekmez|gerekmiyor)\b", r"\bherhangi bir (?:ücret|ödeme) (?:yok|alınma)\w*", r"\bmuaf\w*"],
        "maybe": [r"\b(?:olabilir|gerekebilir|çıkabilir|durumunda|eğer|şayet)\b", r"\bnasıl öde\w*"],
        "paid": [
            r"\bödeme(?:niz)? (?:alındı|alınmıştır|onaylandı|onaylanmıştır|tamamlandı|tamamlanmıştır|başarılı|gerçekleşti)\w*",
            r"\bödendi\b", r"\bödenmiştir\b", r"\bödemeniz için teşekkür\w*", r"\bödeme makbuzu\b",
        ],
        "not_yet": [r"\b(?:henüz|kadar|sonra|önce|eğer)\b"],
        "customs": [r"gümrük", r"\bKDV\b", r"ithalat vergisi"],
        "owed": [r"gümrük", r"\bKDV\b", r"\bvergi\w*", r"\bücret\w*", r"\bmasraf\w*", r"\bharç\w*"],
    },
    "ru": {
        "plain": [
            r"\bоплат(?:ить|ите)\b", r"\b(?:за|у)платить\b", r"\b(?:внести|произвести) оплату\b", r"\bожидает(?:ся)? оплат[аыу]\b", r"\bк оплате\b",
            r"\b(?:требуется|необходима|нужна) (?:оплата|уплата)\b", r"\bсумма к (?:оплате|уплате)\b", r"\bподлежит (?:оплате|уплате)\b",
        ],
        "unpaid": [r"\bне ?оплач\w+", r"\bне (?:был[аои]? )?уплачен\w*", r"\bоплата не (?:поступила|получена|произведена)\b", r"\bзадолженност\w+"],
        "named": [r"\bтаможенн\w+ (?:пошлин\w+|плат[её]ж\w*|сбор\w*)", r"\bоплат[аыу] (?:таможенн\w+|пошлин\w+|сбор\w*)", r"\bввозн\w+ пошлин\w+"],
        "nothing": [r"\bбесплатн\w+", r"\bбез (?:оплаты|пошлин\w*|доплат\w*)\b", r"\bплатить не (?:нужно|требуется|надо)\b", r"\bне (?:облагается|требует оплаты)\b",
                    r"\bбеспошлинн\w+", r"\bоплата не требуется\b"],
        "maybe": [r"\b(?:может|могут|возможно|возможна|возможны|если)\b", r"\bв случае\b", r"\bкак оплатить\b"],
        "paid": [
            r"\bоплата (?:получена|поступила|прошла|подтверждена|принята|произведена|успешн\w+)", r"\b(?:успешно )?оплачен[аоы]?\b",
            r"\bуплачен[аоы]?\b", r"\bспасибо за оплату\b", r"\bплат[её]ж (?:получен|принят|подтвержд[её]н|провед[её]н|выполнен|успешн\w+)",
            r"\bчек об оплате\b",
        ],
        "not_yet": [r"\b(?:не|без|до|пока|когда|после|перед|если|ожидает(?:ся)?)\b", r"\bкак только\b"],
        "customs": [r"таможен", r"пошлин", r"\bНДС\b", r"растаможк"],
        "owed": [r"таможен", r"пошлин", r"\bНДС\b", r"\bсбор\w*", r"\bналог\w*"],
    },
    "uk": {
        "plain": [
            r"\b(?:с|о)плат(?:ити|іть)\b", r"\bзаплатити\b", r"\b(?:внести|здійснити) (?:оплату|сплату)\b",
            r"\bочіку(?:є|ється) (?:на )?(?:оплат[иу]|сплат[иу])\b", r"\bдо сплати\b",
            r"\b(?:потрібна|необхідна) (?:оплата|сплата)\b", r"\bсума до (?:сплати|оплати)\b", r"\bпідлягає (?:сплаті|оплаті)\b",
        ],
        "unpaid": [r"\bне ?(?:сплачен|оплачен)\w*", r"\bне було (?:сплачено|оплачено)\b", r"\bоплата не (?:надійшла|отримана)\b", r"\bзаборгован\w+"],
        "named": [r"\bмитн\w+ (?:плат[еі]ж\w*|збор\w*|збір)", r"\b(?:с|о)плат[аиу] (?:мита|митних|податк\w+|збор\w+)", r"\bввізн\w+ мит[оа]\b"],
        "nothing": [r"\bбезкоштовн\w+", r"\bбез (?:оплати|сплати|мита)\b", r"\bплатити не (?:потрібно|треба)\b", r"\bне обкладається\b", r"\bоплата не потрібна\b"],
        "maybe": [r"\b(?:може|можуть|можливо|можлива|якщо)\b", r"\b[ув] разі\b", r"\bяк (?:сплатити|оплатити)\b"],
        "paid": [
            r"\b(?:оплат[ау]|сплат[ау]) (?:отримано|надійшла|пройшла|підтверджено|прийнято|успішн\w+)", r"\b(?:успішно )?(?:сплачен[оаі]?|оплачен[оаі]?)\b",
            r"\bдякуємо за (?:оплату|сплату)\b", r"\bплатіж (?:отримано|прийнято|підтверджено|успішн\w+)", r"\bквитанці\w+ про (?:оплату|сплату)\b",
        ],
        "not_yet": [r"\b(?:не|без|до|поки|коли|щойно|після|перед|якщо|очіку(?:є|ється))\b", r"\bяк тільки\b"],
        "customs": [r"митн", r"\bмит[оа]\b", r"\bПДВ\b", r"розмитн"],
        "owed": [r"митн", r"\bмит[оа]\b", r"\bПДВ\b", r"\bзбор\w*", r"\bзбір\b", r"\bподат\w+"],
    },
    "ar": {
        "plain": [
            r"(?:يجب|يرجى|الرجاء|يلزم|ينبغي)\s+(?:عليك\s+|عليكم\s+)?(?:دفع|سداد|تسديد)", r"(?:ادفع|سدد|قم بالدفع|قم بسداد|قم بدفع)",
            r"(?:بانتظار|في انتظار) (?:الدفع|السداد)", r"(?:الدفع|السداد) مطلوب", r"المبلغ المستحق", r"مستحق(?:ة)? (?:الدفع|السداد)",
            r"ل(?:دفع|سداد) (?:ال)?رسوم",
        ],
        "unpaid": [r"لم (?:يتم|يُ?دفع|تُ?دفع|تسدد|يسدد)", r"غير (?:مدفوع|مسدد)(?:ة)?", r"عدم (?:الدفع|السداد)"],
        "named": [
            r"(?:ال)?رسوم (?:ال)?(?:جمركية|جمارك|استيراد|تخليص)", r"(?:ال)?ضريبة (?:ال)?(?:جمركية|القيمة المضافة|استيراد)",
            r"(?:دفع|سداد|تسديد) (?:ال)?(?:رسوم|ضريبة|ضرائب|جمارك)",
        ],
        "nothing": [r"(?:بدون|بلا|دون) (?:رسوم|دفع|تكلفة|مقابل)", r"مجان(?:ا|اً|ي|ية)", r"لا (?:يوجد|توجد|يلزم|يتطلب|حاجة) (?:ل)?(?:رسوم|دفع|الدفع|سداد)", r"معف(?:ى|اة|ي)"],
        "maybe": [r"(?:قد|ربما|يمكن أن|في حال|في حالة|إذا|اذا)(?=\s)", r"كيفية (?:الدفع|السداد)"],
        "paid": [
            r"تم (?:استلام |تأكيد |قبول )?(?:الدفع|السداد|دفع المبلغ|سداد المبلغ)", r"(?:عملية )?الدفع (?:ناجحة|تمت|مكتملة)",
            r"شكر(?:ا|اً) (?:لك |لكم )?(?:على|ل)(?:دفعك|الدفع|سدادك)", r"إيصال (?:الدفع|السداد)",
        ],
        "not_yet": [r"(?:لم|لا|لن|بدون|حتى|عند|عندما|بعد|قبل|إذا|اذا|في حال|بانتظار|في انتظار|ريثما)(?=\s)"],
        "customs": [r"جمرك", r"جمارك", r"القيمة المضافة", r"تخليص"],
        "owed": [r"جمرك", r"جمارك", r"القيمة المضافة", r"رسوم", r"ضريب", r"ضرائب"],
    },
    "hi": {
        "plain": [
            r"भुगतान (?:करें|कीजिए|करना होगा|आवश्यक|लंबित|बकाया)", r"(?:चुकाएं|चुकाना होगा|जमा करें)", r"भुगतान की प्रतीक्षा",
            r"देय (?:राशि|है)", r"बकाया (?:राशि|है)",
        ],
        "unpaid": [r"भुगतान नहीं (?:हुआ|किया|मिला)", r"अदा नहीं"],
        "named": [r"(?:सीमा|कस्टम) शुल्क", r"आयात शुल्क", r"शुल्क का भुगतान", r"कस्टम ड्यूटी"],
        "nothing": [r"निःशुल्क|नि:शुल्क|मुफ़्त|मुफ्त", r"कोई (?:शुल्क|भुगतान) नहीं", r"भुगतान की (?:आवश्यकता|ज़रूरत|जरूरत) नहीं"],
        "maybe": [r"सकता है|सकती है|सकते हैं|यदि|अगर|संभव"],
        "paid": [r"भुगतान (?:प्राप्त|सफल|पूरा|हो गया|कर दिया गया|की पुष्टि)(?! नहीं)", r"भुगतान के लिए धन्यवाद", r"भुगतान रसीद"],
        "not_yet": [r"बिना|जब तक|के बाद|से पहले|यदि|अगर"],
        "customs": [r"सीमा शुल्क", r"कस्टम", r"आयात शुल्क", r"जीएसटी", r"\bGST\b"],
        "owed": [r"सीमा शुल्क", r"कस्टम", r"आयात शुल्क", r"जीएसटी", r"शुल्क", r"टैक्स"],
    },
    "zh": {
        "plain": [
            r"(?:请|請|需要?|须|須|应|應|必须|必須)(?:您)?(?:尽快|儘快|及时|及時)?(?:支付|缴纳|繳納|缴付|繳付|付款|缴费|繳費|补缴|補繳)",
            r"(?:待|等待|尚待)(?:支付|缴纳|繳納|付款|缴费|繳費|缴税|繳稅)", r"(?:应付|應付|应缴|應繳|待缴|待繳)(?:金额|金額|税款|稅款|费用|費用)",
        ],
        "unpaid": [r"(?:未|尚未|没有|沒有)(?:支付|缴纳|繳納|付款|缴费|繳費|缴清|繳清)", r"欠(?:费|費|税|稅|款)"],
        "named": [r"(?:支付|缴纳|繳納)(?:关税|關稅|税款|稅款|税费|稅費)", r"(?:关税|關稅|进口税|進口稅|清关费|清關費|报关费|報關費)(?:\d|为|為|共|:|：)"],
        "nothing": [r"(?:免费|免費|免税|免稅)", r"(?:无需|無需|不需要?|不用|无须|無須)(?:支付|缴纳|繳納|付款|缴费|繳費|付费|付費)", r"(?:没有|沒有|无|無)(?:任何)?(?:费用|費用|税款|稅款)"],
        "maybe": [r"可能|或许|或許|如果|如有|如需", r"如何(?:支付|缴纳|繳納|付款)"],
        "paid": [
            r"(?:已|已经|已經)(?:成功)?(?:支付|缴纳|繳納|付款|缴费|繳費|缴清|繳清)", r"(?:已|已经|已經)收到(?:您的)?(?:付款|款项|款項)",
            r"(?:支付|付款|缴费|繳費)(?:成功|完成|已确认|已確認)(?!后|後|之后|之後)", r"(?:感谢|感謝|谢谢|謝謝)(?:您的)?(?:支付|付款)", r"(?:付款|支付)(?:凭证|憑證|收据|收據)",
        ],
        "not_yet": [r"未|尚未|没有|沒有|如果"],
        "customs": [r"海关|海關|关税|關稅|清关|清關|进口税|進口稅|报关|報關|税款|稅款"],
        "owed": [r"海关|海關|关税|關稅|清关|清關|进口税|進口稅|报关|報關|税款|稅款|费用|費用|税费|稅費|手续费|手續費"],
    },
    "ja": {
        "plain": [
            r"(?:お支払い|支払い|お支払|納付|ご入金)(?:を|の)?(?:お願い|ください|下さい|が必要|いただく必要)", r"(?:支払|納付)(?:って|して)(?:ください|下さい)",
            r"(?:お支払い|支払い|納付)(?:待ち|をお待ち)", r"(?:お支払い|支払い)が必要", r"ご請求(?:金額|額)",
        ],
        "unpaid": [r"未払い|未納|未入金", r"支払われていません", r"お支払いが(?:確認できません|完了していません|済んでいません)"],
        "named": [r"(?:関税|輸入税|消費税|通関料|通関手数料|立替納税手数料)(?:が|は|の|を|\d|:|：)"],
        "nothing": [r"無料", r"(?:お支払い|支払い|料金|手数料|関税)は(?:不要|かかりません|必要ありません)", r"免税|非課税"],
        "maybe": [r"場合があります|可能性があります|ことがあります|かもしれません", r"(?:お)?支払い?方法"],
        "paid": [
            r"(?:お支払い|支払い|ご入金|納付)(?:が|を|は)?(?:完了|確認|受領)(?:しました|いたしました|済み|されました)(?!ら)", r"支払い?済み?|納付済み?|入金済み?",
            r"お支払い(?:いただき)?ありがとうございま", r"領収(?:書|証)",
        ],
        "not_yet": [r"未"],
        "customs": [r"関税|税関|通関|輸入税|消費税"],
        "owed": [r"関税|税関|通関|輸入税|消費税|手数料|料金|税金"],
    },
    "ko": {
        "plain": [
            r"(?:결제|납부|지불|입금)(?:해|하여)?\s?(?:주세요|주십시오|주시기 바랍니다|하세요|하십시오|바랍니다|하셔야)", r"(?:결제|납부)(?:가|이)?\s?(?:필요|대기|요청|예정)",
            r"납부할 (?:금액|세금|관세)", r"(?:관세|세금|수수료)(?:를|을)?\s?(?:납부|결제)(?:해|하)",
        ],
        "unpaid": [r"미납|미결제|미입금", r"(?:납부|결제|입금)(?:가|이)?\s?(?:완료)?되지 않"],
        "named": [r"(?:관세|부가세|부가가치세|통관 ?수수료|통관비|수입세)(?:가|는|이|를|을|\s?\d|:)"],
        "nothing": [r"무료", r"면세", r"(?:결제|납부|요금|수수료|관세)(?:는|가|이|할)?\s?(?:필요 ?없|없습니다|불필요)", r"부과되지 않"],
        "maybe": [r"수 있습니다|수도 있|경우|가능성", r"(?:결제|납부) ?방법"],
        "paid": [
            r"(?:결제|납부|입금)(?:가|이)?\s?(?:완료|확인|승인)(?:되었습니다|됐습니다|되었|됨|$|[.!])", r"(?:결제|납부)해 주셔서 감사", r"영수증",
        ],
        "not_yet": [r"미납|전에|까지"],
        "customs": [r"관세|세관|통관|부가세|수입세"],
        "owed": [r"관세|세관|통관|부가세|수입세|수수료|세금|요금"],
    },
    # Dutch, Polish and Swedish are read too, though the app itself is not in them: PostNL, Poczta Polska and
    # PostNord are on the list of payees, and their notices come in these languages.
    "nl": {
        "plain": [
            r"\bbetalen\b", r"\bbetaal\b", r"\bvoldoen\b", r"\bbetaling (?:is )?(?:vereist|nodig|openstaand)\b",
            r"\bwacht op (?:uw |je |de )?betaling\b", r"\bopenstaande? bedrag\b", r"\bverschuldigd\b",
        ],
        "unpaid": [r"\bonbetaald\w*", r"\b(?:nog )?niet (?:op tijd |binnen .{0,20}? )?betaal[dt]\b", r"\bbetaling (?:is )?(?:nog )?niet ontvangen\b"],
        "named": [
            r"\b(?:invoer|inklarings|douane|import)(?:kosten|rechten|heffing(?:en)?)\b",
            r"\bbetaling van (?:de )?(?:kosten|invoerrechten|douanekosten|inklaringskosten)\b",
        ],
        "nothing": [
            r"\bgratis\b", r"\bkosteloos\b", r"\bgeen (?:extra )?(?:kosten|betaling|invoerrechten|douanekosten|inklaringskosten|heffingen)\b",
            r"\bniets (?:te )?betalen\b", r"\bvrijgesteld\b",
        ],
        "maybe": [r"\b(?:kan|kunnen|kunt|mogelijk|eventueel|indien|soms|meestal)\b", r"\bals (?:u|je|het|de|er)\b", r"\bhoe (?:u |je )?(?:kunt |kan )?betalen\b"],
        "paid": [
            r"\bbetaling (?:is |werd )?(?:ontvangen|bevestigd|gelukt|voltooid|verwerkt)\b", r"\b(?:is|zijn|werd|werden) (?:succesvol )?betaald\b",
            r"\bbedankt voor (?:uw |je )?betaling\b", r"\bbetalingsbevestiging\b", r"\bsuccesvol betaald\b",
        ],
        "not_yet": [r"\b(?:niet|geen|zonder|totdat|tot|zodra|nadat|als|indien|voordat|wanneer)\b"],
        "customs": [r"douane", r"\binvoer", r"inklaring", r"\bbtw\b"],
        "owed": [r"douane", r"\binvoer", r"inklaring", r"\bkosten\b", r"\bheffing(?:en)?\b", r"\bbtw\b", r"\btoeslag\b"],
    },
    "pl": {
        "plain": [
            r"\b(?:za|o|do)płać\b", r"\b(?:za|o|do)płacić\b", r"\bdo zapłaty\b", r"\buiścić\b", r"\buregul(?:uj|ować)\b",
            r"\bwymagana (?:jest )?(?:opłata|płatność|dopłata)\b", r"\bpłatność (?:jest )?wymagana\b",
            r"\boczekuje na (?:płatność|opłatę|zapłatę|dopłatę)\b", r"\bkwota do zapłaty\b",
        ],
        "unpaid": [
            r"\bnieopłacon\w*", r"\bniezapłacon\w*", r"\bnie (?:została |zostało |został |zostały )?(?:opłacon\w*|zapłacon\w*|uregulowan\w*)",
            r"\bbrak (?:wpłaty|płatności)\b",
        ],
        "named": [r"\b(?:opłat[ayę]|należności) celn\w+", r"\bnależności celno-podatkow\w+", r"\bopłat[ayę] (?:manipulacyjn\w+|dodatkow\w+|za )", r"\bdopłat[ayę]\b"],
        "nothing": [
            r"\bbezpłatn\w*", r"\bdarmow\w*", r"\bbez (?:dodatkowych |żadnych )?(?:opłat|kosztów|cła)\b", r"\bbrak opłat\b", r"\bnic do zapłaty\b",
            r"\bzwolnion\w*", r"\bnie (?:trzeba|musisz|wymaga) (?:nic )?(?:płacić|dopłacać|opłat)\b",
        ],
        "maybe": [r"\b(?:może|mogą|możliwe|ewentualn\w+|jeśli|jeżeli|czasami|zwykle)\b", r"\bjak (?:zapłacić|opłacić)\b"],
        "paid": [
            r"\bpłatność (?:została |jest )?(?:otrzymana|zaksięgowana|potwierdzona|zrealizowana|przyjęta)\b",
            r"\b(?:została|zostało|został|zostały) (?:pomyślnie )?(?:opłacon\w*|zapłacon\w*)", r"\bdziękujemy za (?:płatność|wpłatę|opłatę)\b",
            r"\bpotwierdzenie (?:płatności|wpłaty|zapłaty)\b", r"\bopłacono\b", r"\bzapłacono\b",
        ],
        "not_yet": [r"\b(?:nie|bez|dopóki|aż|gdy|jeśli|jeżeli|po|przed|brak)\b"],
        "customs": [r"\bcł[oaem]\b", r"celn", r"\bVAT\b", r"odpraw"],
        "owed": [r"\bcł[oaem]\b", r"celn", r"opłat", r"podat", r"\bVAT\b", r"należnoś", r"koszt"],
    },
    "sv": {
        "plain": [
            r"\bbetala\b", r"\bbetalas\b", r"\bbetalning (?:krävs|behövs|väntar)\b", r"\bväntar på (?:din |er )?betalning\b",
            r"\batt betala\b", r"\bförfall(?:er|it|na|en)\b",
        ],
        "unpaid": [r"\bobetal(?:d|da|t)\b", r"\b(?:har )?inte (?:blivit )?betal(?:d|t|ats)\b", r"\bbetalningen har inte (?:mottagits|kommit in)\b"],
        "named": [r"\b(?:tull|import|införsel)(?:avgift(?:er|en)?|kostnad(?:er)?|moms)\b", r"\bhanteringsavgift\w*", r"\bavgift för\b"],
        "nothing": [
            r"\bgratis\b", r"\bkostnadsfri\w*", r"\bavgiftsfri\w*", r"\b(?:ingen|inga|inget) (?:extra )?(?:avgift(?:er)?|kostnad(?:er)?|betalning|tull|tullavgift(?:er)?)\b",
            r"\binget att betala\b", r"\btullfri\w*", r"\bbefriad\w*",
        ],
        "maybe": [r"\b(?:kan|kanske|eventuell\w*|ifall|ibland|vanligtvis)\b", r"\bom (?:du|ni|den|det|varan|värdet)\b", r"\bhur (?:du |man )?betalar\b"],
        "paid": [
            r"\bbetalning(?:en)? (?:har |är )?(?:mottagits|mottagen|bekräftad|bekräftats|genomförd|genomförts|registrerad|registrerats)\b",
            r"\b(?:har|är) (?:nu )?betal(?:d|t|ats)\b", r"\btack för (?:din |er )?betalning\b", r"\bbetalningsbekräftelse\b",
        ],
        "not_yet": [r"\b(?:inte|ej|ingen|inga|utan|tills|förrän|när|om|innan|efter)\b"],
        "customs": [r"\btull", r"\bmoms\b", r"införsel", r"förtull"],
        "owed": [r"\btull", r"\bmoms\b", r"avgift", r"kostnad", r"\bskatt"],
    },
}

LANGS = tuple(WORDS)

# ---------- which language a message is in ----------

_SCRIPTS = (
    ("ko", re.compile(r"[가-힣]")), ("ja", re.compile(r"[ぁ-んァ-ヶ]")), ("zh", re.compile(r"[一-鿿]")),
    ("he", re.compile(r"[א-ת]")), ("ar", re.compile(r"[ء-ي]")), ("hi", re.compile(r"[ऀ-ॿ]")),
)
_CYRILLIC = re.compile(r"[а-яёіїєґ]", re.I)
_UKRAINIAN = re.compile(r"[іїєґ]", re.I)
_UK_WORDS = re.compile(r"\b(?:буде|та|що|або|від|посилк[аиу]|сплат\w*|мит[оа]|відправлення|ваш[аеу]|дякуємо|завтра без)\b")
_RU_WORDS = re.compile(r"\b(?:будет|что|или|от|посылк[аиу]|пошлин\w*|отправление|спасибо|требуется)\b")
# Small words that tell the languages written in Latin letters apart, and the words a short notice about a
# parcel and money is made of ("debe pagar ... de aduana" has none of the small ones).
_LATIN = {
    "es": ("el los las del que su para por con una está ha sido paquete envío usted sus al se le aduanas tu "
           "debe pagar pago pague aduana tasas impuestos importe entrega aquí retenido pendiente").split(),
    "pt": ("os as do da que seu sua para com uma está foi encomenda você não ao em pelo pela dos das sem na no ter "
           "pagar pagamento pague taxas alfândega aguarda aguardando tributos objeto entrega aqui").split(),
    "fr": ("le les des du que votre pour avec une est colis vous été au sur pas ce cette vos "
           "payer payez paiement douane frais droits régler livraison ici attente").split(),
    "it": ("il lo gli della che suo sua per con una è stato pacco spedizione di del al tuo tua sono "
           "pagare paga pagamento dogana doganali oneri dazi consegna qui attesa").split(),
    "de": ("der die das den dem und ist für mit eine ein ihr ihre sendung paket wurde nicht zu sie auf bitte "
           "zahlen zahlung zoll zollgebühren gebühren einfuhrabgaben fällig zustellung hier").split(),
    "tr": "ve bir için ile bu gönderi gönderiniz kargo ödeme gümrük tarafından olarak lütfen sizin vergisi teslim".split(),
    "nl": ("het een uw je van voor niet wordt pakket bezorgd zijn naar moet nog er "
           "betalen betaal betaling inklaringskosten invoerrechten bedrag bedankt").split(),
    "pl": ("twoja twój paczka przesyłka została zostanie jest nie się oraz jutro przy "
           "zapłać opłata opłaty opłatę cło celnych płatność dziękujemy zapłaty może").split(),
    "sv": ("och att det är på för din ditt inte har av till med behöver levereras "
           "betala betalning betalningen avgift tull moms tack").split(),
    "en": ("the your is has been for with parcel package to of and are was will you this "
           "pay payment customs fee fees due delivery here held").split(),
}
_LATIN = {lang: frozenset(words) for lang, words in _LATIN.items()}
_MARKS = (("tr", re.compile(r"[ğşıİ]")), ("de", re.compile(r"ß")), ("es", re.compile(r"[ñ¿¡]")), ("pt", re.compile(r"[ãõ]")),
          ("pl", re.compile(r"[ąćęłńśźż]", re.I)), ("sv", re.compile(r"å", re.I)))


def lang_of(text: str | None) -> str:
    """The language a message is written in, as one of LANGS: by its letters, then by its small words. "en" when unsure."""
    text = text or ""
    for lang, letters in _SCRIPTS:
        if letters.search(text):
            return lang
    if _CYRILLIC.search(text):
        low = text.lower()
        return "uk" if _UKRAINIAN.search(text) or len(_UK_WORDS.findall(low)) > len(_RU_WORDS.findall(low)) else "ru"
    words = re.findall(r"[^\W\d_]+", text.lower())
    score = {lang: sum(w in small for w in words) for lang, small in _LATIN.items()}
    for lang, letters in _MARKS:
        if letters.search(text):
            score[lang] += 2
    best = max(score, key=lambda lang: (score[lang], lang == "en"))
    return best if score[best] >= 2 else "en"
