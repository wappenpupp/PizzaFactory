"""Alap törzsadatok: a két cég, a Pizza-Lab saját csatornái és a csarnok helyiségei."""

from decimal import Decimal

from django.core.management.base import BaseCommand

from core.models import Company, Room, SalesChannel

# Földszinti alaprajz helyiséglistája (nettó 344,78 m²), a 2001-es gépelt
# helyiséglista szerint. Beosztás: a 2026-12-08-i zónarajz (Gábor döntése):
# Pizza-Lab 011, 012, 016 · Sebaj 015, 029, 030 · közös gyártótér 017, 018, 028
# (KG) · minden más közös. A beosztást a 0010-es adatmigráció állította át;
# a seed csak új adatbázisnál írja be, a felületen átírható.
# 2026-12-15: új helyiségnevek, a 027 a 026 része; 011, 012 közös tárolás, 030 közös gyártótér (0011).
ROOMS = [
    ("001", "Iroda", "19.57", None), ("002", "Előtér", "5.03", None), ("003", "Előtér", "7.46", None),
    ("004", "Közlekedő", "5.50", None), ("005", "Férfi öltöző", "5.40", None), ("006", "Férfi mosdó", "5.51", None),
    ("007", "Női öltöző", "5.08", None), ("008", "Női mosdó", "5.33", None), ("009", "Étkező", "7.20", None),
    ("010", "Árukiadó / folyosó", "32.81", None), ("011", "Készáru raktár (hűtőkamra)", "20.13", None),
    ("012", "Hűtőkamra (tészta érlelés)", "6.39", None), ("013", "Mosogató", "4.70", None), ("014", "Mosószer raktár", "2.67", None),
    ("015", "Sütés", "18.11", "SB"), ("016", "Kemence (Pizza-Lab)", "11.76", "PL"),
    ("017", "Előkészítő műhely", "17.77", "KG"), ("018", "Előkészítő műhely", "18.90", "KG"),
    ("019", "Alapanyag raktár 1", "5.26", None), ("020", "Alapanyag raktár 2", "15.18", None),
    ("021", "Leveles műhely", "10.64", None), ("022", "Alapanyag raktár 4", "5.18", None),
    ("023", "Alapanyag raktár 5", "4.80", None), ("024", "Áruátvevő", "20.71", None), ("025", "Zöldség előkészítő", "2.72", None),
    ("026", "Hús előkészítő", "5.07", None),  # a 027 (2,20 m²) összevonva
    ("028", "Pizza előkészítő", "23.12", "KG"),
    ("029", "Kelesztő + sütő", "21.88", "SB"), ("030", "Csomagoló", "12.88", "KG"), ("031", "Gépészeti helyiség", "6.58", None),
    ("032", "Rekesz tároló", "4.77", None), ("033", "Rekeszmosó", "6.67", None),
]


class Command(BaseCommand):
    help = "Cégek, Pizza-Lab csatornák és csarnok helyiségek létrehozása (újrafuttatható)."

    def handle(self, **opts):
        pl, _ = Company.objects.get_or_create(short_name="Pizza-Lab", defaults={"name": "Pizza-Lab", "legal_name": "Pizza-Lab Kft"})
        sb, _ = Company.objects.get_or_create(short_name="Sebaj", defaults={"name": "Sebaj", "legal_name": "Tenke Gergő Kft"})
        for name, kind in [("Pizza Lab étterem", "restaurant"), ("Zsigmond Terasz", "restaurant"),
                           ("Fagyasztott – boltok", "reseller"), ("Fagyasztott – kiszállítás", "delivery")]:
            SalesChannel.objects.get_or_create(company=pl, name=name, defaults={"kind": kind})
        owners = {"PL": pl, "SB": sb, "KG": None, None: None}
        for code, name, area, owner in ROOMS:
            room, created = Room.objects.get_or_create(code=code, defaults={
                "name": name, "area_m2": Decimal(area), "company": owners[owner], "shared_production": owner == "KG"})
            if not created and room.area_m2 != Decimal(area):
                room.area_m2 = Decimal(area)  # csak a területet javítja, a beosztást nem
                room.save(update_fields=["area_m2"])
        self.stdout.write(self.style.SUCCESS("Alap adatok kész."))
