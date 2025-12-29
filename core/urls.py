from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('account/', include('apps.users.urls')),
    path('instructors/', include('apps.instructors.urls')),
    path('', include('apps.students.urls')),
    path('', include('apps.main.urls')),
    path('a/d/m/i/n/', admin.site.urls),
    path('admins/', include('apps.admins.urls')),
]

urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {
        'document_root': settings.MEDIA_ROOT,
    }),
]
urlpatterns += [
    re_path(r'^static/(?P<path>.*)$', serve, {
        'document_root': settings.STATIC_ROOT,
    }),
]

admin.site.site_header = "Levchary Dashboard"
admin.site.site_title = "Levchary Admin Portal"
admin.site.index_title = "Welcome to Levchary Admin"