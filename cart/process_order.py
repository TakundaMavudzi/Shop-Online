from django.db import transaction

from .models import Cart, Order, OrderItem


def _format_shipping_address(address):
    lines = [
        address.shipping_full_name,
        address.shipping_address1,
        address.shipping_address2,
        ', '.join(filter(None, [
            address.shipping_city,
            address.shipping_state,
            address.shipping_zipcode,
        ])),
        address.shipping_country,
        address.shipping_email,
    ]
    return '\n'.join(line for line in lines if line)


@transaction.atomic
def process_order(*, user, shipping_address, quote):
    order = Order.objects.create(
        user=user,
        shipping_address=_format_shipping_address(shipping_address),
        phone='',
        subtotal=quote['subtotal'],
        discount=quote['discount'],
        tax=quote['tax'],
        shipping=quote['shipping'],
        total=quote['total'],
    )
    OrderItem.objects.bulk_create([
        OrderItem(
            order=order,
            product=item['product'],
            product_name=item['product'].name,
            unit_price=item['price'],
            quantity=item['quantity'],
        )
        for item in quote['items']
    ])
    for item in quote['items']:
        product = item['product']
        product.stock -= item['quantity']
        product.save(update_fields=['stock'])

    shopping_cart, _ = Cart.objects.get_or_create(user=user)
    shopping_cart.clear_items()
    return order
