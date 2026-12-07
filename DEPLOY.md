# Telepítés – PythonAnywhere (EU szerver)

A kód publikus repóban van, de **üzleti adat nincs benne**: a Sebaj üzleti terv és a
valós számok csak a szerveren lévő adatbázisba kerülnek.

## 1. Fiók
Regisztráció: https://eu.pythonanywhere.com (EU adatközpont). Ingyenes fiókkal is működik,
de havonta egyszer meg kell nyomni a „Run until 1 month from today” gombot a Web fülön.

## 2. Kód és csomagok (Bash console)
```bash
git clone -b claude/project-thread-dnbl2d https://github.com/wappenpupp/PizzaFactory.git
cd PizzaFactory
python3.13 -m venv ~/.venvs/pf && source ~/.venvs/pf/bin/activate
pip install -r requirements.txt
```

## 3. Beállítások
`~/.pf.env` fájl:
```
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<hosszú véletlen szöveg>
DJANGO_ALLOWED_HOSTS=<felhasználónév>.eu.pythonanywhere.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://<felhasználónév>.eu.pythonanywhere.com
DJANGO_DB_PATH=/home/<felhasználónév>/pf-data/db.sqlite3
```
```bash
mkdir -p ~/pf-data && set -a && source ~/.pf.env && set +a
python manage.py migrate && python manage.py collectstatic --noinput
python manage.py seed_base && python manage.py setup_access
python manage.py import_sebaj_plan ~/pf-data/sebaj-uzleti-terv.xlsx   # a fájlt a Files fülön kell feltölteni
python manage.py createsuperuser
```

## 4. Web app
Web fül → Add a new web app → Manual configuration (Python 3.13).
- Virtualenv: `~/.venvs/pf`
- Static files: URL `/static/` → `/home/<felhasználónév>/PizzaFactory/staticfiles`
- WSGI fájl:
```python
import os, sys
path = "/home/<felhasználónév>/PizzaFactory"
sys.path.insert(0, path)
for line in open("/home/<felhasználónév>/.pf.env"):
    if "=" in line:
        k, v = line.strip().split("=", 1)
        os.environ[k] = v
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```
- Force HTTPS: bekapcsolva. Reload.

## 5. Felhasználók
Admin → Felhasználók → új felhasználó: „Személyzeti státusz” bepipálva, csoport: **Munkatárs**,
alul a „cég” mezőben a cége (Sebaj vagy Pizza-Lab). Cég nélkül mindkét cég adatait látja.
A cégéhez kötött felhasználó csak a saját termékeit, költségeit, gyártását látja;
a helyiségeket és a közös költség elszámolást mindenki látja, de csak a vezető szerkeszti.

## Frissítés
```bash
cd ~/PizzaFactory && git pull && source ~/.venvs/pf/bin/activate && set -a && source ~/.pf.env && set +a
pip install -r requirements.txt && python manage.py migrate && python manage.py collectstatic --noinput
```
majd Web fül → Reload.
