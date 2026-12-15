from django import forms
from .models import ShippingAddress


class ShippingForm(forms.ModelForm):
    shipping_full_name = forms.CharField(label="Full name", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'Full name'}), required=True)
    shipping_email = forms.EmailField(label="Email address", widget=forms.EmailInput(attrs={'class':'form-control', 'placeholder':'Email address'}), required=True)
    shipping_address1 = forms.CharField(label="Address line 1", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'Address line 1'}), required=True)
    shipping_address2 = forms.CharField(label="Address line 2", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'Address line 2'}), required=False)
    shipping_city = forms.CharField(label="City", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'City'}), required=True)
    shipping_state = forms.CharField(label="State / Province", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'State / Province'}), required=False)
    shipping_zipcode = forms.CharField(label="ZIP / Postal code", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'ZIP / Postal code'}), required=False)
    shipping_country = forms.CharField(label="Country", widget=forms.TextInput(attrs={'class':'form-control', 'placeholder':'Country'}), required=True)

    class Meta:
        model = ShippingAddress
        fields = ['shipping_full_name', 'shipping_email', 'shipping_address1', 'shipping_address2', 'shipping_city', 'shipping_state', 'shipping_zipcode', 'shipping_country']

        exclude = ['user',]

