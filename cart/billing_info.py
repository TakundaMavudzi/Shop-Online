from django import forms


class BillingInfoForm(forms.Form):
    payment_method = forms.ChoiceField(
        label='Bank payment method',
        choices=(('zipit', 'ZIPIT bank transfer'),),
        widget=forms.RadioSelect,
        initial='zipit',
    )
    confirm_payment_method = forms.BooleanField(
        label='I will complete payment through my bank. I understand this site does not collect bank login details, PINs, or account credentials.',
    )
