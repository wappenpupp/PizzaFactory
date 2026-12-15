"""HACCP kiinduló törzsadatok: határértékek, mérési pontok és takarítási-fertőtlenítési terv
a 2026-12-08-i zónarajz és a 2026-12-15-i helyiségnevek szerint. Csak üres táblát tölt fel, így a felületen
végzett módosításokat (törlés, átírás) a telepítő nem írja vissza."""

from decimal import Decimal

from django.core.management.base import BaseCommand

from core.models import Company, Room
from haccp.models import CleaningTask, CriticalLimit, MonitoredUnit

D = Decimal

# (cég: PL/SB/None, helyiség, név, típus, min, max, mérés/nap)
UNITS = [
    (None, "011", "Hűtőkamra – gombócok, készáru", "chiller", D("0"), D("4"), 2),
    (None, "011", "Fagyasztóláda – fagyasztott pizza, ravioli", "freezer", None, D("-18"), 2),
    (None, "012", "Hűtőkamra – tészta érlelés", "chiller", D("0"), D("4"), 2),
    ("SB", "029", "Retarder / hideg kelesztő", "proofer", D("2"), D("8"), 2),
    ("SB", "015", "Hűtő – vaj, tej, krémek, töltelékek", "chiller", D("0"), D("5"), 2),
    (None, "028", "Pizza előkészítő hűtő", "chiller", D("0"), D("4"), 2),
    (None, "020", "Alapanyag hűtő – tejtermék, sajt, hús", "chiller", D("0"), D("4"), 2),
    (None, "023", "Alapanyag fagyasztóláda", "freezer", None, D("-18"), 2),
    (None, None, "Tojás tárolás (alapanyag raktárban)", "chiller", D("5"), D("15"), 1),
    (None, "019", "Szárazáru raktárak (019, 022, 023)", "dry", None, D("25"), 1),
]

# (típus, név, min, max, max perc)
LIMITS = [
    ("heat", "kenyér, pékáru sütése", D("92"), None, None),
    ("heat", "pizza / taglio elősütése", D("75"), None, None),
    ("heat", "főzés (szósz, töltelék, krém)", D("75"), None, None),
    ("heat", "tészta / ravioli blansírozás", D("75"), None, None),
    ("cool", "visszahűtés sokkolóban", None, D("5"), 90),
    ("cool", "fagyasztás", None, D("-18"), 240),
    ("receiving", "hűtött áru (tej, tejtermék, hús)", None, D("5"), None),
    ("receiving", "friss sajt (mozzarella, ricotta)", None, D("4"), None),
    ("receiving", "fagyasztott áru", None, D("-18"), None),
    ("receiving", "tojás", D("5"), D("18"), None),
    ("receiving", "szárazáru (nincs hőmérséklet-határ)", None, None, None),
    ("calibration", "hőmérő ±1 °C", None, D("1"), None),
]

SAN = "tisztítás → öblítés → fertőtlenítés (engedélyezett biocid) → öblítés"
DET = "élelmiszeripari tisztítószer + fertőtlenítő"

# (cég, helyiség, felület, gyakoriság, módszer)
TASKS = [
    # közös tárolás (011, 012), sokkoló (028)
    ("PL", "016", "Kemence külső, sütőlapát, munkaasztal", "daily", "száraz kefe, majd nedves tisztítás; asztal: " + SAN),
    ("PL", "016", "Kemence belső tér, hamu / égéstermék", "weekly", "lehűlés után kefézés, porszívózás"),
    (None, "011", "Hűtőkamra padló, kilincs, polcok eleje", "daily", SAN),
    (None, "011", "Hűtőkamra / fagyasztóláda teljes takarítás (polcok, falak, tömítés)", "monthly", "kiürítés, " + SAN),
    (None, "012", "Hűtő belső tér, tömítés", "weekly", SAN),
    (None, "028", "Sokkoló belső tér, maghőmérő tüske", "shift", "minden használat után; tüske: alkoholos kendő"),
    # Sebaj
    ("SB", "015", "Munkaasztalok, gyúródeszkák, kések, kaparók", "daily", SAN),
    ("SB", "015", "Kemencék külső felülete, sütőlapok, tepsik", "daily", "kefe, nedves tisztítás"),
    ("SB", "015", "Kemencék belső tere, gőzfejlesztő", "weekly", "gyártói utasítás szerint"),
    ("SB", "029", "Kelesztő / retarder belső tér, rácsok", "weekly", SAN),
    ("SB", "029", "Kovász edények, szakajtók, kelesztő kosarak", "daily", "kiszárítás, kefézés; kosarak hetente fagyasztás"),
    (None, "030", "Csomagolóasztal, szeletelőgép", "daily", "szeletelő: szétszedés, " + SAN),
    (None, "030", "Csomagolóanyag-tároló polc", "weekly", "portalanítás"),
    # közös gyártótér
    (None, "017", "Dagasztógépek, osztó-gömbölyítő, asztalok", "daily", "allergénváltáskor is; " + SAN),
    (None, "018", "Dagasztógépek, gombócozó, asztalok, mérlegek", "daily", "allergénváltáskor is; " + SAN),
    (None, "028", "Tésztagép, ravioligép, főzőüst, munkaasztal", "daily", "szétszedés; " + SAN),
    (None, "028", "Szagelszívó ernyő, szűrők", "monthly", "zsírtalanítás, szűrő mosogatógépben"),
    (None, "017", "Padló, lefolyók (017, 018, 028)", "daily", "súrolás, lefolyó fertőtlenítés"),
    (None, "017", "Falak, ajtók, lámpák, polcok (017, 018, 028)", "weekly", SAN),
    # közös területek
    (None, "024", "Áruátvevő padló, mérleg, kocsik", "daily", SAN),
    (None, "019", "Alapanyag raktárak polcai, padló (019, 022, 023)", "weekly", "kiürítés soronként, FIFO ellenőrzés"),
    (None, "020", "Alapanyag hűtő teljes takarítás", "monthly", "kiürítés, " + SAN),
    (None, "025", "Zöldség előkészítő: asztal, mosogató, vágódeszkák", "daily", SAN),
    (None, "026", "Hús előkészítő: asztal, eszközök, hűtő (nyers hús után azonnal)", "daily", SAN),
    (None, "021", "Leveles műhely: laminálógép, munkaasztal", "daily", SAN),
    (None, "013", "Mosogató, mosogatógép, csepegtetők", "daily", "gép: gyártói program + vízkőmentesítés hetente"),
    (None, "033", "Rekeszmosó, rekeszek (032, 033)", "daily", SAN),
    (None, None, "Hulladéktároló (épületen kívül, a 028 mögött), edények", "daily", "ürítés, mosás, fertőtlenítés"),
    (None, "010", "Árukiadó / folyosó padló, ajtók", "daily", "felmosás " + DET),
    (None, "005", "Öltözők, mosdók, WC-k (005–008)", "daily", "kézmosó: szappan, papírtörlő, fertőtlenítő pótlása"),
    (None, "009", "Étkező, hűtő, mikró", "daily", DET),
    (None, "031", "Gépészet, kompresszor rácsok", "quarterly", "portalanítás"),
    (None, "010", "Rovarháló, rovarcsapda lámpák, ablakok", "monthly", "portalanítás, lap csere szerint"),
    (None, None, "Nagytakarítás – teljes üzem (falak, mennyezet, lámpatestek)", "yearly", SAN),
]


class Command(BaseCommand):
    help = "HACCP mérési pontok és takarítási terv feltöltése (csak üres táblába)."

    def handle(self, **opts):
        companies = {"PL": Company.objects.filter(short_name="Pizza-Lab").first(),
                     "SB": Company.objects.filter(short_name="Sebaj").first(), None: None}
        rooms = {r.code: r for r in Room.objects.all()}
        if not MonitoredUnit.objects.exists():
            for c, room, name, kind, lo, hi, n in UNITS:
                MonitoredUnit.objects.create(company=companies[c], room=rooms.get(room), name=name, kind=kind,
                                             min_c=lo, max_c=hi, checks_per_day=n)
            self.stdout.write(f"  mérési pont: {len(UNITS)}")
        if not CriticalLimit.objects.exists():
            for i, (kind, name, lo, hi, mins) in enumerate(LIMITS):
                CriticalLimit.objects.create(kind=kind, name=name, min_c=lo, max_c=hi, max_minutes=mins, position=i)
            self.stdout.write(f"  határérték: {len(LIMITS)}")
        if not CleaningTask.objects.exists():
            for i, (c, room, area, freq, method) in enumerate(TASKS):
                CleaningTask.objects.create(company=companies[c], room=rooms.get(room), area=area, frequency=freq,
                                            method=method, chemical=DET if "biocid" in method else "", position=i)
            self.stdout.write(f"  takarítási feladat: {len(TASKS)}")
        self.stdout.write(self.style.SUCCESS("HACCP alapadatok kész."))
