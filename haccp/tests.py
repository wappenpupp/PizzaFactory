import datetime

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from core.models import Company, UserProfile

from . import models as m
from .registry import LOGS


class HaccpTests(TestCase):
    def setUp(self):
        call_command("seed_base", verbosity=0)
        call_command("seed_haccp", verbosity=0)
        self.sebaj = Company.objects.get(short_name="Sebaj")
        self.pl = Company.objects.get(short_name="Pizza-Lab")
        self.boss = User.objects.create_superuser("boss", "", "x")
        self.gergo = User.objects.create_user("gergo", password="x")
        UserProfile.objects.create(user=self.gergo, company=self.sebaj)

    def test_room_zones(self):
        from core.models import Room
        z = {r.code: (r.company.short_name if r.company else None, r.shared_production) for r in Room.objects.all()}
        self.assertEqual(z["015"], ("Sebaj", False))
        self.assertEqual(z["016"], ("Pizza-Lab", False))
        self.assertEqual(z["028"], (None, True))
        self.assertEqual(z["017"], (None, True))
        self.assertEqual(z["011"], (None, False))
        self.assertEqual(z["030"], (None, True))

    def test_all_pages_render(self):
        self.client.force_login(self.boss)
        for url in ["/haccp/", "/haccp/homerseklet/", "/haccp/takaritas/", "/haccp/allergenek/Sebaj/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for spec in LOGS:
            self.assertEqual(self.client.get(f"/haccp/naplo/{spec.slug}/").status_code, 200, spec.slug)
            self.assertEqual(self.client.get(f"/haccp/naplo/{spec.slug}/uj/").status_code, 200, spec.slug)

    def test_login_required(self):
        self.assertEqual(self.client.get("/haccp/").status_code, 302)

    def test_temp_sheet_requires_action_out_of_limits(self):
        self.client.force_login(self.gergo)
        unit = m.MonitoredUnit.objects.filter(company=self.sebaj, max_c=5).first()
        r = self.client.post("/haccp/homerseklet/", {f"u{unit.pk}": "9,5"})
        self.assertContains(r, "határon kívül")
        self.assertFalse(m.TemperatureReading.objects.exists())
        self.client.post("/haccp/homerseklet/", {f"u{unit.pk}": "9,5", f"a{unit.pk}": "áru áttéve, szerviz hívva"})
        rd = m.TemperatureReading.objects.get()
        self.assertFalse(rd.ok)
        self.assertEqual(rd.recorded_by, self.gergo)
        self.assertEqual(rd.company, self.sebaj)

    def test_scoping(self):
        from core.models import Room
        m.MonitoredUnit.objects.create(company=self.pl, room=Room.objects.get(code="016"), name="Kemence melletti hűtő",
                                       kind="chiller", max_c=4)
        self.client.force_login(self.gergo)
        page = self.client.get("/haccp/homerseklet/").content.decode()
        self.assertIn("Retarder", page)  # Sebaj
        self.assertIn("Alapanyag hűtő", page)  # közös
        self.assertIn("gombócok", page)  # 011: 2026-12-15 óta közös tárolás
        self.assertNotIn("Kemence melletti", page)  # Pizza-Lab
        self.assertEqual(self.client.get("/haccp/allergenek/Pizza-Lab/").status_code, 404)

    def test_cleaning_sheet_marks_done(self):
        self.client.force_login(self.gergo)
        task = m.CleaningTask.objects.filter(company=self.sebaj, frequency="daily").first()
        self.client.post("/haccp/takaritas/", {f"t{task.pk}": "1"})
        self.assertTrue(task.records.filter(done=True, date=datetime.date.today()).exists())

    def test_ccp_form_flags_deviation(self):
        self.client.force_login(self.boss)
        cook = m.CriticalLimit.objects.get(kind="heat", name__startswith="főzés")
        data = {"date": "2026-12-12", "process": cook.pk, "product_text": "Paradicsomszósz", "core_temp_c": "65",
                "company": ""}
        r = self.client.post("/haccp/naplo/hokezeles/uj/", data)
        self.assertContains(r, "írd be, mit tettél")
        data["corrective_action"] = "tovább főzve 80 °C-ig"
        r = self.client.post("/haccp/naplo/hokezeles/uj/", data)
        self.assertEqual(r.status_code, 302)
        self.assertFalse(m.HeatTreatmentRecord.objects.get().ok)

    def test_verification_kind_fixed(self):
        self.client.force_login(self.gergo)
        r = self.client.post("/haccp/naplo/heti-ellenorzes/uj/", {"date": "2026-12-12", "kind": "weekly",
                                                                   "company": self.sebaj.pk, "result_ok": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(m.Verification.objects.get().kind, "weekly")

    def test_fill_allergens(self):
        from core.models import Ingredient
        a = Ingredient.objects.create(company=self.sebaj, name="Mantler700", category="Liszt")
        b = Ingredient.objects.create(company=self.sebaj, name="Szerecsendió", category="Fűszer")
        c = Ingredient.objects.create(company=self.sebaj, name="Vaj", category="Tejtermék", allergens="7, 99")
        call_command("fill_allergens", verbosity=0)
        for x in (a, b, c):
            x.refresh_from_db()
        self.assertEqual((a.allergens, b.allergens, c.allergens), ("1", "-", "7, 99"))

    def test_limits_editable(self):
        lim = m.CriticalLimit.objects.get(kind="heat", name__startswith="főzés")
        lim.min_c = 60
        lim.save()
        r = m.HeatTreatmentRecord.objects.create(process=lim, product_text="x", core_temp_c=65)
        self.assertTrue(r.ok)
        cool = m.CriticalLimit.objects.get(kind="cool", name="fagyasztás")
        rec = m.CoolingRecord.objects.create(mode=cool, product_text="pizza", start_time=datetime.time(10, 0), start_temp_c=20,
                                             end_time=datetime.time(15, 0), end_temp_c=-20)
        self.assertFalse(rec.ok)  # 300 perc > 240

    def test_every_product_selectable(self):
        from core.models import Product
        pl_prod = Product.objects.create(company=self.pl, name="Ravioli spenótos")
        sb_prod = Product.objects.create(company=self.sebaj, name="Paraszt kenyér")
        self.client.force_login(self.gergo)
        page = self.client.get("/haccp/naplo/tetel/uj/").content.decode()
        self.assertIn("Ravioli spenótos", page)
        self.assertIn("Paraszt kenyér", page)

    def test_custom_log(self):
        log = m.CustomLog.objects.create(name="Fritőz olajcsere", period="week")
        temp = m.CustomField.objects.create(log=log, label="Olaj hőfok", kind="temp", max_value=180)
        prod = m.CustomField.objects.create(log=log, label="Termék", kind="product")
        ok = m.CustomField.objects.create(log=log, label="Szűrő tiszta", kind="bool")
        from core.models import Product
        p = Product.objects.create(company=self.pl, name="Taglio")
        self.client.force_login(self.gergo)
        self.assertEqual(self.client.get("/haccp/").status_code, 200)
        self.assertContains(self.client.get(f"/haccp/sajat/{log.pk}/uj/"), "Olaj hőfok")
        r = self.client.post(f"/haccp/sajat/{log.pk}/uj/", {"date": "2026-12-12", temp.key: "190", prod.key: p.pk,
                                                           ok.key: "on"})
        self.assertContains(r, "Határon kívüli")
        r = self.client.post(f"/haccp/sajat/{log.pk}/uj/", {"date": "2026-12-12", temp.key: "190", prod.key: p.pk,
                                                           ok.key: "on", "corrective_action": "olaj cserélve"})
        self.assertEqual(r.status_code, 302)
        e = m.CustomEntry.objects.get()
        self.assertFalse(e.ok)
        self.assertEqual(e.values[str(prod.pk)], "Pizza-Lab · Taglio")
        self.assertContains(self.client.get(f"/haccp/sajat/{log.pk}/?honap=2026-12"), "olaj cserélve")
