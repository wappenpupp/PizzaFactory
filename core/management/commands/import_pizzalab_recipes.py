"""Pizza-Lab receptúra füzet (PizzaLab_receptura.xlsx, a Zsigmond étlap pizzái) beolvasása:
alapanyagok árral és allergénnel, a pizzatészta receptje, pizzák és ropogtatósok
termékként, receptúrával és csatornaárakkal.

Használat:
    python manage.py import_pizzalab_recipes ~/pf-data/PizzaLab_receptura.xlsx

Újrafuttatható: frissít, nem duplikál. Az árak az Excelből jönnek, a repóba nem kerülnek.
"""

from decimal import Decimal, ROUND_HALF_UP

import openpyxl
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import ChannelPrice, Company, Ingredient, Product, ProductCategory, Recipe, RecipeItem, SalesChannel

UNITS = {"kg": "kg", "l": "l", "db": "db"}
NAME_FIX = {"4SAJT": "4 sajt", "5SAJT": "5 sajt", "MARGHERITA D.O.P.": "Margherita D.O.P."}
DOUGH = "Pizzatészta (saját, gombóc)"


def D(x, q="0.01"):
    return Decimal(str(x or 0)).quantize(Decimal(q), ROUND_HALF_UP)


def nice(name):
    return NAME_FIX.get(name, name.capitalize())


def rows(ws, first):
    for r in ws.iter_rows(min_row=first, min_col=1, values_only=True):
        if any(v not in (None, "") for v in r):
            yield r


class Command(BaseCommand):
    help = "Pizza-Lab receptúra füzet (Zsigmond pizzák) importja."

    def add_arguments(self, parser):
        parser.add_argument("xlsx")

    @transaction.atomic
    def handle(self, xlsx, **opts):
        try:
            wb = openpyxl.load_workbook(xlsx, data_only=True)
        except FileNotFoundError:
            raise CommandError(f"Nincs ilyen fájl: {xlsx}")
        pl = Company.objects.get(short_name="Pizza-Lab")

        def ingredient(name, unit, price, category, allergens="", note=""):
            obj, _ = Ingredient.objects.update_or_create(
                company=pl, name=name,
                defaults={"unit": unit, "unit_price": D(price), "category": category, "allergens": allergens or "",
                          "package": note[:40]})
            return obj

        # --- Pizzatészta
        ws = wb["Tészta"]
        ball = next(Decimal(str(r[1])) for r in rows(ws, 1) if str(r[0]).startswith("Gombóc"))
        dough_lines = []
        for r in rows(ws, 1):
            name, pct, grams, price = r[0], r[1], r[2], r[3]
            if not isinstance(pct, (int, float)) or not isinstance(grams, (int, float)) or name == "Összesen":
                continue
            ing = ingredient(name, "kg", price or 0, "Tészta", "1" if name == "Liszt" else "")
            dough_lines.append((name, ing, pct, grams))
        dough_recipe, _ = Recipe.objects.update_or_create(
            company=pl, group="TÉSZTA", name=f"Pizzatészta {ball:.0f} g",
            defaults={"weight_g": ball, "notes": "Sütő-% a liszt tömegére. Forrás: Pizza-Lab receptúra füzet."})
        dough_recipe.lines.all().delete()
        for i, (name, ing, pct, grams) in enumerate(dough_lines):
            RecipeItem.objects.create(recipe=dough_recipe, position=i, name=name, ingredient=ing,
                                      percent=D(pct * 100, "0.0001"), grams=D(grams, "0.001"))
        dough_cost_kg = dough_recipe.cost_per_piece / ball * 1000
        dough = ingredient(DOUGH, "kg", dough_cost_kg, "Tészta", "1",
                           "ár a Pizzatészta receptből")

        # --- Feltétek
        ws = wb["Alapanyagok"]
        ings = {}
        for r in rows(ws, 2):
            name, rec_unit, buy_unit, price, allergens = r[0], r[1], r[2], r[3], r[6]
            if buy_unit not in UNITS or name is None:
                continue
            if name == "pizzatészta adag":
                ings[name] = dough
                continue
            ings[name] = ingredient(name, UNITS[buy_unit], price, "Pizza feltét", str(allergens or ""), r[7] or "")

        # --- Termékek és receptúrák
        ws = wb["Receptúrák"]
        products = {}
        for r in rows(ws, 4):
            cat, prod, brutto, ing_name, qty, unit = r[0], r[1], r[2], r[3], r[4], r[5]
            if not prod or cat in (None, "Kategória") or ing_name is None:
                continue
            if prod not in products:
                category, _ = ProductCategory.objects.get_or_create(name=cat)
                product, _ = Product.objects.update_or_create(
                    company=pl, name=nice(prod),
                    defaults={"category": category, "unit": "32 cm" if cat == "Pizza" else "", "vat_rate": Decimal("5.0"),
                              "net_price": D(Decimal(str(brutto)) / Decimal("1.05"))})
                recipe, _ = Recipe.objects.update_or_create(
                    company=pl, group=cat.upper(), name=nice(prod),
                    defaults={"product": product, "weight_g": D(r[14], "0.1") if r[14] else None,
                              "notes": f"Nyers össztömeg {r[14]} g, sütve kb. {r[16]} g. Étlap ár: {brutto} Ft (bruttó)."})
                recipe.lines.all().delete()
                products[prod] = (product, recipe, Decimal(str(brutto)))
            product, recipe, _ = products[prod]
            ing = ings.get(ing_name)
            if ing is dough:
                grams = ball * Decimal(str(qty))
            elif unit == "cl":
                grams = Decimal(str(qty)) * 10  # ml – a liter ár így pontos költséget ad
            elif unit == "db":
                grams = Decimal(str(qty)) * 1000  # db ár / 1000 * 1000
            else:
                grams = Decimal(str(qty))
            RecipeItem.objects.create(recipe=recipe, position=recipe.lines.count(), name=f"{ing_name} ({qty} {unit})",
                                      ingredient=ing, grams=D(grams, "0.001"))

        # --- Csatornaárak
        terasz = SalesChannel.objects.get(company=pl, name="Zsigmond Terasz")
        for product, _, brutto in products.values():
            ChannelPrice.objects.update_or_create(product=product, channel=terasz,
                                                  defaults={"net_price": D(brutto / Decimal("1.05"))})
        if "Fagyasztott (retail)" in wb.sheetnames:
            ws = wb["Fagyasztott (retail)"]
            shops = SalesChannel.objects.get(company=pl, name="Fagyasztott – boltok")
            delivery = SalesChannel.objects.get(company=pl, name="Fagyasztott – kiszállítás")
            vat = Decimal(str(ws["B8"].value or "0.27"))
            for r in rows(ws, 12):
                if r[0] in products and isinstance(r[3], (int, float)):
                    product = products[r[0]][0]
                    ChannelPrice.objects.update_or_create(product=product, channel=shops, defaults={"net_price": D(r[3])})
                    ChannelPrice.objects.update_or_create(product=product, channel=delivery,
                                                          defaults={"net_price": D(Decimal(str(r[5])) / (1 + vat))})

        self.stdout.write(self.style.SUCCESS(
            f"Pizza-Lab: {len(ings)} alapanyag, 1 tészta recept, {len(products)} termék receptúrával."))
        for product, recipe, brutto in products.values():
            self.stdout.write(f"  {product.name}: {recipe.cost_per_piece} Ft anyag, allergén {recipe.allergens}")
