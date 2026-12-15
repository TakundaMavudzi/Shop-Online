from django.shortcuts import redirect, render


def checkout(request):
    return redirect('checkout')
    

# Create your views here.
def payment_success(request):

    return render(request, "payment/payment_success.html", {})
