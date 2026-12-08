"""Councils from every autonomous community.

The provinces stored so far are all Andalusian, so they get Andalucía. The new
totals of each accounts row are filled from its chapters, which every stored
row has so far."""

from decimal import Decimal

from django.db import migrations, models
from django.db.models import Sum

CURRENT_INCOME = ["1", "2", "3", "4", "5"]
CURRENT_SPENDING = ["1", "2", "3", "4"]


def add_andalucia(apps, schema_editor):
    Region = apps.get_model("andalucia", "Region")
    Region.objects.update_or_create(code="01", defaults={"name": "Andalucía", "slug": "andalucia"})


def fill_totals(apps, schema_editor):
    Accounts = apps.get_model("andalucia", "Accounts")
    Amount = apps.get_model("andalucia", "Amount")
    chapters = Amount.objects.filter(group="C")

    def sums(kind, codes):
        rows = (
            chapters.filter(kind=kind, code__in=codes)
            .values("accounts")
            .annotate(t=Sum("executed"))
        )
        return {r["accounts"]: r["t"] for r in rows}

    columns = {
        "current_income": sums("I", CURRENT_INCOME),
        "current_spending": sums("G", CURRENT_SPENDING),
        "interest": sums("G", ["3"]),
        "repaid": sums("G", ["9"]),
        "borrowed": sums("I", ["9"]),
    }
    changed = []
    for accounts in Accounts.objects.only("id"):
        for column, found in columns.items():
            setattr(accounts, column, found.get(accounts.id, Decimal(0)))
        changed.append(accounts)
    Accounts.objects.bulk_update(changed, list(columns), batch_size=2000)


class Migration(migrations.Migration):
    dependencies = [("andalucia", "0003_treasury")]

    operations = [
        migrations.CreateModel(
            name="Region",
            fields=[
                ("code", models.CharField(max_length=2, primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=40)),
                ("slug", models.SlugField(max_length=40, unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.RunPython(add_andalucia, migrations.RunPython.noop),
        migrations.AddField(
            model_name="province",
            name="region",
            field=models.ForeignKey(
                default="01",
                on_delete=models.deletion.PROTECT,
                related_name="provinces",
                to="andalucia.region",
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="accounts",
            name="current_income",
            field=models.DecimalField(
                decimal_places=2, default=0, help_text="Income chapters 1 to 5.", max_digits=15
            ),
        ),
        migrations.AddField(
            model_name="accounts",
            name="current_spending",
            field=models.DecimalField(
                decimal_places=2, default=0, help_text="Spending chapters 1 to 4.", max_digits=15
            ),
        ),
        migrations.AddField(
            model_name="accounts",
            name="interest",
            field=models.DecimalField(
                decimal_places=2, default=0, help_text="Spending chapter 3.", max_digits=15
            ),
        ),
        migrations.AddField(
            model_name="accounts",
            name="repaid",
            field=models.DecimalField(
                decimal_places=2,
                default=0,
                help_text="Loans paid back: spending chapter 9.",
                max_digits=15,
            ),
        ),
        migrations.AddField(
            model_name="accounts",
            name="borrowed",
            field=models.DecimalField(
                decimal_places=2, default=0, help_text="New loans: income chapter 9.", max_digits=15
            ),
        ),
        migrations.RunPython(fill_totals, migrations.RunPython.noop),
    ]
