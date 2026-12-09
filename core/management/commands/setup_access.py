"""Jogosultsági csoport létrehozása: "Munkatárs" – minden belső adatot kezelhet,
de a cégéhez kötött felhasználó csak a saját cége sorait látja (lásd core/admin.py)."""

from django.contrib.auth.models import Group, Permission
from django.db.models import Q
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'A "Munkatárs" csoport létrehozása / frissítése.'

    def handle(self, **opts):
        group, _ = Group.objects.get_or_create(name="Munkatárs")
        perms = Permission.objects.filter(content_type__app_label="core").exclude(content_type__model__in=["company", "userprofile"])
        # HACCP: a naplókat rögzíthetik és nézhetik, de nem javíthatják/törölhetik (visszakövethetőség);
        # a mérési pontokat és a takarítási tervet szerkeszthetik.
        haccp = Permission.objects.filter(content_type__app_label="haccp").filter(
            Q(codename__startswith="view_") | Q(codename__startswith="add_")
            | Q(content_type__model__in=["monitoredunit", "cleaningtask", "criticallimit", "customlog", "customfield"]))
        group.permissions.set(list(perms) + list(haccp))
        self.stdout.write(self.style.SUCCESS(f"Munkatárs csoport: {perms.count() + haccp.count()} jogosultság."))
