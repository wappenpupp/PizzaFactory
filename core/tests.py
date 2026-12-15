import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from .models import ChannelPrice, Company, CostItem, Product, SalesChannel, SalesPlan, SharedCost
from .reports import monthly_plan, shared_cost_split


class ReportTests(TestCase):
    def setUp(self):
        call_command("seed_base", verbosity=0)
        self.sebaj = Company.objects.get(short_name="Sebaj")
        self.pl = Company.objects.get(short_name="Pizza-Lab")

    def test_monthly_plan(self):
        shop = SalesChannel.objects.create(company=self.sebaj, name="Bolt", kind="shop")
        bread = Product.objects.create(company=self.sebaj, name="Kenyér", net_price=1000)
        ChannelPrice.objects.create(product=bread, channel=shop, net_price=1500)
        SalesPlan.objects.create(product=bread, channel=shop, weekday=2, quantity=10)
        SalesPlan.objects.create(product=bread, channel=shop, weekday=3, quantity=10)
        CostItem.objects.create(company=self.sebaj, name="Bérlet", kind="fixed",
                                monthly_min=100000, monthly_avg=100000, monthly_max=100000)
        plan = monthly_plan(self.sebaj)
        self.assertEqual(plan["channels"][0]["weekly"], Decimal(30000))
        self.assertEqual(plan["revenue"], Decimal(129900))
        self.assertEqual(plan["result"]["avg"], Decimal(29900))

    def test_shared_cost_split_sums_to_total(self):
        month = datetime.date(2027, 1, 1)
        SharedCost.objects.create(month=month, name="Bérleti díj", amount=1000000, key="area")
        SharedCost.objects.create(month=month, name="Internet", amount=10000, key="fixed", fixed_share_pizzalab=50)
        r = shared_cost_split(month)
        self.assertEqual(r["lines"][1]["parts"][self.pl], 5000)
        self.assertAlmostEqual(float(sum(r["totals"].values())), 1010000, delta=2)

    def test_shared_cost_invoice_requires_login(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            cost = SharedCost.objects.create(month=datetime.date(2027, 3, 1), name="Villany", amount=1000,
                                             invoice=SimpleUploadedFile("szamla.pdf", b"%PDF-1.4 x"))
            url = cost.get_invoice_url()
            self.assertEqual(self.client.get(url).status_code, 302)
            User.objects.create_user("u", "", "pw")
            self.client.login(username="u", password="pw")
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 x")
            r.close()

    def test_shared_cost_payer_and_later(self):
        month = datetime.date(2027, 2, 1)
        SharedCost.objects.create(month=month, name="Gáz", amount=40000, paid_by="pizzalab", key="sebaj")
        SharedCost.objects.create(month=month, name="Takarítás", amount=7000, paid_by="sebaj", key="later")
        r = shared_cost_split(month)
        self.assertEqual(len(r["lines"]), 1)
        self.assertEqual(r["lines"][0]["parts"][self.sebaj], 40000)
        self.assertEqual(r["lines"][0]["parts"][self.pl], 0)
        self.assertEqual(r["pending_total"], 7000)
        self.assertEqual(r["balance"][self.pl]["diff"], 40000)
        self.assertEqual(r["balance"][self.sebaj]["diff"], -40000)

    def test_pages_render(self):
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        SharedCost.objects.create(month=datetime.date(2027, 1, 1), name="Víz", amount=30000, paid_by="sebaj")
        SharedCost.objects.create(month=datetime.date(2027, 1, 1), name="Szemét", amount=5000, key="later")
        for url in ["/", "/terv/Sebaj/", "/elszamolas/2027/1/", "/admin/core/product/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)


class AccessTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group

        from .models import UserProfile
        call_command("seed_base", verbosity=0)
        call_command("setup_access", verbosity=0)
        self.sebaj = Company.objects.get(short_name="Sebaj")
        self.pl = Company.objects.get(short_name="Pizza-Lab")
        Product.objects.create(company=self.sebaj, name="Kenyér")
        Product.objects.create(company=self.pl, name="Pizza gombóc")
        self.user = User.objects.create_user("gergo", password="pw", is_staff=True)
        self.user.groups.add(Group.objects.get(name="Munkatárs"))
        UserProfile.objects.create(user=self.user, company=self.sebaj)
        self.client.login(username="gergo", password="pw")

    def test_sees_only_own_products(self):
        html = self.client.get("/admin/core/product/").content.decode()
        self.assertIn("Kenyér", html)
        self.assertNotIn("Pizza gombóc", html)

    def test_cannot_open_other_company_plan(self):
        self.assertEqual(self.client.get("/terv/Sebaj/").status_code, 200)
        self.assertEqual(self.client.get("/terv/Pizza-Lab/").status_code, 404)

    def test_shared_rooms_read_only(self):
        self.assertEqual(self.client.get("/admin/core/room/").status_code, 200)
        self.assertEqual(self.client.get("/admin/core/room/add/").status_code, 403)


class ProductionTests(TestCase):
    def setUp(self):
        call_command("seed_base", verbosity=0)
        self.sebaj = Company.objects.get(short_name="Sebaj")

    def test_recipe_cost_and_bake_list(self):
        from .models import Customer, Ingredient, Order, OrderLine, Recipe, RecipeItem
        from .reports import bake_list
        bread = Product.objects.create(company=self.sebaj, name="Paraszt kenyér")
        flour = Ingredient.objects.create(company=self.sebaj, name="Mantler700", unit_price=400)
        recipe = Recipe.objects.create(company=self.sebaj, name="Paraszt", product=bread, weight_g=1000)
        RecipeItem.objects.create(recipe=recipe, name="M700", ingredient=flour, grams=500)  # árlistából: 200 Ft
        RecipeItem.objects.create(recipe=recipe, name="Só", grams=10, price_per_kg=200)      # saját ár: 2 Ft
        RecipeItem.objects.create(recipe=recipe, name="Víz", grams=400)                       # ár nélkül: 0
        self.assertEqual(recipe.cost_per_piece, Decimal("202.0"))
        self.assertEqual(bread.material_cost, Decimal("202.0"))
        day = datetime.date(2026, 12, 12)
        for name, qty in [("Anna", 2), ("Béla", Decimal("0.5"))]:
            order = Order.objects.create(company=self.sebaj, date=day, customer=Customer.objects.create(company=self.sebaj, name=name))
            OrderLine.objects.create(order=order, product=bread, quantity=qty)
        result = bake_list(self.sebaj, day)
        self.assertEqual(result["rows"][0]["qty"], Decimal("2.5"))
        self.assertEqual(result["total_cost"], Decimal("505.00"))
        self.assertEqual(dict(result["needs"])["Mantler700"], Decimal("1.250"))
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        self.assertEqual(self.client.get("/sutes/Sebaj/2026-12-12/").status_code, 200)
        self.assertEqual(self.client.get("/admin/core/recipe/%d/change/" % recipe.pk).status_code, 200)


class LegalFolderTests(TestCase):
    def setUp(self):
        import tempfile

        from django.contrib.auth.models import Group
        from django.core.files.base import ContentFile
        from django.test import override_settings

        from .models import LegalDocument, UserProfile
        self.tmp = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.tmp.name)
        self.override.enable()
        call_command("seed_base", verbosity=0)
        call_command("setup_access", verbosity=0)
        sebaj = Company.objects.get(short_name="Sebaj")
        pl = Company.objects.get(short_name="Pizza-Lab")
        self.shared = LegalDocument(title="Műszaki leírás", category="technical")
        self.shared.file.save("leiras.pdf", ContentFile(b"%PDF-1.4 kozos"))
        self.other = LegalDocument(title="Pizza-Lab bérleti szerződés", category="contract", company=pl)
        self.other.file.save("berlet.pdf", ContentFile(b"%PDF-1.4 pl"))
        user = User.objects.create_user("gergo", password="pw", is_staff=True)
        user.groups.add(Group.objects.get(name="Munkatárs"))
        UserProfile.objects.create(user=user, company=sebaj)

    def tearDown(self):
        self.override.disable()
        self.tmp.cleanup()

    def test_login_required(self):
        r = self.client.get(f"/jogi/{self.shared.pk}/")
        self.assertEqual(r.status_code, 302)

    def test_company_user_sees_shared_not_other(self):
        self.client.login(username="gergo", password="pw")
        r = self.client.get(f"/jogi/{self.shared.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 kozos")
        self.assertEqual(self.client.get(f"/jogi/{self.other.pk}/").status_code, 404)
        html = self.client.get("/jogi/").content.decode()
        self.assertIn("Műszaki leírás", html)
        self.assertNotIn("bérleti", html)
        self.assertEqual(self.client.get("/admin/core/legaldocument/add/").status_code, 200)

    def test_floor_plan_tab_shows_latest(self):
        import datetime

        from django.core.files.base import ContentFile

        from .models import LegalDocument
        old = LegalDocument(title="Alaprajz 12-08", category="floor_plan", document_date=datetime.date(2026, 12, 8))
        old.file.save("alaprajz_old.pdf", ContentFile(b"%PDF-1.4 old"))
        new = LegalDocument(title="Alaprajz 12-15", category="floor_plan", document_date=datetime.date(2026, 12, 15))
        new.file.save("alaprajz_new.pdf", ContentFile(b"%PDF-1.4 new"))
        self.client.login(username="gergo", password="pw")
        html = self.client.get("/jogi/helyisegbeosztas/").content.decode()
        self.assertIn(f'<iframe src="/jogi/{new.pk}/"', html)
        self.assertIn("Korábbi változatok", html)
        self.assertIn("Hús előkészítő", html)  # a CRM helyiséglistája
        self.assertNotIn("Alaprajz 12-15", self.client.get("/jogi/").content.decode())
        r = self.client.get("/jogi/helyisegbeosztas/legujabb/")
        self.assertRedirects(r, f"/jogi/{new.pk}/", fetch_redirect_response=False)
        self.assertEqual(self.client.get(f"/jogi/{new.pk}/").headers["X-Frame-Options"], "SAMEORIGIN")

    def test_files_not_under_static(self):
        self.assertFalse(self.shared.file.url.startswith("/static/"))


class PizzaLabImportTests(TestCase):
    def test_import_costs_and_allergens(self):
        import tempfile

        import openpyxl

        from .models import Recipe
        call_command("seed_base", verbosity=0)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Receptúrák"
        ws.append(["Pizza-Lab receptúra"])
        ws.append(["megjegyzés"])
        ws.append(["Kategória", "Termék", "Bruttó ár (Ft)", "Alapanyag", "Mennyiség", "Egység"])
        for ing, q, u in [("pizzatészta adag", 1, "db"), ("fior di latte", 80, "g"), ("olívaolaj", 4, "cl")]:
            ws.append(["Pizza", "MARGHERITA", 3150, ing, q, u] + [None] * 8 + [400, None, 350])
        al = wb.create_sheet("Alapanyagok")
        al.append(["Alapanyag", "Receptúra egység", "Beszerzési egység", "Ár", "x", "y", "Allergének", "Megj."])
        al.append(["fior di latte", "g", "kg", 2200, 2.2, 1, "7", None])
        al.append(["olívaolaj", "cl", "l", 3000, 30, 1, None, None])
        al.append(["pizzatészta adag", "db", "db", 77, 77, 1, "1", None])
        t = wb.create_sheet("Tészta")
        t.append(["Pizza-Lab receptúra – pizzatészta"])
        t.append(["Gombóc tömeg (g)", 260])
        t.append(["Összetevő", "Sütő-%", "Mennyiség (g)", "Ár", "Költség"])
        t.append(["Liszt", 1, 160, 450, 72])
        t.append(["Víz", 0.625, 100, 0, 0])
        with tempfile.NamedTemporaryFile(suffix=".xlsx") as f:
            wb.save(f.name)
            call_command("import_pizzalab_recipes", f.name, verbosity=0, stdout=open("/dev/null", "w"))
            call_command("import_pizzalab_recipes", f.name, verbosity=0, stdout=open("/dev/null", "w"))
        recipe = Recipe.objects.get(name="Margherita")
        # tészta 72 Ft + fior di latte 176 Ft + olaj 120 Ft
        self.assertEqual(recipe.cost_per_piece, Decimal("368.0"))
        self.assertEqual(recipe.allergens, "1, 7")
        self.assertEqual(recipe.product.channel_prices.get(channel__name="Zsigmond Terasz").net_price, Decimal("3000.00"))
        self.assertEqual(Recipe.objects.filter(name="Margherita").count(), 1)


def _make_pdf(lines):
    import io
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


class InvoiceAutofillTests(TestCase):
    LINES = ["SZAMLA", "Elado: Pelda Energia Kft.", "Vevo: Pizza-Lab Kft", "Szamlaszam: PE-2027/00123",
             "Szamla kelte: 2027.02.03", "Teljesites datuma: 2027.01.31", "Netto osszesen: 123 456 Ft",
             "AFA 27%: 33 333 Ft", "Fizetendo osszeg: 156 789 Ft"]

    def test_parse(self):
        import io
        from .invoice_parse import parse_invoice_text, pdf_text
        info = parse_invoice_text(pdf_text(io.BytesIO(_make_pdf(self.LINES))))
        self.assertEqual(info["date"], datetime.date(2027, 1, 31))
        self.assertEqual(info["net"], 123456)
        self.assertEqual(info["gross"], 156789)
        self.assertEqual(info["number"], "PE-2027/00123")
        self.assertEqual(info["supplier"], "Pelda Energia Kft.")

    def test_admin_upload_fills_fields(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            pdf = SimpleUploadedFile("villany.pdf", _make_pdf(self.LINES), content_type="application/pdf")
            r = self.client.post("/admin/core/sharedcost/add/", {
                "invoice": pdf, "autofill": "on", "month": "", "name": "", "amount": "",
                "paid_by": "pizzalab", "key": "later", "fixed_share_pizzalab": "", "notes": ""})
            self.assertEqual(r.status_code, 302, r.content[:3000])
            cost = SharedCost.objects.get()
            self.assertEqual(cost.month, datetime.date(2027, 1, 1))
            self.assertEqual(cost.name, "Pelda Energia Kft.")
            self.assertEqual(cost.amount, 123456)
            self.assertIn("PE-2027/00123", cost.notes)

    def test_admin_without_pdf_requires_fields(self):
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        r = self.client.post("/admin/core/sharedcost/add/", {"autofill": "on", "month": "", "name": "", "amount": "",
                                                              "paid_by": "", "key": "later", "notes": ""})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(SharedCost.objects.exists())


class InvoiceParseSzamlazzTests(TestCase):
    def test_header_without_labels_and_totals_row(self):
        from .invoice_parse import parse_invoice_text
        text = ("D\nMinta Bela ev.\n1111Budapest\nPeldautca1.\nAdószám:12345678-1-11\nBank neve:MintaBankZrt.\n"
                "Bankszámlaszám:\n11111111-22222222\nSZÁMLA\nSorszám:MB-2027-7\nVEVŐ:\nPizza-Lab Kft.\n"
                "Teljesítésdátuma: 2027.01.15.\nÖsszesen: 100 000 27 000 127 000\nÖsszesen:\n127 000 Ft\n")
        info = parse_invoice_text(text)
        self.assertEqual(info["supplier"], "Minta Bela ev.")
        self.assertEqual(info["number"], "MB-2027-7")
        self.assertEqual(info["net"], 100000)
        self.assertEqual(info["gross"], 127000)
        self.assertEqual(info["date"], datetime.date(2027, 1, 15))


class InvoiceAutofillFallbackTests(TestCase):
    def test_unreadable_pdf_still_saves_with_file(self):
        import tempfile
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            pdf = SimpleUploadedFile("ures.pdf", _make_pdf(["semmi"]), content_type="application/pdf")
            r = self.client.post("/admin/core/sharedcost/add/", {"invoice": pdf, "autofill": "on", "month": "", "name": "",
                                                                  "amount": "", "paid_by": "", "key": "later", "notes": ""})
            self.assertEqual(r.status_code, 302)
            cost = SharedCost.objects.get()
            self.assertTrue(cost.invoice)
            self.assertIn("ELLENŐRIZNI", cost.notes)


class InvoiceAITests(TestCase):
    def test_photo_uses_ai_when_key_set(self):
        import os
        import tempfile
        from unittest import mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        fake = {"supplier": "Minta Kft.", "number": "A-1", "description": "takarítás", "date": datetime.date(2027, 4, 9),
                "net": Decimal(5000), "gross": Decimal(6350)}
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), \
                mock.patch("core.invoice_ai.read_invoice", return_value=fake) as ai:
            img = SimpleUploadedFile("szamla.jpg", b"\xff\xd8\xff fake", content_type="image/jpeg")
            r = self.client.post("/admin/core/sharedcost/add/", {"invoice": img, "autofill": "on", "month": "", "name": "",
                                                                  "amount": "", "paid_by": "sebaj", "key": "later", "notes": ""})
            self.assertEqual(r.status_code, 302)
            ai.assert_called_once()
        cost = SharedCost.objects.get()
        self.assertEqual(cost.name, "Minta Kft. – takarítás")
        self.assertEqual(cost.amount, 5000)
        self.assertEqual(cost.month, datetime.date(2027, 4, 1))
        self.assertIn("AI (Claude)", cost.notes)

    def test_no_key_no_ai(self):
        import os
        from unittest import mock
        from . import invoice_ai
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(invoice_ai.available())
