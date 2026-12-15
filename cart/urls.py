from django.urls import path
from .import views

urlpatterns = [
   path('', views.cart_summary, name="cart_summary"),
   path('add/', views.cart_add, name="cart_add"), 
   path('delete/', views.cart_delete, name="cart_delete"),  
   path('update/', views.cart_update, name="cart_update"), 
   path('checkout/', views.checkout, name="checkout"),
   path('billing/', views.billing_info, name="billing_info"),
   path('shipping/', views.shipping_dashboard, name="shipping_dashboard"),
   path('shipping/<uuid:order_number>/', views.shipping_order_detail, name="shipping_order_detail"),
   path('shipping/<uuid:order_number>/status/', views.update_shipping_status, name="update_shipping_status"),
]