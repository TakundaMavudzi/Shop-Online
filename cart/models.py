import uuid
from django.utils import timezone

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from store.models import Product


class Cart(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shopping_cart',
    )
    updated_at = models.DateTimeField(auto_now=True)

    def clear_items(self):
        self.items.all().delete()


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_items')
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['cart', 'product'], name='unique_cart_product'),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name='cart_item_quantity_positive'),
        ]


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = 'pending_payment', 'Pending payment'
        PROCESSING = 'processing', 'Processing'
        SHIPPED = 'shipped', 'Shipped'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='shopping_orders',
    )
    order_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT,
    )
    shipping_address = models.TextField()
    phone = models.CharField(max_length=32, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    shipping = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    shipped_at = models.DateTimeField(null=True, blank=True)

    def mark_ready_to_ship(self):
        if self.status != self.Status.PENDING_PAYMENT:
            raise ValueError('Only orders awaiting payment can be marked ready to ship.')
        self.status = self.Status.PROCESSING
        self.save(update_fields=['status'])

    def mark_shipped(self):
        if self.status != self.Status.PROCESSING:
            raise ValueError('Only orders ready to ship can be marked shipped.')
        self.status = self.Status.SHIPPED
        self.shipped_at = timezone.now()
        self.save(update_fields=['status', 'shipped_at'])

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(subtotal__gte=0), name='order_subtotal_nonnegative'),
            models.CheckConstraint(condition=models.Q(discount__gte=0), name='order_discount_nonnegative'),
            models.CheckConstraint(condition=models.Q(tax__gte=0), name='order_tax_nonnegative'),
            models.CheckConstraint(condition=models.Q(shipping__gte=0), name='order_shipping_nonnegative'),
            models.CheckConstraint(condition=models.Q(total__gte=0), name='order_total_nonnegative'),
        ]


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items')
    product_name = models.CharField(max_length=100)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['order', 'product'], name='unique_order_product'),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name='order_item_quantity_positive'),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name='order_item_price_nonnegative'),
        ]

    @property
    def subtotal(self):
        return self.unit_price * self.quantity
