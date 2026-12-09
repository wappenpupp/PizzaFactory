"""Üres alapanyag-allergének kitöltése név és csoport alapján (haccp.allergen_rules).

Használat: python manage.py fill_allergens [--dry-run] [-v2]
"""

from django.core.management.base import BaseCommand

from core.models import Ingredient
from haccp.allergen_rules import guess


class Command(BaseCommand):
    help = "Üres alapanyag-allergének kitöltése név alapján (a kézi adatot nem írja felül)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, dry_run=False, **opts):
        filled, unknown = 0, []
        for ing in Ingredient.objects.filter(allergens=""):
            value = guess(ing.name, ing.category)
            if not value:
                unknown.append(ing.name)
                continue
            filled += 1
            if dry_run:
                self.stdout.write(f"  {ing.name}: {value}")
            else:
                ing.allergens = value
                ing.save(update_fields=["allergens"])
        self.stdout.write(self.style.SUCCESS(f"Allergén kitöltve: {filled}; kézi ellenőrzés kell: {len(unknown)}"))
        if unknown and opts.get("verbosity", 1) > 1:
            self.stdout.write("  " + ", ".join(unknown))
