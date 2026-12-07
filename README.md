# PizzaFactory – belső rendszer

Belső nyilvántartás a bajai csarnokhoz, ahol két cég dolgozik:
**Pizza-Lab Kft** (központi előkészítés a Pizza Lab étteremnek és a Zsigmond Terasznak)
és **Sebaj** (Tenke Gergő Kft, kovászos pékség).

## Mit tud most (v0.1)

- **Törzsadatok** (Django admin, `/admin/`): cégek, vevők/értékesítési csatornák, termékek
  csatornánkénti árral, alapanyagok, receptúra (→ anyagköltség/db), gépek, helyiségek, beruházások.
- **Havi terv cégenként** (`/terv/Sebaj/`): értékesítési terv × ár → havi bevétel,
  szemben a min/átlag/max költséggel.
- **Közös költség elszámolás** (`/elszamolas/ÉÉÉÉ/HH/`): bérleti díj, rezsi stb. szétosztása
  a két cég között a használt m² arányában vagy fix arányban.
- **Napi gyártás** és **mérőállás** rögzítése (az elszámolás következő lépéséhez).

## Indítás helyben

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_base                       # cégek, csatornák, csarnok helyiségek
python manage.py import_sebaj_plan "Részletes üzleti tervexc.xlsx"   # Sebaj üzleti terv
python manage.py createsuperuser
python manage.py runserver
```

Az üzleti terv és minden bér/ár adat **nincs a repóban** (a repó publikus) – az Excel fájlt
helyben kell megadni az import parancsnak. Az import újrafuttatható, nem duplikál.

## Tesztek

```bash
python manage.py test
```
