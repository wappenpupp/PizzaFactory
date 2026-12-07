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
        SharedCost.objects.create(month=month, name="Bérleti díj", amount=1000000)
        SharedCost.objects.create(month=month, name="Internet", amount=10000, key="fixed", fixed_share_pizzalab=50)
        lines, totals = shared_cost_split(month)
        self.assertEqual(lines[1]["parts"][self.pl], 5000)
        self.assertAlmostEqual(float(sum(totals.values())), 1010000, delta=2)

    def test_pages_render(self):
        User.objects.create_superuser("admin", "", "pw")
        self.client.login(username="admin", password="pw")
        SharedCost.objects.create(month=datetime.date(2027, 1, 1), name="Víz", amount=30000)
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
