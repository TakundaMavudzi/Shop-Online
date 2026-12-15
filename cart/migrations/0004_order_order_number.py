import uuid

from django.db import migrations, models


def assign_order_numbers(apps, schema_editor):
    Order = apps.get_model('cart', 'Order')
    for order in Order.objects.filter(order_number__isnull=True).iterator():
        order.order_number = uuid.uuid4()
        order.save(update_fields=['order_number'])


class Migration(migrations.Migration):

    dependencies = [
        ('cart', '0003_alter_order_status_order_order_subtotal_nonnegative_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='order_number',
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.RunPython(assign_order_numbers, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='order',
            name='order_number',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
