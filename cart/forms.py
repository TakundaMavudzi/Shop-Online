from django import forms


class CheckoutForm(forms.Form):
    shipping_address = forms.CharField(
        label='Shipping address',
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        max_length=1000,
    )
    phone = forms.CharField(
        label='Phone (optional)',
        required=False,
        max_length=32,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['shipping_address'].widget.attrs['class'] = 'form-control'
