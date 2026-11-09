from django.urls import path
from . import views

app_name = 'itinerary_app'

urlpatterns = [
    path('', views.itinerary_list, name='itinerary_list'),
    path('places/', views.places, name='places'),
    path('places/<int:pk>/', views.places, name='place_detail'),
    path('create/', views.itinerary_create, name='itinerary_create'),
    path('<int:pk>/', views.itinerary_detail, name='itinerary_detail'),
    path('<int:pk>/print/', views.itinerary_print_preview, name='itinerary_print_preview'),
    path('<int:pk>/update/', views.update_itinerary, name='update_itinerary'),
    path('<int:pk>/add_city/', views.add_city, name='add_city'),
    path('<int:pk>/update_city/<int:city_pk>/', views.update_city, name='update_city'),
    path('<int:pk>/move_city/<int:city_pk>/<str:direction>/', views.move_city, name='move_city'),
    path('<int:pk>/add_candidate_task/<int:city_pk>/<str:task_type>/', views.add_candidate_task, name='add_candidate_task'),
    path('<int:pk>/update_candidate_task/<int:candidate_pk>/', views.update_candidate_task, name='update_candidate_task'),
    path('<int:pk>/delete_candidate_task/<int:candidate_pk>/', views.delete_candidate_task, name='delete_candidate_task'),
    path('<int:pk>/add_task/<str:task_type>/', views.add_task, name='add_task'),
    path('<int:pk>/update_task/<int:task_pk>/', views.update_task, name='update_task'),
    path('<int:pk>/move_task/<int:task_pk>/<str:direction>/', views.move_task, name='move_task'),
    path('<int:pk>/change_task_day/<int:task_pk>/', views.change_task_day, name='change_task_day'),
    path('<int:pk>/delete_task/<int:task_pk>/', views.delete_task, name='delete_task'),
    path('<int:pk>/update_accommodation/<int:day_pk>/', views.update_accommodation, name='update_accommodation'),
    path('<int:pk>/set_status/<str:status>/', views.set_itinerary_status, name='set_itinerary_status'),
    path('<int:pk>/inspire_city/', views.inspire_city, name='inspire_city'),
    path('<int:pk>/save_inspired_candidates/<int:city_pk>/', views.save_inspired_candidates, name='save_inspired_candidates'),
    path('geocode/', views.geocode_location, name='geocode_location'),
]
