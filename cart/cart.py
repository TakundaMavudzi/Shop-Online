from decimal import Decimal

from django.db import transaction

from store.models import Product

from .models import Cart as DatabaseCart, CartItem


SESSION_CART_KEY = 'cart'
LEGACY_SESSION_CART_KEY = 'session_key'


class CartError(Exception):
    pass


class Cart:
    def __init__(self, request, user=None):
        self.request = request
        self.session = request.session
        authenticated_user = user or getattr(request, 'user', None)
        self.user = authenticated_user if authenticated_user and authenticated_user.is_authenticated else None
        self.cart = self._load_session_cart()
        self._database_cart = None

    def _load_session_cart(self):
        cart = self.session.get(SESSION_CART_KEY, {})
        legacy_cart = self.session.pop(LEGACY_SESSION_CART_KEY, {})
        if not isinstance(cart, dict):
            cart = {}
        if isinstance(legacy_cart, dict):
            for product_id, item in legacy_cart.items():
                if product_id not in cart:
                    cart[product_id] = item
                elif isinstance(cart[product_id], dict) and isinstance(item, dict):
                    cart[product_id]['quantity'] = (
                        self._quantity(cart[product_id].get('quantity', 0))
                        + self._quantity(item.get('quantity', 0))
                    )
        if legacy_cart:
            self.session[SESSION_CART_KEY] = cart
            self.session.modified = True
        return cart

    def _get_database_cart(self):
        if self.user is None:
            return None
        if self._database_cart is None:
            self._database_cart, _ = DatabaseCart.objects.get_or_create(user=self.user)
        return self._database_cart

    @staticmethod
    def _quantity(value):
        try:
            quantity = int(value)
        except (TypeError, ValueError):
            return 0
        return quantity if quantity > 0 else 0

    def merge_session_to_user(self):
        if self.user is None:
            return

        session_items = self.cart
        if not isinstance(session_items, dict) or not session_items:
            return

        with transaction.atomic():
            database_cart = self._get_database_cart()
            products = {
                str(product.pk): product
                for product in Product.objects.filter(
                    pk__in=[key for key in session_items if str(key).isdigit()]
                )
            }
            for product_id, values in session_items.items():
                product = products.get(str(product_id))
                quantity = self._quantity(values.get('quantity', 0)) if isinstance(values, dict) else 0
                if product is None or quantity == 0:
                    continue
                item, created = CartItem.objects.get_or_create(
                    cart=database_cart,
                    product=product,
                    defaults={'quantity': quantity},
                )
                if not created:
                    item.quantity += quantity
                    item.save(update_fields=['quantity'])

        self.session.pop(SESSION_CART_KEY, None)
        self.session.pop(LEGACY_SESSION_CART_KEY, None)
        self.session.modified = True
        self.cart = {}

    def _database_items(self):
        database_cart = self._get_database_cart()
        return list(database_cart.items.select_related('product').order_by('product_id'))

    def get_items(self, lock_products=False):
        if self.user is not None:
            database_cart = self._get_database_cart()
            cart_items = list(database_cart.items.select_related('product').order_by('product_id'))
            if lock_products:
                locked_products = Product.objects.select_for_update().filter(
                    pk__in=[item.product_id for item in cart_items]
                )
                products = {product.pk: product for product in locked_products}
                cart_items = list(
                    database_cart.items.select_related('product').order_by('product_id')
                )
                cart_items = [item for item in cart_items if item.product_id in products]
                for item in cart_items:
                    item.product = products[item.product_id]
            return [
                {
                    'product': item.product,
                    'quantity': item.quantity,
                    'price': item.product.current_price,
                    'subtotal': item.product.current_price * item.quantity,
                    'regular_subtotal': item.product.price * item.quantity,
                    'discount': max(
                        item.product.price - item.product.current_price,
                        Decimal('0.00'),
                    ) * item.quantity,
                }
                for item in cart_items
            ]

        if not isinstance(self.cart, dict):
            return []
        products = {
            product.pk: product
            for product in Product.objects.filter(
                pk__in=[key for key in self.cart if str(key).isdigit()]
            )
        }
        items = []
        for product_id, values in self.cart.items():
            product = products.get(int(product_id)) if str(product_id).isdigit() else None
            quantity = self._quantity(values.get('quantity', 0)) if isinstance(values, dict) else 0
            if product is None or quantity == 0:
                continue
            price = product.current_price
            items.append({
                'product': product,
                'quantity': quantity,
                'price': price,
                'subtotal': price * quantity,
                'regular_subtotal': product.price * quantity,
                'discount': max(product.price - price, Decimal('0.00')) * quantity,
            })
        return items

    def quote(self, lock_products=False):
        items = self.get_items(lock_products=lock_products)
        if not items:
            raise CartError('Your cart is empty.')
        for item in items:
            if item['quantity'] > item['product'].stock:
                raise CartError(
                    f"Only {item['product'].stock} of {item['product'].name} are currently in stock."
                )
        subtotal = sum((item['regular_subtotal'] for item in items), Decimal('0.00'))
        discount = sum((item['discount'] for item in items), Decimal('0.00'))
        discounted_subtotal = subtotal - discount
        return {
            'items': items,
            'subtotal': subtotal,
            'discount': discount,
            'tax': Decimal('0.00'),
            'shipping': Decimal('0.00'),
            'total': discounted_subtotal,
        }

    def add(self, product, quantity=1):
        if quantity < 1:
            raise CartError('Quantity must be at least 1.')
        if self.user is not None:
            with transaction.atomic():
                product = Product.objects.select_for_update().get(pk=product.pk)
                database_cart = self._get_database_cart()
                existing = self._existing_quantity(product.pk)
                if existing + quantity > product.stock:
                    raise CartError(f'Only {product.stock} of {product.name} are currently in stock.')
                item, created = CartItem.objects.get_or_create(
                    cart=database_cart,
                    product=product,
                    defaults={'quantity': quantity},
                )
                if not created:
                    item.quantity += quantity
                    item.save(update_fields=['quantity'])
            return

        product = Product.objects.get(pk=product.pk)
        existing = self._existing_quantity(product.pk)
        if existing + quantity > product.stock:
            raise CartError(f'Only {product.stock} of {product.name} are currently in stock.')
        self.cart.setdefault(str(product.pk), {'quantity': 0})
        self.cart[str(product.pk)]['quantity'] = existing + quantity
        self.session[SESSION_CART_KEY] = self.cart
        self.session.modified = True

    def update(self, product, quantity):
        if quantity < 1:
            raise CartError('Quantity must be at least 1.')
        if self.user is not None:
            with transaction.atomic():
                product = Product.objects.select_for_update().get(pk=product.pk)
                if quantity > product.stock:
                    raise CartError(f'Only {product.stock} of {product.name} are currently in stock.')
                database_cart = self._get_database_cart()
                updated = database_cart.items.filter(product=product).update(quantity=quantity)
                if not updated:
                    raise CartError('That product is not in your cart.')
            return
        product = Product.objects.get(pk=product.pk)
        if quantity > product.stock:
            raise CartError(f'Only {product.stock} of {product.name} are currently in stock.')
        if str(product.pk) not in self.cart:
            raise CartError('That product is not in your cart.')
        self.cart[str(product.pk)]['quantity'] = quantity
        self.session[SESSION_CART_KEY] = self.cart
        self.session.modified = True

    def set_quantity(self, product, quantity):
        self.update(product, quantity)

    def remove(self, product):
        if self.user is not None:
            with transaction.atomic():
                Product.objects.select_for_update().get(pk=product.pk)
                database_cart = self._get_database_cart()
                database_cart.items.filter(product=product).delete()
            return
        self.cart.pop(str(product.pk), None)
        self.session[SESSION_CART_KEY] = self.cart
        self.session.modified = True

    def clear(self):
        if self.user is not None:
            database_cart = self._get_database_cart()
            database_cart.clear_items()
        self.clear_session()

    def clear_session(self):
        self.session.pop(SESSION_CART_KEY, None)
        self.session.pop(LEGACY_SESSION_CART_KEY, None)
        self.session.modified = True
        self.cart = {}

    def _existing_quantity(self, product_id):
        if self.user is not None:
            database_cart = self._get_database_cart()
            item = database_cart.items.filter(product_id=product_id).only('quantity').first()
            return item.quantity if item else 0
        item = self.cart.get(str(product_id), {})
        return self._quantity(item.get('quantity', 0)) if isinstance(item, dict) else 0

    def __len__(self):
        if self.user is not None:
            return self._get_database_cart().items.count()
        if not isinstance(self.cart, dict):
            return 0
        return len(self.cart)
