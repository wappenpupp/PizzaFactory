#!/bin/bash
# PythonAnywhere telepítő / frissítő. Futtatás a Bash konzolban:
#   bash PizzaFactory/deploy/pythonanywhere_setup.sh
# Újrafuttatható: frissít, a meglévő adatokat nem törli.
set -e
PYVER="${PYVER:-3.13}"
U="$(whoami | tr "[:upper:]" "[:lower:]")"
HOSTNAME="${U}.eu.pythonanywhere.com"
APP="$HOME/PizzaFactory"  # HOME a valódi (nagybetűs) felhasználónévvel
DATA="$HOME/pf-data"
VENV="$HOME/.venvs/pf"
ENVFILE="$HOME/.pf.env"

echo "== Kód frissítése"
cd "$APP" && git pull -q

echo "== Python környezet ($PYVER)"
[ -d "$VENV" ] || python$PYVER -m venv "$VENV"
source "$VENV/bin/activate"
pip install -q -r "$APP/requirements.txt"

echo "== Beállítások"
mkdir -p "$DATA"
if [ ! -f "$ENVFILE" ]; then
  SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
  cat > "$ENVFILE" <<ENV
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=$SECRET
DJANGO_ALLOWED_HOSTS=$HOSTNAME
DJANGO_CSRF_TRUSTED_ORIGINS=https://$HOSTNAME
DJANGO_DB_PATH=$DATA/db.sqlite3
ENV
  chmod 600 "$ENVFILE"
fi
grep -q DJANGO_MEDIA_ROOT "$ENVFILE" || echo "DJANGO_MEDIA_ROOT=$DATA/media" >> "$ENVFILE"
mkdir -p "$DATA/media"; chmod 700 "$DATA/media"
set -a; source "$ENVFILE"; set +a

echo "== Adatbázis"
cd "$APP"
python manage.py migrate -v0
python manage.py collectstatic --noinput -v0
python manage.py seed_base
python manage.py setup_access
python manage.py seed_haccp
XLSX="$(ls "$DATA"/*terv*.xlsx 2>/dev/null | head -1 || true)"
if [ -n "$XLSX" ]; then
  python manage.py import_sebaj_plan "$XLSX"
else
  echo "   (Sebaj üzleti terv nincs feltöltve a $DATA mappába – kihagyva)"
fi

PLX="$(ls "$DATA"/PizzaLab_receptura*.xlsx 2>/dev/null | head -1 || true)"
if [ -n "$PLX" ]; then
  python manage.py import_pizzalab_recipes "$PLX" | head -1
fi

python manage.py fill_allergens

echo "== WSGI fájl"
WSGI="/var/www/${U}_eu_pythonanywhere_com_wsgi.py"
cat > "$WSGI" <<PY
import os, sys
sys.path.insert(0, "$APP")
for line in open("$ENVFILE"):
    if "=" in line:
        k, v = line.strip().split("=", 1)
        os.environ[k] = v
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
PY
touch "$WSGI"

if ! python manage.py shell -c "from django.contrib.auth.models import User; import sys; sys.exit(0 if User.objects.filter(is_superuser=True).exists() else 1)"; then
  echo "== Vezetői (admin) felhasználó létrehozása"
  python manage.py createsuperuser
fi

echo
echo "KÉSZ. A Web fülön állítsd be (csak először):"
echo "  Virtualenv:    $VENV"
echo "  Static files:  URL /static/   Directory $APP/staticfiles"
echo "  Force HTTPS:   Enabled"
echo "majd nyomd meg a zöld Reload gombot. Cím: https://$HOSTNAME"
