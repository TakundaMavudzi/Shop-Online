from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Cart as DatabaseCart, CartItem, Order, OrderItem
from store.models import Category, Product
from payment.models import ShippingAddress


class CartTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name='Test category')
        self.product = Product.objects.create(
            name='Test product',
            price=Decimal('12.50'),
            category=category,
            stock=10,
        )

    def add_to_cart(self, quantity=1):
        return self.client.post(reverse('cart_add'), {
            'action': 'post',
            'product_id': self.product.id,
            'product_quantity': quantity,
        })

    def shipping_data(self, **overrides):
        data = {
            'shipping_full_name': 'Test Shopper',
            'shipping_email': 'shopper@example.com',
            'shipping_address1': '100 Main Street',
            'shipping_address2': '',
            'shipping_city': 'Test City',
            'shipping_state': '',
            'shipping_zipcode': '',
            'shipping_country': 'Test Country',
        }
        data.update(overrides)
        return data

    def billing_data(self, **overrides):
        data = {
            'payment_method': 'zipit',
            'confirm_payment_method': 'on',
        }
        data.update(overrides)
        return data

    def create_order(self, user, status=Order.Status.PENDING_PAYMENT):
        order = Order.objects.create(
            user=user,
            status=status,
            shipping_address='Test Shopper\n100 Main Street\nTest City, Test Country',
            subtotal=Decimal('12.50'),
            total=Decimal('12.50'),
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            unit_price=Decimal('12.50'),
            quantity=1,
        )
        return order

    def test_guest_can_add_product_to_session_cart(self):
        response = self.add_to_cart(2)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'qty': 1})
        self.assertEqual(self.client.session['cart'][str(self.product.id)]['quantity'], 2)

    def test_adding_same_product_increments_cart_quantity(self):
        self.add_to_cart()
        response = self.add_to_cart()

        self.assertEqual(response.json(), {'qty': 1})
        self.assertEqual(
            self.client.session['cart'][str(self.product.id)]['quantity'],
            2,
        )

    def test_changing_quantity_does_not_change_unique_product_count(self):
        self.add_to_cart(5)

        response = self.client.post(reverse('cart_update'), {
            'product_id': self.product.pk,
            'quantity': 8,
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(self.client.session['cart']), 1)
        self.assertEqual(self.client.session['cart'][str(self.product.pk)]['quantity'], 8)
        response = self.client.get(reverse('cart_summary'))
        self.assertEqual(response.context['cart_item_count'], 1)
        self.assertContains(response, 'id="cart_quantity"')

    def test_badge_counts_distinct_products_and_decreases_on_removal(self):
        self.add_to_cart(4)
        another_product = Product.objects.create(
            name='Second product',
            price=Decimal('8.00'),
            category=self.product.category,
            stock=10,
        )
        self.client.post(reverse('cart_add'), {
            'action': 'post',
            'product_id': another_product.pk,
            'product_quantity': 3,
        })

        self.assertEqual(len(self.client.session['cart']), 2)
        self.assertEqual(self.client.get(reverse('cart_summary')).context['cart_item_count'], 2)

        self.client.post(reverse('cart_delete'), {'product_id': self.product.pk})

        self.assertEqual(len(self.client.session['cart']), 1)
        self.assertEqual(self.client.get(reverse('cart_summary')).context['cart_item_count'], 1)

    def test_legacy_session_cart_is_migrated_without_changing_unique_count(self):
        session = self.client.session
        session['session_key'] = {
            str(self.product.pk): {'quantity': 5},
        }
        session.save()

        response = self.client.get(reverse('cart_summary'))

        self.assertEqual(response.context['cart_item_count'], 1)
        self.assertEqual(response.context['cart'].cart, {str(self.product.pk): {'quantity': 5}})
        self.assertNotIn('session_key', self.client.session)

    def test_rejects_invalid_and_unavailable_quantities(self):
        response = self.add_to_cart(0)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('cart', self.client.session)

        response = self.add_to_cart(11)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('cart', self.client.session)

    def test_cart_summary_shows_products_and_total(self):
        self.add_to_cart(2)
        response = self.client.get(reverse('cart_summary'))

        self.assertContains(response, 'Test product')
        self.assertContains(response, '$25.00')

    def test_sale_discount_is_calculated_on_the_server(self):
        self.product.is_sale = True
        self.product.sale_price = Decimal('10.00')
        self.product.save(update_fields=['is_sale', 'sale_price'])
        self.add_to_cart(2)

        response = self.client.get(reverse('cart_summary'))

        self.assertContains(response, '$25.00')
        self.assertContains(response, '-$5.00')
        self.assertContains(response, '$20.00')

    def test_guest_can_update_and_remove_cart_item(self):
        self.add_to_cart(2)
        response = self.client.post(reverse('cart_update'), {
            'product_id': self.product.pk,
            'quantity': 3,
        })
        self.assertRedirects(response, reverse('cart_summary'))
        self.assertEqual(
            self.client.session['cart'][str(self.product.pk)]['quantity'],
            3,
        )

        response = self.client.post(reverse('cart_delete'), {'product_id': self.product.pk})
        self.assertRedirects(response, reverse('cart_summary'))
        self.assertEqual(self.client.session['cart'], {})

    def test_login_merges_session_cart_into_database_cart(self):
        user = get_user_model().objects.create_user(username='shopper', password='password123')
        database_cart = DatabaseCart.objects.create(user=user)
        CartItem.objects.create(cart=database_cart, product=self.product, quantity=1)
        self.add_to_cart(2)

        self.client.force_login(user)

        cart = DatabaseCart.objects.get(user=user)
        self.assertEqual(cart.items.get(product=self.product).quantity, 3)
        self.assertNotIn('cart', self.client.session)

    def test_authenticated_cart_is_saved_to_database(self):
        user = get_user_model().objects.create_user(username='buyer', password='password123')
        self.client.force_login(user)

        response = self.add_to_cart(2)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'qty': 1})
        self.assertEqual(CartItem.objects.get(cart__user=user, product=self.product).quantity, 2)
        self.assertEqual(
            self.client.get(reverse('cart_summary')).context['cart_item_count'],
            1,
        )

    def test_checkout_requires_login(self):
        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_checkout_link_uses_order_checkout_and_shows_summary_and_shipping(self):
        user = get_user_model().objects.create_user(username='checkoutpage', password='password123')
        self.client.force_login(user)
        self.add_to_cart()

        self.assertEqual(reverse('checkout'), '/cart/checkout/')
        response = self.client.get(reverse('checkout'))

        self.assertContains(response, 'Shipping Info')
        self.assertContains(response, 'Order Summary')
        self.assertContains(response, 'Test product')
        self.assertContains(response, '$12.50')
        self.assertContains(response, 'name="shipping_full_name"')
        self.assertContains(response, 'Continue to billing')
        self.assertNotContains(response, 'Place Order')

    def test_billing_requires_login_and_shipping_step(self):
        response = self.client.get(reverse('billing_info'))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

        user = get_user_model().objects.create_user(username='billingbuyer', password='password123')
        self.client.force_login(user)
        response = self.client.get(reverse('billing_info'))

        self.assertRedirects(response, reverse('checkout'), fetch_redirect_response=False)

    def test_legacy_payment_checkout_redirects_to_order_checkout(self):
        response = self.client.get(reverse('payment_checkout'))

        self.assertRedirects(response, reverse('checkout'), fetch_redirect_response=False)

    def test_checkout_prefills_and_updates_existing_shipping_address(self):
        user = get_user_model().objects.create_user(username='savedshipping', password='password123')
        self.client.force_login(user)
        self.add_to_cart()
        address = ShippingAddress.objects.get(user=user)
        address.shipping_full_name = 'Saved Shopper'
        address.shipping_email = 'saved@example.com'
        address.shipping_address1 = '10 Saved Street'
        address.shipping_city = 'Saved City'
        address.shipping_country = 'Saved Country'
        address.save()

        response = self.client.get(reverse('checkout'))
        self.assertContains(response, 'value="Saved Shopper"')
        self.assertContains(response, 'value="10 Saved Street"')

        response = self.client.post(
            reverse('checkout'),
            self.shipping_data(shipping_city='Updated City'),
        )
        self.assertRedirects(response, reverse('billing_info'))
        self.assertEqual(Order.objects.count(), 0)
        response = self.client.get(reverse('billing_info'))
        self.assertContains(response, 'ZIPIT bank transfer')
        self.assertContains(response, 'We do not ask for')

        response = self.client.post(reverse('billing_info'), self.billing_data())
        self.assertContains(response, 'Order placed')
        address.refresh_from_db()
        self.assertEqual(address.shipping_city, 'Updated City')
        self.assertEqual(ShippingAddress.objects.filter(user=user).count(), 1)

    def test_billing_requires_bank_method_confirmation(self):
        user = get_user_model().objects.create_user(username='billingconfirm', password='password123')
        self.client.force_login(user)
        self.add_to_cart()
        self.client.get(reverse('checkout'))
        self.client.post(reverse('checkout'), self.shipping_data())

        response = self.client.post(
            reverse('billing_info'),
            self.billing_data(confirm_payment_method=''),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(response, 'This field is required.')

    def test_billing_reconfirms_order_when_price_changes(self):
        user = get_user_model().objects.create_user(username='billingprice', password='password123')
        self.client.force_login(user)
        self.add_to_cart(2)
        self.client.get(reverse('checkout'))
        self.client.post(reverse('checkout'), self.shipping_data())
        self.client.get(reverse('billing_info'))

        self.product.price = Decimal('15.00')
        self.product.save(update_fields=['price'])
        response = self.client.post(reverse('billing_info'), self.billing_data())

        self.assertEqual(response.status_code, 409)
        self.assertContains(response, '$30.00', status_code=409)
        self.assertEqual(Order.objects.count(), 0)

        response = self.client.post(reverse('billing_info'), self.billing_data())

        self.assertContains(response, 'Order placed')
        self.assertEqual(Order.objects.get(user=user).total, Decimal('30.00'))

    def test_checkout_requires_confirmation_of_current_price(self):
        user = get_user_model().objects.create_user(username='checkout', password='password123')
        self.client.force_login(user)
        self.add_to_cart(2)

        response = self.client.get(reverse('checkout'))
        self.assertContains(response, '$25.00')

        self.product.price = Decimal('15.00')
        self.product.save(update_fields=['price'])
        response = self.client.post(reverse('checkout'), self.shipping_data())
        self.assertEqual(response.status_code, 409)
        self.assertContains(response, '$30.00', status_code=409)
        self.assertEqual(Order.objects.count(), 0)

        response = self.client.post(reverse('checkout'), self.shipping_data())
        self.assertRedirects(response, reverse('billing_info'))
        response = self.client.post(reverse('billing_info'), self.billing_data())
        self.assertContains(response, 'Order placed')
        order = Order.objects.get(user=user)
        self.assertEqual(len(str(order.order_number)), 36)
        self.assertEqual(order.total, Decimal('30.00'))
        self.assertEqual(order.discount, Decimal('0.00'))
        self.assertEqual(order.items.get().unit_price, Decimal('15.00'))
        self.assertIn('100 Main Street', order.shipping_address)
        self.assertEqual(
            ShippingAddress.objects.get(user=user).shipping_address1,
            '100 Main Street',
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)
        self.assertEqual(CartItem.objects.filter(cart__user=user).count(), 0)

    def test_checkout_rejects_stock_that_changed(self):
        user = get_user_model().objects.create_user(username='stockbuyer', password='password123')
        self.client.force_login(user)
        self.add_to_cart(2)
        self.client.get(reverse('checkout'))

        self.product.stock = 1
        self.product.save(update_fields=['stock'])
        response = self.client.post(reverse('checkout'), self.shipping_data())

        self.assertRedirects(response, reverse('cart_summary'))
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_saves_sale_discount_and_charged_unit_price(self):
        user = get_user_model().objects.create_user(username='salecheckout', password='password123')
        self.client.force_login(user)
        self.product.is_sale = True
        self.product.sale_price = Decimal('10.00')
        self.product.save(update_fields=['is_sale', 'sale_price'])
        self.add_to_cart(2)
        self.client.get(reverse('checkout'))

        response = self.client.post(reverse('checkout'), self.shipping_data())
        self.assertRedirects(response, reverse('billing_info'))
        response = self.client.post(reverse('billing_info'), self.billing_data())

        self.assertContains(response, 'Order placed')
        order = Order.objects.get(user=user)
        self.assertEqual(order.subtotal, Decimal('25.00'))
        self.assertEqual(order.discount, Decimal('5.00'))
        self.assertEqual(order.total, Decimal('20.00'))
        self.assertEqual(order.items.get().unit_price, Decimal('10.00'))

    def test_shipping_dashboard_and_order_details_require_staff(self):
        user = get_user_model().objects.create_user(username='customer', password='password123')
        order = self.create_order(user)
        response = self.client.get(reverse('shipping_dashboard'))
        self.assertEqual(response.status_code, 302)

        self.client.force_login(user)
        response = self.client.get(reverse('shipping_dashboard'))
        self.assertEqual(response.status_code, 302)

        staff_user = get_user_model().objects.create_user(
            username='shippingstaff',
            password='password123',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        response = self.client.get(reverse('shipping_dashboard'))
        self.assertContains(response, str(order.order_number))
        self.assertContains(response, 'Not shipped')

        response = self.client.get(
            reverse('shipping_order_detail', args=[order.order_number]),
        )
        self.assertContains(response, 'Test product')
        self.assertContains(response, 'Confirm payment')
        self.assertContains(response, 'Order placed')

    def test_shipping_actions_set_status_and_shipped_timestamp(self):
        user = get_user_model().objects.create_user(username='shipcustomer', password='password123')
        order = self.create_order(user)
        staff_user = get_user_model().objects.create_user(
            username='shipstaff',
            password='password123',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        status_url = reverse('update_shipping_status', args=[order.order_number])

        response = self.client.post(status_url, {'action': 'ready_to_ship'})
        self.assertRedirects(
            response,
            reverse('shipping_order_detail', args=[order.order_number]),
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PROCESSING)
        self.assertIsNone(order.shipped_at)

        response = self.client.post(status_url, {'action': 'shipped'})
        self.assertRedirects(
            response,
            reverse('shipping_order_detail', args=[order.order_number]),
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        self.assertIsNotNone(order.shipped_at)
        shipped_at = order.shipped_at

        response = self.client.post(status_url, {'action': 'shipped'})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        self.assertEqual(order.shipped_at, shipped_at)
        self.assertContains(
            self.client.get(reverse('shipping_order_detail', args=[order.order_number])),
            order.shipped_at.strftime('%Y'),
        )
        self.assertEqual(response.status_code, 302)

    def test_shipping_status_action_rejects_get_and_unready_orders(self):
        user = get_user_model().objects.create_user(username='unreadycustomer', password='password123')
        order = self.create_order(user)
        staff_user = get_user_model().objects.create_user(
            username='unreadystaff',
            password='password123',
            is_staff=True,
        )
        self.client.force_login(staff_user)
        status_url = reverse('update_shipping_status', args=[order.order_number])

        response = self.client.get(status_url)
        self.assertEqual(response.status_code, 405)
        self.client.post(status_url, {'action': 'shipped'})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
        self.assertIsNone(order.shipped_at)

    def test_admin_order_page_displays_order_items_inline(self):
        staff_user = get_user_model().objects.create_superuser(
            username='adminbuyer',
            email='admin@example.com',
            password='password123',
        )
        order = self.create_order(staff_user)
        self.client.force_login(staff_user)

        response = self.client.get(f'/admin/cart/order/{order.pk}/change/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test product')
        inline_formsets = response.context['inline_admin_formsets']
        self.assertEqual(len(inline_formsets), 1)
        self.assertEqual(inline_formsets[0].opts.model, OrderItem)

    def test_add_requires_post(self):
        response = self.client.get(reverse('cart_add'))

        self.assertEqual(response.status_code, 405)
