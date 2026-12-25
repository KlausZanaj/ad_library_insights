"""Break ad copy into hook, promise, proof and call to action.

Rule-based and deterministic (no model call): position in the text, punctuation,
digits and symbols carry most of the signal and work in any language; a small
multilingual phrase list (``data/lexicon.json``) refines the labels. The output is
a starting structure for a human or an LLM to refine, not a semantic judgement.
"""
from __future__ import annotations

import json
import re
import unicodedata
import statistics
from collections import Counter
from functools import lru_cache
from importlib import resources

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_LEADING_DECORATION = re.compile(r"^[^\w¿¡\"'(\[]+", re.UNICODE)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿]")
_POINTER = re.compile("[\U0001F449\U0001F447➡⬇\U0001F517]")
_URL = re.compile(r"https?://\S+|\bwww\.\S+", re.IGNORECASE)
_CURRENCY = re.compile(r"[€$£]\s?\d|\d\s?(?:[€$£]|eur\b|usd\b|gbp\b)", re.IGNORECASE)
_PERCENT = re.compile(r"\d\s?%")
_AMOUNT = r"(?:[€$£]\s?\d[\d.,]*|\d[\d.,]*\s?(?:[€$£]|(?:euro?s?|usd|gbp)\b)|\d{1,2}p(?= (?:a|per|each)\b))"
_ANY_AMOUNT = re.compile(rf"[-−–]?\s?{_AMOUNT}", re.I)
# What an amount is, told by the words that touch it. Not the whole sentence: "€24.90, free
# delivery" is a price, "free delivery from €24.90" is not.
_SURE_PRICE = re.compile(                    # right before the amount: this is what it costs
    r"(?:\b(?:a|per|con|da) sol[ioae]|\bsol[oi]|\bsoltanto|\bprezz\w+(?: \w+){0,2}|\bcosta(?: solo)?|\bpaghi|\binvece di|\banzich[eé]|"
    r"\b(?:only|just|priced? (?:at|from)|costs|instead of)|"
    r"\b(?:por s[oó]lo|cuesta|en lugar de)|\b(?:seulement|co[uû]te|au lieu de)|\b(?:nur|kostet|statt))\s*:?\s*$", re.I)
_PRICE_AFTER = re.compile(                   # right after it
    r"^\s?(?:/|al (?:mese|giorno|kg|litro|pezzo)|alla settimana|all'or[ao]|a (?:persona|notte|testa|settimana|bottiglia|confezione|pezzo|coppia|prodotto)|"
    r"l'un[oa]\b|cad\b|per (?:person|month|week|night|year)|a (?:month|week|year)\b|al mes|por (?:persona|noche)|par (?:mois|personne)|"
    r"pro (?:monat|person)|\(?(?:invece di|anzich[eé]|instead of|au lieu de|en lugar de|statt)\b)", re.I)
_NOT_A_SALE = re.compile(                    # job ads, charity, lending, investing, contests: no amount is a price
    r"\b(?:stiamo assumendo|assumiamo|cercasi|cerchiamo (?:personale|collabor\w+|commess\w+|autist\w+|camerier\w+)|candidat\w+|retribuzione|assunzion\w+|diventa consulente|"
    r"we're hiring|we are hiring|now hiring|per hour plus|salary|recrut\w+|wir suchen|bewirb\w*|contratamos|buscamos personal|"
    r"dona(?: ora| subito)?(?=\W*$|\W+\d| (?:ora|subito|il tuo))|donazion[ei]|5 ?x ?1000|il tuo contributo|sostieni la|raccolta fondi|"
    r"donations? (?:are|is|go|keep|will)|every donation|donate (?:now|today|here)|fundrais\w+|faites un don|vous aidez|dona(?:tivo|ción)|jetzt spenden|spenden sie|(?:ihre|deine) spende|"
    r"prestit[oi] (?:personal\w+|fino|da)|finanziament[oi] (?:fino|da|personal\w+|per)|business loans?|loans? (?:from|up to|of)|pr[eê]ts? \w+ jusqu|pr[eé]stamos?|kredit\w* (?:ab|bis)|"
    r"capitale (?:è )?soggetto|capital at risk|(?:photo|foto) contest|concorso a premi)", re.I)
_NEVER_PRICE = re.compile(                   # these rule the amount even from further away
    r"\b(?:(?:spedizion|(?<!pronta )consegn|livraison|env[ií]o|versand|lieferung|shipping|delivery|stipendi|(?<!mezza )(?<!completa )pension|finanziament|prestit|donazion|donat|loan|salar)\w*|"
    r"could save|entrambi|cuesta caro|ral|mutu[oi]|don[ai](?:re)?|non pag\w+|tassa di soggiorno|waive|gift cards?|carta regalo|si buttano|spreca\w*|wastes?|sorteamos|sorteggiamo|in palio|regala|in media|on average|average of|average|salary|grants?|don|spende)\b[^,;:+]{0,45}$", re.I)
_RECEIVE = re.compile(                       # "you get €5"
    r"\b(?:ricev\w+|otten\w+|ottieni|get|receive|earn|claim|recib\w+|consigue|recevez|gagnez|erhalte\w*|sichere? dir)\s(?:(?:subito|altri|fino a|up to|hasta|jusqu'à|an?|an extra|un[ao]?|une)\s)?$|"
    r"\b(?:fino a|up to|hasta|jusqu'à|bis zu)\s?$", re.I)
_OTHER_BEFORE = re.compile(                  # up to three words before it: a discount, a gift, a threshold, a salary, a sum of a story
    r"(?:\b(?:scont\w*|risparmi\w*|regal\w*|omagg\w*|buon[oi]|coupon|voucher|cheque|prime|codice|bonus|cashback|credit[oi]?|rimbors\w*|valore|val[ei]|"
    r"minim[oa]\w*|almeno|altr[ie]|ulterior[ei]|ordin[ei]|spes[ae]|spend\w+|carrell[oi]|consegn\w+|spedizion\w+|superior[ei]|oltre|più de?i|da \d+ a|sopra|premi[o]?|montepremi|"
    r"vin(?:c\w+|t[oaie])|donat\w*|donazion\w+|raccol\w+|incass\w+|guadagn\w+|recuper\w+|troviamo|ral|stipendi\w*|pension[ei]|fattur\w+|"
    r"benvenuto|raggiungimento|pagat[oa]|pagav\w+|pagando\w*|spes[oi]|costat[oa]|costava\w*|"
    r"sav(?:e|ed|ings?)|discounts?|gifts?|vouchers?|minimum|at least|orders?|over|above|über|más de|plus de|more than|up to|shipping|delivery|win|won|prizes?|"
    r"refund\w*|donations?|raised|worth|valued?|spen[dt]\w*|paid|paying|lost|bills?|fees?|was|were|cost|charged|quoted|salary|income|"
    r"descuentos?|ahorr\w+|cup[oó]n|m[ií]nim[oa]|pedidos?|env[ií]os?|valor|"
    r"remises?|r[eé]ductions?|[eé]conomis\w+|offerts?|cadeaux?|achat|livraison|commandes?|valeur|"
    r"rabatte?|spar\w*|gutschein\w*|geschenkt?|mindest\w*|bestellwert|versand\w*|lieferung|wert)\b)(?:\W+\w+){0,3}\W*$", re.I)
_OTHER_AFTER = re.compile(                   # right after it
    r"^\s?(?:(?:di|d'|of|de|in|en)\s?)?(?:scont\w+|buon[oi]|regalo|omaggio|bonus|cashback|credit[oi]?|rimborso|ordin\w+|spesa|acquist\w+|cumulat\w+|"
    r"risparmi\w*|borsa di studio|premi[oi]|off\b|discount|savings?|credit|cash\b|fees?\b|gift|orders?|purchase|copay|note\b|bill\b|"
    r"descuento|regalo|compra|r[eé]duction|remise|achat|cadeau|rabatt|gutschein|geschenkt)|"
    r"^[\s-]?(?:extra\b|bestellwert|mindestbestellwert|(?:di |in |de )?(?:\w+ )?(?:bonus|voucher|credit|ricarica|recharge)\b|di (?:acconto|cauzione|caparra|sanzion\w+|multa)|sul nuovo|towards?\b|shipping|rispetto a\w*|a notte rispetto|vincolat\w+|deposit\w+|in meno|di meno|less\b|de menos|de moins|weniger|a (?:te|lui|lei|voi|chi)\b|per te\b|for you\b|offerts?\b|netti|lord[io]|da spendere|to spend|le spese|la spedizione|la consegna|spedizione|consegna|di benvenuto|più|or more|e oltre)\b", re.I)
_AND_ANOTHER = re.compile(rf"^\s?(?:\+|e|o|a|and|or|to)\s?{_AMOUNT}", re.I)            # "€10 + €40 off": what follows holds for both
_KIND_OF_THING = re.compile(r"\b(?:un[ao]?|il|lo|la|i|gli|le|zero|senza|nessun\w*) \w+ d[ai]\s*$", re.I)      # "a €30 bag" describes a bag
STORY_WORDS = 90                             # in a long story an amount is a price only when it is said to be one


_STATISTIC = re.compile(r"\d[\d.,]*\s?(?:%|\+|/\s?5\b|x\b)|[★⭐]|\b\d{1,3}(?:[.,]\d{3})+\b")
_HASHTAG = re.compile(r"#\w+")
_ADDRESS = re.compile(r"(?:https?://|www\.)\S*[^\s?]|(?<![\w.-])[\w.-]+\.[a-z]{2,}(?:/(?:\S*[^\s?])?|\?\w+=\S*[^\s?])", re.I)     # the "?" that closes a sentence is kept
_LIST_LINE = re.compile(r"^\s*(?:[-•✓✔✅]|\d️?⃣|\d+[.)])")



def states_price(text: str) -> bool:
    """Whether a text says what the product costs. "€20 off" and "from €100 of spend" do not."""
    text = unicodedata.normalize("NFKC", text)                # some ads write in mathematical letters
    if _NOT_A_SALE.search(text):
        return False
    story = len(text.split()) > STORY_WORDS
    for line in text.splitlines():
        for clause in re.split(r"[!?;|•]+|\.(?!\d)", line):
            for found in _ANY_AMOUNT.finditer(clause):
                near = re.split(r",\s|\s[-–—]\s|[:(](?=\s|$)|->|→|\be\b(?= (?:a|solo|da)\b)", clause[:found.start()])[-1]
                before, after = clause[:found.start()], clause[found.end():]
                if re.match(r"[-−–](?!\s)", found.group()) or _OTHER_AFTER.match(_AND_ANOTHER.sub("", after)):        # "-€20" is a discount, "Course - €20" is not
                    continue
                sure = _SURE_PRICE.search(before)
                if not sure and (_NEVER_PRICE.search(before) or _RECEIVE.search(before.rstrip() + " ")):
                    continue
                if sure or _PRICE_AFTER.match(after):
                    return True
                if _OTHER_BEFORE.search(near) or _OTHER_BEFORE.search(before[-14:]) or _KIND_OF_THING.search(before):
                    continue
                if not story or len(line.split()) <= 8 or (
                        found.group().strip()[0].isdigit() and re.search(r"\b(?:da|a)\s*$", before, re.I)):      # "a 48 €", not "a $90 formula"
                    return True
    return False


CTA_KINDS = {
    "purchase": ("shop now", "buy now", "order now", "get offer", "buy tickets", "see menu"),
    "lead": ("sign up", "get quote", "apply now", "subscribe", "book now", "contact us", "request time"),
    "app": ("install now", "use app", "download", "play game"),          # nobody is contacted
    "message": ("send message", "send whatsapp message", "call now", "message page"),
    "learn": ("learn more", "see details", "see more", "watch more", "open link",
              "visit instagram profile", "get directions"),
}


@lru_cache(maxsize=1)
def _patterns() -> dict[str, re.Pattern]:
    raw = json.loads(resources.files(__package__).joinpath("data/lexicon.json")
                     .read_text(encoding="utf-8"))
    return {
        name: re.compile(r"(?<!\w)(?:" + "|".join(sorted(map(re.escape, phrases), key=len, reverse=True))
                         + r")(?!\w)", re.IGNORECASE)
        for name, phrases in raw.items() if isinstance(phrases, list)
    }


def split_segments(body: str) -> list[str]:
    """Lines, then sentences within each line."""
    segments = []
    for line in (body or "").splitlines():
        segments.extend(part.strip() for part in _SENTENCE_END.split(line.strip()) if part.strip())
    return segments


def asks(text: str) -> bool:
    """Whether a line holds a question: the "?" inside a web address is not one."""
    return "?" in _ADDRESS.sub(" ", text)


def _has(name: str, text: str) -> bool:
    return bool(_patterns()[name].search(text))


def hook_type(text: str) -> str:
    """Classify an opening line. First matching rule wins."""
    bare = _LEADING_DECORATION.sub("", text)
    if asks(text):
        return "question"
    if _PERCENT.search(text) or _CURRENCY.search(text) or _has("offer", text):
        return "offer"
    if _has("pain", text):
        return "pain_point"
    if _has("proof_review", text):
        return "social_proof"
    if re.search(r"\d", text):
        return "number"
    if _patterns()["cta_verbs"].match(bare) or _patterns()["benefit"].match(bare):
        return "command"
    return "statement"


def proof_kinds(text: str) -> list[str]:
    kinds = []
    is_discount = bool(_PERCENT.search(text)) and _has("offer", text)
    if _STATISTIC.search(text) and not is_discount and not _CURRENCY.search(text):
        kinds.append("statistic")
    if _has("proof_review", text):
        kinds.append("reviews")
    if _has("proof_guarantee", text):
        kinds.append("guarantee")
    if _has("proof_authority", text):
        kinds.append("authority")
    return kinds


def cta_kind(button: str | None) -> str | None:
    if not button:
        return None
    label = button.casefold()
    return next((kind for kind, labels in CTA_KINDS.items() if label in labels), "other")


def analyze_ad(ad: dict) -> dict:
    """Structured copy breakdown of one ad record."""
    body = ad.get("body") or ""
    segments = split_segments(body)
    used: set[int] = set()

    hook = None
    if segments:
        used.add(0)
        hook = {"text": segments[0], "type": hook_type(segments[0])}

    # the closing line is the last sentence, looking past a trailing row of hashtags
    closing = None
    last = len(segments) - 1
    while last > 0 and not _HASHTAG.sub("", segments[last]).strip():
        last -= 1
    if last > 0:
        text = segments[last]
        if _has("cta_verbs", text) or _POINTER.search(text) or _URL.search(text):
            closing = text
            used.add(last)

    proof = []
    for index, text in enumerate(segments):
        kinds = proof_kinds(text)
        if kinds and (index == 0 or index not in used):  # a hook can carry proof too
            proof.append({"text": text, "kinds": kinds})
            used.add(index)

    remaining = [(i, s) for i, s in enumerate(segments) if i not in used]
    promise = next((s for _, s in remaining if _has("benefit", s)),
                   remaining[0][1] if remaining else None)

    button = ad.get("cta")
    structure = [part for part, present in (
        (f"hook:{hook['type']}" if hook else "", hook),
        ("promise", promise), ("proof", proof), ("cta", closing or button)) if present]

    return {
        "library_id": ad.get("library_id"),
        "advertiser": ad.get("advertiser"),
        "hook": hook,
        "promise": {"text": promise} if promise else None,
        "proof": proof,
        "cta": {
            "button": button,
            "kind": cta_kind(button),
            "closing_line": closing,
            "urgency": any(_has("urgency", s) for s in segments[-3:]),
        },
        "headline": ad.get("headline"),
        "format": {
            "characters": len(body),
            "lines": len(body.splitlines()),
            "emoji": len(_EMOJI.findall(body)),
            "hashtags": len(_HASHTAG.findall(body)),
            "has_list": sum(bool(_LIST_LINE.match(line)) for line in body.splitlines()) >= 2,
            "mentions_price": states_price(body + "\n" + (ad.get("description") or "")),
            "mentions_offer": bool(_PERCENT.search(body)) or _has("offer", body),
        },
        "structure": " > ".join(structure),
    }


def _share(count: int, total: int) -> float:
    return round(count / total, 2) if total else 0.0


def summarize(analyses: list[dict]) -> dict:
    """Recurring patterns across a set of breakdowns (typically the top-ranked ads)."""
    total = len(analyses)
    with_copy = [a for a in analyses if a["hook"]]
    lengths = [a["format"]["characters"] for a in with_copy]
    proof_counter = Counter(kind for a in analyses for item in a["proof"] for kind in item["kinds"])
    return {
        "ads_analyzed": total,
        "hook_types": dict(Counter(a["hook"]["type"] for a in with_copy).most_common()),
        "share_with_proof": _share(sum(bool(a["proof"]) for a in analyses), total),
        "proof_kinds": dict(proof_counter.most_common()),
        "cta_buttons": dict(Counter(a["cta"]["button"].title() for a in analyses
                                    if a["cta"]["button"]).most_common()),
        "cta_kinds": dict(Counter(a["cta"]["kind"] for a in analyses if a["cta"]["kind"]).most_common()),
        "share_with_closing_line": _share(sum(bool(a["cta"]["closing_line"]) for a in analyses), total),
        "share_with_urgency": _share(sum(a["cta"]["urgency"] for a in analyses), total),
        "share_with_emoji": _share(sum(a["format"]["emoji"] > 0 for a in analyses), total),
        "share_mentioning_price": _share(sum(a["format"]["mentions_price"] for a in analyses), total),
        "share_mentioning_offer": _share(sum(a["format"]["mentions_offer"] for a in analyses), total),
        "median_characters": int(statistics.median(lengths)) if lengths else 0,
        "common_structures": dict(Counter(a["structure"] for a in with_copy).most_common(3)),
    }
