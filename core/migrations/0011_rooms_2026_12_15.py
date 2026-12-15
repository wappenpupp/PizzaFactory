"""Helyiségek a 2026-12-15-i alaprajz szerint (Gábor):
012 hűtőkamra (tészta érlelés), 015 sütés, 017/018 előkészítő műhely, 021 leveles műhely,
025 zöldség előkészítő, 026 hús előkészítő, 028 pizza előkészítő; a 027 a 026 része lett.
Sokkoló a 028-ban; fagyasztóláda: alapanyag a 023-ban, késztermék a 011-ben.
Beosztás: a 011 és 012 közös tárolás, a 030 közös gyártótér lett (a többi marad). A HACCP kiinduló adatai közül csak a
seedben szereplő, változatlan nevű tételeket írja át; a felületen átírtakat nem bántja."""

from decimal import Decimal

from django.db import migrations

NAMES = {"012": "Hűtőkamra (tészta érlelés)", "015": "Sütés", "017": "Előkészítő műhely",
         "018": "Előkészítő műhely", "021": "Leveles műhely", "025": "Zöldség előkészítő",
         "026": "Hús előkészítő", "028": "Pizza előkészítő"}

SAN = "tisztítás → öblítés → fertőtlenítés (engedélyezett biocid) → öblítés"
DET = "élelmiszeripari tisztítószer + fertőtlenítő"

# (régi név, új név, új helyiség: kód | None = nincs | "keep")
UNITS = [
    ("Hűtő – töltelékek, feltétek", "Hűtőkamra – tészta érlelés", "keep"),
    ("Közös konyha hűtő – friss tészta, töltelék", "Pizza előkészítő hűtő", "keep"),
    ("Alapanyag fagyasztó", "Alapanyag fagyasztóláda", "023"),
    ("Fagyasztó – fagyasztott pizza, ravioli", "Fagyasztóláda – fagyasztott pizza, ravioli", "keep"),
    ("Tojás raktár", "Tojás tárolás (alapanyag raktárban)", None),
    ("Szárazáru raktárak (019–023)", "Szárazáru raktárak (019, 022, 023)", "keep"),
]
TASKS = [
    ("Tojás raktár, tojásmosó (025, 026)", "Zöldség előkészítő: asztal, mosogató, vágódeszkák", "025"),
    ("Hulladéktároló, edények", "Hulladéktároló (épületen kívül, a 028 mögött), edények", None),
    ("Sokkoló belső tér, maghőmérő tüske", "Sokkoló belső tér, maghőmérő tüske", "028"),
    ("Hűtőkamra / fagyasztó teljes takarítás (polcok, falak, tömítés)", "Hűtőkamra / fagyasztóláda teljes takarítás (polcok, falak, tömítés)", "keep"),
    ("Alapanyag raktárak polcai, padló (019–023)", "Alapanyag raktárak polcai, padló (019, 022, 023)", "keep"),
]
NEW_TASKS = [("026", "Hús előkészítő: asztal, eszközök, hűtő (nyers hús után azonnal)"),
             ("021", "Leveles műhely: laminálógép, munkaasztal")]


def forward(apps, schema_editor):
    Room = apps.get_model("core", "Room")
    Equipment = apps.get_model("core", "Equipment")
    MonitoredUnit = apps.get_model("haccp", "MonitoredUnit")
    CleaningTask = apps.get_model("haccp", "CleaningTask")
    rooms = {r.code: r for r in Room.objects.all()}
    if not rooms:
        return  # új adatbázis: a seed_base már az új neveket írja be
    for code, name in NAMES.items():
        if code in rooms:
            rooms[code].name = name
            rooms[code].save(update_fields=["name"])
    for code, shared in [("011", False), ("012", False), ("030", True)]:
        if code in rooms:
            rooms[code].company, rooms[code].shared_production = None, shared
            rooms[code].save(update_fields=["company", "shared_production"])
    # a közössé vált helyiségek HACCP tételei is közösek (a sokkoló a 028-ban van)
    for model in (MonitoredUnit, CleaningTask):
        model.objects.filter(room__code__in=["011", "012", "030"]).update(company=None)
    r26, r27 = rooms.get("026"), rooms.get("027")
    if r26 and r27:
        for model in (Equipment, MonitoredUnit, CleaningTask):
            model.objects.filter(room=r27).update(room=r26)
        r26.area_m2 = r26.area_m2 + r27.area_m2
        r26.save(update_fields=["area_m2"])
        r27.delete()
    elif r26:
        r26.area_m2 = Decimal("5.07")
        r26.save(update_fields=["area_m2"])

    def target(cur, code):
        return cur if code == "keep" else rooms.get(code) if code else None

    for old, new, code in UNITS:
        for u in MonitoredUnit.objects.filter(name=old):
            u.name, u.room = new, target(u.room, code)
            u.save(update_fields=["name", "room"])
    for old, new, code in TASKS:
        for t in CleaningTask.objects.filter(area=old):
            t.area, t.room = new, target(t.room, code)
            if code == "028":
                t.company = None
            t.save(update_fields=["area", "room", "company"])
    if CleaningTask.objects.exists():
        pos = max(CleaningTask.objects.values_list("position", flat=True)) + 1
        for i, (code, area) in enumerate(NEW_TASKS):
            if code in rooms and not CleaningTask.objects.filter(area=area).exists():
                CleaningTask.objects.create(room=rooms[code], area=area, frequency="daily", method=SAN,
                                            chemical=DET, position=pos + i)


class Migration(migrations.Migration):
    dependencies = [("core", "0010_room_zones_2026_12_08"), ("haccp", "0001_initial")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
