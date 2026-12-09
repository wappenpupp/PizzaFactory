"""Helyiségbeosztás a 2026-12-08-i zónarajz szerint (Gábor döntése, 2026-12-08/09):
Pizza-Lab 011, 012, 016 · Sebaj 015, 029, 030 · közös gyártótér 017, 018, 028 · minden más közös."""

from django.db import migrations

OWN = {"011": "Pizza-Lab", "012": "Pizza-Lab", "016": "Pizza-Lab", "015": "Sebaj", "029": "Sebaj", "030": "Sebaj"}
SHARED_PROD = {"017", "018", "028"}
NAMES = {"010": "Árukiadó / folyosó", "011": "Készáru raktár (hűtőkamra)", "012": "Hűtő (sokkoló)",
         "015": "Pékség, 2 kemence", "016": "Kemence (Pizza-Lab)", "017": "Dagasztó-gombócozó",
         "018": "Dagasztó-gombócozó", "028": "Közös konyha, friss tészta"}


def forward(apps, schema_editor):
    Room = apps.get_model("core", "Room")
    Company = apps.get_model("core", "Company")
    companies = {c.short_name: c for c in Company.objects.all()}
    for room in Room.objects.all():
        room.company = companies.get(OWN.get(room.code))
        room.shared_production = room.code in SHARED_PROD
        room.name = NAMES.get(room.code, room.name)
        room.save(update_fields=["company", "shared_production", "name"])


class Migration(migrations.Migration):
    dependencies = [("core", "0009_room_shared_production")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
