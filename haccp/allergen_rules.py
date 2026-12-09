"""Allergén-becslés név alapján – lásd fill_allergens parancs.

Alapanyagok allergénjeinek kitöltése név és csoport alapján, ahol még üres.

Csak az üres mezőt tölti ki, a kézzel beírt értéket soha nem írja felül.
"-" = ellenőrizten allergénmentes. Ahol a név alapján nem egyértelmű
(pl. étcsokoládé, fűszerkeverék, keményítő), üresen hagyja: ezek az
allergénmátrix oldalon "allergén-adat nélkül" listában jelennek meg.

Használat: python manage.py fill_allergens [--dry-run]
"""

import re

from core.models import Ingredient

# (regex a kisbetűs névre vagy csoportra, allergénszámok)
RULES = [
    (r"liszt|búza|buza|rozs|tönköly|tonkoly|alakor|durum|zab|árpa|arpa|maláta|malata|keksz|semola|bl ?55|bl ?80|blfb|"
     r"\b00\b|primitiva|zsemlemorzsa|panko|kovász|kovàsz|poolish|biga|manitoba|caputo|verde|m550|\btk\b|tk |"
     r"thangzhong|tangzhong|craftmalt|backextract|5stagioni|tészta|teszta", {1}),
    (r"tojás|tojas|sárgája|sargaja|fehérje", {3}),
    (r"tej|^vaj\b|tejszín|tejszin|túró|turo|sajt|gouda|mozzarella|parmez|grana|ricotta|mascarpone|tejföl|tejfol|"
     r"fehér csoki|feher csoki|tejcsoki|mogyi krem tejes|ganache|burrata|stracciatella|pecorino|gorgonzola|provolone|scamorza", {7}),
    (r"(?<!szerecsen)dió|(?<!szerecsen)dio\b|mandula|pekán|pekan|törökmogyoró|torokmogyoro|mogyoró \(hazel|pisztácia|pisztacia|kesu|marcipán|"
     r"marcipan|pesto|praline|praliné|mogyi|^mogyoró$|^mogyoro$|mogyoró/|nutella", {8}),
    (r"földimogyoró|foldimogyoro|mogyoróvaj|mogyorovaj|peanut", {5}),
    (r"szezám|szezam|tahini", {11}),
    (r"mustár|mustar", {10}),
    (r"zeller", {9}),
    (r"szója|szoja", {6}),
    (r"aranymazsola|kandírozott|kandirozott|aszalt|bor\b|balzsam|ecet", {12}),
    (r"szardella|ancsovi|tonhal|\bhal\b", {4}),
]
FREE = re.compile(
    r"^(só|so|cukor|porcukor|nád cukor.*|kokuszvirag cukor|méz|szódabikarbóna|sütőpor|élesztő|sörélesztő|víz|"
    r"alma|citrom|narancs|citromhéj|narancshéj|burgonya|spenót.*|olajbogyó.*|paradicsom.*|bazsalikom|oregánó|"
    r"napraforgó.*olaj.*|napraforgó hidegen.*|olíva olaj.*|kókuszolaj|mangalica zsír|disznózsír|mák|darált mák|"
    r"lenmag.*|napraforgóbél|tökmag|fahéj|kardamom|koriander|kurkuma|szerecsendió|köménymag.*|matcha por|"
    r"zselatin|vanillin cukor|fokhagyma|vöröshagyma|hagyma|rozmaring|chili|bors|kávé)$")


def guess(name, category):
    text, cat = name.lower().strip().replace("szerecsen dió", "szerecsendió"), category.lower().strip()
    nums = set()
    for pattern, found in RULES:
        if re.search(pattern, text) or (cat and re.search(pattern, cat)):
            nums |= found
    if category.lower() == "liszt":
        nums.add(1)
    if category.lower() == "tejtermék":
        nums.add(7)
    if category.lower() == "tojás":
        nums.add(3)
    if not nums and FREE.match(name.lower().strip()):
        return "-"
    return ", ".join(str(n) for n in sorted(nums))


