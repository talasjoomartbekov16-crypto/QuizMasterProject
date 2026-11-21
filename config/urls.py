from django.contrib import admin
from django.urls import include, path

from quizzes import views as quiz_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('api.urls')),
    path('', quiz_views.home, name='home'),
    path('', include('quizzes.urls')),
    path('', include('attempts.urls')),
    path('accounts/', include('accounts.urls')),
]