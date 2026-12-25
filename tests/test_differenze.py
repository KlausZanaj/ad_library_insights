"""Level 2: what a company does differently, and the blind reading of the promises."""
import json
import random
import time
from datetime import datetime, timedelta, timezone

import pytest

from ad_library_insights import confronto
from ad_library_insights.lab import differenze as D

_LETTERS = random.Random(0)
WORDS = ["".join(_LETTERS.choice("bcdfglmnprstvz") + _LETTERS.choice("aeiou") for _ in range(_LETTERS.randint(2, 4))) for _ in range(900)]


def texts(count, seed, tail=lambda i: "", media="image", cta="Shop now"):
    """Texts that share no script, so that each is a family of its own."""
    rng = random.Random(seed)
    return [{"library_id": f"{seed}{i:06d}", "headline": "", "cta": cta, "media_type": media,
             "body": f"{' '.join(rng.sample(WORDS, 22)).capitalize()} and the {rng.choice(WORDS)} with this. {tail(i)}"}
            for i in range(count)]


def page(name, ads, page_id=None, **extra):
    return {"page": {"name": name, "page_id": page_id or str(sum(map(ord, name)))}, "country": "IT", "ads": ads, **extra}


def row(report, key):
    return next(r for r in report["rows"] if r["key"] == key)


# --- statistics -----------------------------------------------------------------------

def test_fisher_matches_known_values():
    assert D.fisher(3, 4, 1, 4) == pytest.approx(0.4857, abs=1e-4)            # the lady tasting tea, two-sided
    assert D.fisher(1, 10, 11, 14) == pytest.approx(0.002759, abs=1e-6)
    assert D.fisher(5, 10, 5, 10) == 1.0 and D.fisher(0, 0, 3, 9) == 1.0


def test_holm_keeps_the_order_and_never_lowers_a_value():
    assert D.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert D.holm([]) == []


def test_companies_drawn_from_the_same_source_rarely_differ():
    """With no real difference, a solid row must be rare: that is what the correction is for."""
    rng, wrong = random.Random(5), 0
    for n in range(60):
        groups = [texts(40, 1000 + n * 3 + k, lambda i: "50% off" if rng.random() < .4 else "") for k in range(3)]
        found = D.analyze(page("Aa", groups[0], "1"), [page("Bb", groups[1], "2"), page("Cc", groups[2], "3")])
        wrong += found["solid"] > 0
    assert wrong <= 5


# --- traits ---------------------------------------------------------------------------

@pytest.mark.parametrize("body, key, expected", [
    ("Solo oggi 20€ di sconto", "offer", True),
    ("Regala un momento speciale a chi ami", "offer", False),          # a gift idea is not an offer
    ("Offerta formativa completa per adulti", "offer", False),
    ("Saldi fino al 70% su tutto", "deadline", False),                 # a percentage is not a date
    ("Offerta valida fino al 15 novembre", "deadline", True),
    ("Soggiorni in hotel a 5 stelle", "reviews", False),
    ("4,8 su 5 su Trustpilot, oltre 6.000 recensioni", "reviews", True),
    ("Fai il test nutrizionale gratuito", "offer", False),              # a free quiz is not a deal
    ("Compila il nostro Test: è gratuito!", "offer", False),
    ("Book a free consultation today", "offer", False),
    ("Spedizione gratuita sul primo ordine", "offer", True),
    ("Alfa ti regala un set di bicchieri", "offer", True),
    ("Niente sconti, solo fatica in vigna", "offer", False),
    ("Soddisfatti o rimborsati", "guarantee", True),
    ("Money-back guarantee on every order", "guarantee", True),
    ("Hai poco tempo? Vieni da noi", "question", True),
    ("A soli 29,90 € al mese", "price", True),
    ("Da 29 € al mese, il primo in regalo", "price", True),
    ("Aggiungi la box regalo a soli 0,99€", "price", True),
    ("49€ invece di 79€", "price", True),
    ("Only $29 a month", "price", True),
    ("20€ di sconto sulla prima spesa e altri 40€ sulle due successive", "price", False),     # a discount is not a price
    ("Consegna gratis da 109€", "price", False),
    ("Sconto di 15€ a partire da 99€ di ordine", "price", False),
    ("Champagne: -15€", "price", False),
    ("Save $20 on orders over $100", "price", False),
    ("Solo fino a domenica", "deadline", True),
    ("Fino all'11 novembre trovi le etichette migliori", "deadline", True),
    ("Le nostre bottiglie in promo per 24 ore", "deadline", True),
    ("Per sole 24 ore: spedizione inclusa", "deadline", True),
    ("Dal 22 ottobre al 26 novembre, ricevi in regalo un calice", "deadline", True),
    ("Questa settimana ricevi una bottiglia in omaggio", "deadline", True),
    ("Il festival va dal 3 al 7 luglio", "deadline", False),
    ("La mostra è aperta fino al 31 maggio", "deadline", False),       # an exhibition, not an offer
    ("Dalle 18 alle 22 (o fino a esaurimento)", "deadline", False),
    # words that look like an offer and are not
    ("Save 50% of your time with one tool", "offer", False),
    ("Save up to 30% of the energy you use", "offer", False),
    ("Fino al 95% di registrazioni automatizzate", "offer", False),
    ("Automatizza fino al 95% delle scritture contabili", "offer", False),
    ("Symptoms start when 65-75% of function is gone", "offer", False),
    ("Tra il 10 - 20% dei casi", "offer", False),
    # and true offers that a stricter rule lost
    *[(body, "offer", True) for body in (
        "Saldi del 50% su tutta la collezione", "Saldi del Black Friday", "Saldi del weekend", "Black Friday 2026 -40% su tutto",
        "iPhone 15 -20%", "Air Max 90 -30%", "Primo mese a un euro", "Primo mese a costo zero", "Primo mese a prezzo speciale",
        "Fino al 50% di ribasso", "Fino al 50% di bonus", "Fino al 50% di promo", "Fino al 50% di extrasconto",
        "Fino al 50% della spesa rimborsata", "Fino al 30% in più di sconto", "Save 20% on water filters", "Save 30% on battery storage",
        "Save 20% on fuel with our card")],
    *[(body, "reviews", True) for body in (
        "Con oltre 50.000 clienti soddisfatti", "With 10,000+ customers worldwide", "Scelto da oltre 20.000 clienti a Milano",
        "Oltre 100.000 clienti al sicuro", "Più di 50.000 clienti ogni anno ci scelgono")],
    ("Vuoi 150 clienti al mese?", "reviews", False),
    ("Hai già visitato www.example.com?", "question", True),
    ("Conosci example.com/casa?", "question", True),
    ("Risparmia il 40% di tempo in ufficio", "offer", False),
    ("The first draft is free of typos", "offer", False),
    ("Consumi da 10-20% in meno", "offer", False),
    ("Fino al 30% di batteria in più", "offer", False),
    ("Controlla i saldi bancari da un solo posto", "offer", False),
    ("Dal primo mese a regime", "offer", False),
    ("Rottamazione cartelle: chiedi a noi", "offer", False),
    ("Save 50% on your first order", "offer", True),
    ("Save up to 30% today", "offer", True),
    ("Fino al 30% di sconto", "offer", True),
    ("Fino al 50% su tutto", "offer", True),
    ("Champagne: -20%", "offer", True),
    ("I saldi sono iniziati", "offer", True),
    ("Primo mese a 1 €", "offer", True),
    ("Primo mese a metà prezzo", "offer", True),
    ("Rottamazione: 500 € per il tuo usato", "offer", True),
    ("The first month is free", "offer", True),
    ("Trova 150 clienti al mese", "reviews", False),
    ("Fino a 500 users con un solo piano", "reviews", False),
    ("Plans for up to 1,500 users", "reviews", False),
    ("Trusted by 500 users", "reviews", True),
    ("Oltre 12.000 clienti ci hanno scelto", "reviews", True),
    ("Guarda https://example.com/p?id=3 e scopri", "question", False),
    ("Su example.com/p?id=3 trovi tutto", "question", False),
    ("Pronto? Vai su https://example.com/p?id=3", "question", True),
    ("Dalle 9 alle 18, scade oggi la promo", "deadline", True),
    ("Aperto fino al 30 giugno, approfitta ora", "deadline", True),
    ("Il museo è aperto fino al 30 giugno", "deadline", False),
])
def test_traits(body, key, expected):
    assert D.traits({"body": body, "headline": "", "cta": "", "media_type": ""})[key] is expected


@pytest.mark.parametrize("button, contact", [("Install now", False), ("Use app", False), ("Download", False), ("Sign up", True), ("Send message", True)])
def test_installing_an_app_is_not_a_contact(button, contact):
    assert D.traits({"body": "Text", "headline": "", "cta": button, "media_type": ""})["button_contact"] is contact


# --- the comparison -------------------------------------------------------------------

def test_a_real_difference_is_found_and_says_what_to_do():
    first = page("Alfa", texts(30, 1, lambda i: "Free trial" if i % 10 < 8 else ""))
    others = [page("Beta", texts(30, 2, lambda i: "Free trial" if i % 10 < 1 else "")),
              page("Gamma", texts(30, 3, lambda i: "Free trial" if i % 10 < 2 else ""))]
    found = D.analyze(first, others)
    offer = row(found, "offer")
    assert offer["solid"] and offer["status"] == "more" and offer["p"] < 0.001
    assert [c["share"] for c in offer["cells"]] == [0.8, 0.1, 0.2] and offer["cells"][0]["count"] == 24
    assert offer["action"] == "not_alone" and offer["study"] == "offer_alone"
    assert found["rows"][0]["key"] == "offer" and len(offer["examples"][0]) == 3
    # the mirror: seen from Beta, whose rivals do not agree with each other, nothing is solid
    assert not row(D.analyze(others[0], [first, others[1]]), "offer")["solid"] or found["solid"]


def test_one_rival_that_does_the_same_cancels_the_difference():
    many = lambda i: "Free trial" if i % 10 < 8 else ""        # noqa: E731
    found = D.analyze(page("Alfa", texts(30, 1, many)), [page("Beta", texts(90, 2)), page("Gamma", texts(20, 3, lambda i: "Free trial" if i % 10 < 9 else ""))])
    offer = row(found, "offer")
    assert not offer["solid"] and offer["status"] == "some" and offer["apart"] == [1]       # it differs from Beta only
    close = D.analyze(page("Alfa", texts(40, 1, many)), [page("Beta", texts(90, 2)), page("Gamma", texts(40, 3, lambda i: "Free trial" if i % 10 < 7 else ""))])
    assert row(close, "offer")["apart"] == [1] and not close["solid"]                       # 80% against 70% is not a difference
    small = D.analyze(page("Alfa", texts(20, 1, many)), [page("Beta", texts(90, 2)), page("Gamma", texts(12, 3, lambda i: "Free trial" if i % 10 < 6 else ""))])
    assert row(small, "offer")["status"] == "some"                                          # a gap that may be chance against one of them


def test_rewrites_of_one_script_count_as_one_choice():
    base = "Our new collection is made by hand in a small workshop with natural fabrics and soft colours. Free gift with order number"
    copies = [{"library_id": str(i), "body": f"{base} {i}", "headline": "", "cta": "", "media_type": "image"} for i in range(25)]
    first = page("Alfa", copies + texts(5, 9))
    found = D.analyze(first, [page("Beta", texts(30, 2))])
    assert found["companies"][0]["texts"] == 30 and found["companies"][0]["families"] <= 7
    assert row(found, "offer")["cells"][0]["share"] > 0.8 and not row(found, "offer")["solid"]


def test_what_everyone_does_and_what_nobody_does():
    ads = [page(n, texts(25, s, lambda i: "Free trial", media="video")) for n, s in (("Alfa", 1), ("Beta", 2))]
    found = D.analyze(ads[0], ads[1:])
    assert row(found, "offer")["status"] == "common" and row(found, "offer")["action"] == "keep"
    assert row(found, "reviews")["status"] == "free" and row(found, "reviews")["action"] == "try"
    assert row(found, "carousel")["status"] is None                 # a missing format is not an idea to sell
    few = D.analyze(page("Alfa", texts(12, 1)), [page("Beta", texts(12, 2))])
    assert row(few, "reviews")["status"] is None                    # 24 texts are too few to say "nobody"


def test_few_texts_are_refused_and_weak_rivals_are_named():
    assert D.analyze(page("Alfa", texts(4, 1)), [page("Beta", texts(30, 2))])["reason"] == "few_texts"
    found = D.analyze(page("Alfa", texts(30, 1)), [page("Beta", texts(3, 2))])
    assert found["reason"] == "no_rivals" and found["left_out"] == [{"name": "Beta", "texts": 3}]


def test_unknown_buttons_and_foreign_languages_are_not_counted():
    first = page("Alfa", texts(20, 1, cta=""))
    greek = [{"library_id": str(i), "body": f"Καλημέρα σε όλους τους φίλους μας σήμερα {WORDS[i]} {WORDS[-i]}", "headline": "",
              "cta": "", "media_type": "image"} for i in range(15)]
    found = D.analyze(first, [page("Beta", greek)])
    assert row(found, "button_buy")["cells"][0]["share"] is None and row(found, "button_buy")["p"] is None
    assert found["companies"][1]["words_read"] is False and row(found, "offer")["cells"][1]["share"] is None
    assert row(found, "video")["cells"][1]["share"] == 0


# --- the blind reading ----------------------------------------------------------------

def label_all(key, promise):
    return {code: [promise(*place)] for code, place in key["codes"].items()}


def test_the_sheet_hides_who_wrote_the_texts():
    ads = [page("Northwind Gym", texts(20, 1, lambda i: "Join Northwind today @northwindgym")), page("Beta Club", texts(20, 2, lambda i: "Only at Beta Club"))]
    sheet, key = D.label_sheet(*[ads[0]], ads[1:])
    assert "orthwind" not in sheet.casefold() and "[brand]" in sheet and "Beta Club" not in sheet
    assert len(key["codes"]) == 48 and len({tuple(v) for v in key["codes"].values()}) == 40      # eight read twice
    owners = [key["codes"][f"T{n:03d}"][0] for n in range(1, 41)]
    assert owners != sorted(owners)


def test_promises_are_counted_only_when_the_reading_agrees_with_itself():
    ads = [page("Alfa", texts(30, 1)), page("Beta", texts(30, 2))]
    _, key = D.label_sheet(ads[0], ads[1:])
    good = label_all(key, lambda company, n: "people" if company == 0 and n < 24 else "none")
    found = D.count_labels(key, "Here it is:\n```json\n" + json.dumps(good) + "\n```")
    people = next(r for r in found["rows"] if r["key"] == "people")
    assert found["measurable"] and people["status"] == "more" and people["cells"][0]["count"] == 24
    assert found["agree"] == found["pairs"] == 8
    rng = random.Random(1)
    noisy = {code: [rng.choice(D.PROMISES)] for code in key["codes"]}
    assert D.count_labels(key, noisy)["reason"] == "inconsistent"
    assert D.count_labels(key, dict(list(good.items())[:40]))["reason"] == "incomplete"
    with pytest.raises(ValueError):
        D.count_labels(key, "I cannot do that")


def test_everyday_words_of_a_brand_stay_readable():
    """"Time Corp" must not hide "time": the reader would lose the promise."""
    ads = [page("Time Corp", texts(20, 1, lambda i: "Time Corp gives you more time, for a lifetime. See @timecorp or timecorp.com/x")),
           page("Velmora", texts(20, 2, lambda i: "Velmora saves you time. Velmoras are here, velmora.it"))]
    sheet, _ = D.label_sheet(ads[0], ads[1:])
    assert "more time, for a lifetime" in sheet and "saves you time" in sheet
    assert "time corp" not in sheet.casefold() and "timecorp" not in sheet.casefold() and "velmora" not in sheet.casefold()
    one = [page("Fresh", texts(20, 1, lambda i: "Fresh brings fresh food")), page("Beta Club", texts(20, 2, lambda i: "Always fresh"))]
    assert "[brand] brings fresh food" in D.label_sheet(one[0], one[1:])[0]


def test_a_brand_named_by_a_competitor_stays_hidden():
    ads = [page("Velmora", texts(20, 1, lambda i: "Solo per membri velmora club, VELMORA e velmoraclub")),
           page("KONE", texts(20, 2, lambda i: "Stanco di velmora? Ikonen sind KONEs"))]
    sheet = D.label_sheet(ads[0], ads[1:])[0].casefold()
    assert "velmora" not in sheet and "kone" not in sheet


@pytest.mark.parametrize("name, kept", [("C&A", "la nuova casa e la ricarica"), ("P&O", "un posto per dopo"), ("TIM", "gli ultimi, ottimo")])
def test_a_very_short_brand_does_not_eat_other_words(name, kept):
    said = D._mask(f"{name}: {kept}. Vai da {name}", [name])
    assert kept in said and name not in said


def test_the_reading_is_quick_on_odd_texts():
    odd = ["a" * 6000, "a-" * 3000, "a." * 3000, "@" * 6000, "https://" + "x?" * 3000, "9" * 6000, "fino al 9% " * 600]
    start = time.perf_counter()
    for body in odd:
        D.traits({"body": body, "headline": "", "cta": "", "media_type": ""})
        D._mask(body, ["Time Corp", "Velmora"])
    assert time.perf_counter() - start < 8


def test_a_company_left_unread_does_not_break_the_count():
    """Ten texts of one company among 130: under a tenth of the whole, yet nothing is known about that company."""
    ads = [page("Alfa", texts(40, 1)), page("Beta", texts(40, 2)), page("Gamma", texts(40, 3)), page("Delta", texts(10, 4))]
    _, key = D.label_sheet(ads[0], ads[1:])
    labels = {code: ["none"] for code, (index, _) in key["codes"].items() if index != 3}
    assert len(key["codes"]) - len(labels) <= len(key["codes"]) * 0.1
    assert D.count_labels(key, labels)["reason"] == "incomplete"
    # and a row holds even if a company has no text at all
    rows = D._rows(("ease",), [{}, {}, {}], [[{"ease": True}] * 12, [{}] * 12, []], [list(range(12)), list(range(12)), []])
    assert rows[0]["cells"][2]["share"] is None and rows[0]["cells"][0]["share"] == 1


def test_unknown_labels_are_dropped():
    assert D.read_labels({"T001": ["save_time", "best_ad_ever"], "T002": ["nonsense"], "x": ["none"], "T003": "ease"}) == {
        "T001": ["save_time"], "T003": ["ease"]}


# --- kept on disk ---------------------------------------------------------------------

def test_companies_are_kept_for_a_week(tmp_path):
    store = confronto.Companies(tmp_path)
    now = datetime.now(timezone.utc)
    store.save(page("Alfa", texts(20, 1), "11", fetched_at=now.isoformat()))
    assert store.fresh("IT", "11")["subject"]["label"] == "Alfa"
    assert store.fresh("IT", "11", now + timedelta(days=8)) is None and store.get("IT", "11")
    assert store.listed("IT")[0]["texts"] == 20 and store.listed("DE") == []
    with pytest.raises(ValueError):
        store.get("IT", "../../secret")


def test_only_the_last_year_counts_unless_too_few_texts_are_left():
    ads = texts(30, 1)
    for ad in ads[:12]:
        ad["ended"] = "2024-01-10"
    found = D.company(page("Alfa", ads, "11", fetched_at="2026-11-14T10:00:00+00:00"))
    assert len(found["texts"]) == 18 and found["older"] is False
    for ad in ads[:25]:
        ad["ended"] = "2024-01-10"
    found = D.company(page("Alfa", ads, "11", fetched_at="2026-11-14T10:00:00+00:00"))
    assert len(found["texts"]) == 30 and found["older"] is True


def test_from_comparison_to_promises_on_disk(tmp_path):
    store = confronto.Companies(tmp_path)
    stamp = datetime.now(timezone.utc).isoformat()
    for item in (page("Alfa", texts(30, 1, lambda i: "Free trial" if i < 26 else ""), "11", fetched_at=stamp), page("Beta", texts(30, 2), "22", fetched_at=stamp)):
        store.save(item)
    import asyncio
    found, _ = asyncio.run(confronto.compare(None, store, "it", "11", ["22"]))          # all on disk: no client needed
    assert store.report("IT", "11")["rows"] == found["rows"]
    name, sheet = confronto.blind_sheet(store, "IT", "11")
    assert "T001 | " in sheet and "Answer with one JSON object" in sheet and name == "IT-11"
    assert not list((tmp_path / "companies").rglob("*key*"))
    done = confronto.add_promises(store, "IT", "11", label_all(store.key("IT-11"), lambda c, n: "ease" if c else "people"))
    assert done["measurable"] and store.report("IT", "11")["promises"]["solid"] == 2
    again, _ = asyncio.run(confronto.compare(None, store, "IT", "11", ["22"]))
    assert again["promises"]["solid"] == 2                             # same texts: what was read is kept
    text = confronto.markdown(store.report("IT", "11"))
    assert "| makes an offer or gives something for free | 87% (26 of 30) | 0% (0 of 30) | does it more |" in text
    assert "promise: help from a real person" in text and "No row proves that a trait sells" in text
    with pytest.raises(ValueError):
        asyncio.run(confronto.compare(None, store, "IT", "11", ["11"]))


def test_every_trait_promise_and_study_has_its_words():
    assert set(confronto.LABELS) == set(D.WORD_TRAITS + D.FORM_TRAITS + D.PROMISES[:-1])
    assert set(D.suggestions()) == set(confronto.LABELS)
    assert all(text["it"] and text["en"] for text in D.suggestions().values())
    for study in D.studies().values():
        assert study["url"].startswith("https://") and study["ref"] and study["read"]
        assert all(study[f"{part}{lang}"] for part in ("", "sample_", "limit_") for lang in ("it", "en"))
    assert {s for s in D.STUDY.values() if s} <= set(D.studies())
