from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe


@require_safe
def home(request):
    if request.user.is_authenticated:
        return redirect("organizations:entry")
    return render(request, "home.html")
