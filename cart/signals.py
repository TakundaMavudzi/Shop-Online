from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .cart import Cart


@receiver(user_logged_in)
def merge_guest_cart(sender, request, user, **kwargs):
    Cart(request, user=user).merge_session_to_user()
