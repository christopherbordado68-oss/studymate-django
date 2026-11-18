from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from django.http import HttpResponseRedirect
from django.conf import settings


def root_redirect(request):
    return HttpResponseRedirect('/login.html')


urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/', include('portal.urls')),
    path('', root_redirect),
    # Serves the existing frontend HTML/CSS/JS files as-is, the same way
    # Express's express.static(public/) did. Development-only approach —
    # see the README for swapping in whitenoise or a real web server for
    # production.
    re_path(r'^(?P<path>.*)$', serve, {'document_root': settings.FRONTEND_DIR}),
]
