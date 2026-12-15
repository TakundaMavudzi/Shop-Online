from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import ShippingAddress


@receiver(post_save, sender=get_user_model())
def create_shipping_address(sender, instance, created, **kwargs):
    if created:
        ShippingAddress.objects.get_or_create(
            user=instance,
            defaults={
                'shipping_full_name': '',
                'shipping_email': '',
                'shipping_address1': '',
                'shipping_address2': '',
                'shipping_city': '',
                'shipping_state': '',
                'shipping_zipcode': '',
                'shipping_country': '',
            },
        )
