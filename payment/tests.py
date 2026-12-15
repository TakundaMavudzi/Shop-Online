from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import ShippingAddress


class ShippingAddressTests(TestCase):
    def test_new_user_gets_an_empty_shipping_address(self):
        user = get_user_model().objects.create_user(
            username='newshopper',
            password='password123',
        )

        address = ShippingAddress.objects.get(user=user)
        self.assertEqual(address.shipping_full_name, '')
        self.assertEqual(address.shipping_email, '')
        self.assertEqual(address.shipping_address1, '')
        self.assertEqual(address.shipping_city, '')
        self.assertEqual(address.shipping_country, '')

    def test_new_user_can_open_shipping_information_page(self):
        user = get_user_model().objects.create_user(
            username='profilebuyer',
            password='password123',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('update_info'))

        self.assertEqual(response.status_code, 200)
