from allauth.account.decorators import verified_email_required
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .forms import ProfileForm


@require_http_methods(["GET", "HEAD", "POST"])
@verified_email_required
@never_cache
def profile(request):
    form = ProfileForm(
        request.POST if request.method == "POST" else None,
        instance=request.user,
    )
    if form.is_valid():
        user = form.save(commit=False)
        user.save(update_fields=["display_name"])
        messages.success(request, "Nome de exibição atualizado.")
        return redirect("account_profile")
    return render(request, "account/profile.html", {"form": form})
