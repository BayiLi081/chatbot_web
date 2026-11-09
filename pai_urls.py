from django.contrib.staticfiles.views import serve as serve_static
from django.urls import include, path

import chat


urlpatterns = [
    *chat.urlpatterns,
    path("travel/", include("itinerary_app.urls")),
    path("static/<path:path>", serve_static, {"insecure": True}),
]
