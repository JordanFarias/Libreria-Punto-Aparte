from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import render

from .forms import FormularioLogin


class LoginVista(LoginView):
    template_name = "usuarios/login.html"
    authentication_form = FormularioLogin
    redirect_authenticated_user = True


@login_required
def inicio(request):
    return render(request, "usuarios/inicio.html")