from decimal import Decimal
import re

from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from .models import Itinerary, City, Day, Task, TouristSpot, FandB, Transportation, CandidateTask, Place
from .forms import (
    ItineraryForm,
    ItineraryInfoForm,
    CityForm,
    DayAccommodationForm,
    TouristSpotForm,
    FandBForm,
    TransportationForm,
    CandidateTaskForm,
    PlaceForm,
)
import requests
import json
from django.http import JsonResponse
from django.db import transaction
from django.db.models import Sum
from django.contrib import messages
from django.views.decorators.http import require_http_methods


TASK_FORMS = {
    'spot': TouristSpotForm,
    'fb': FandBForm,
    'transport': TransportationForm,
}

TASK_MODELS = {
    'spot': TouristSpot,
    'fb': FandB,
    'transport': Transportation,
}


def add_form_error_message(request, form, fallback):
    errors = []
    for field_name, field_errors in form.errors.items():
        if field_name == '__all__':
            label = 'Task'
        else:
            label = form.fields[field_name].label or field_name.replace('_', ' ').title()
        errors.append(f'{label}: {" ".join(field_errors)}')

    messages.error(request, '; '.join(errors) if errors else fallback)


def day_has_plans(day):
    return (
        day.tasks.exists()
        or day.has_accommodation_details
    )


def sync_city_days(city, days_spent):
    trailing_days = list(city.days.filter(day_number__gt=days_spent).order_by('day_number'))
    blocked_days = [day.day_number for day in trailing_days if day_has_plans(day)]
    if blocked_days:
        day_list = ', '.join(str(day_number) for day_number in blocked_days)
        return False, f'Clear tasks and accommodation from day {day_list} before shortening this stay.'

    for day in trailing_days:
        day.delete()

    existing_numbers = set(city.days.values_list('day_number', flat=True))
    for day_number in range(1, days_spent + 1):
        if day_number not in existing_numbers:
            Day.objects.create(city=city, day_number=day_number)

    return True, ''


def ensure_city_day_slots(city):
    existing_numbers = set(city.days.values_list('day_number', flat=True))
    missing_numbers = [number for number in range(1, city.days_spent + 1) if number not in existing_numbers]
    for day_number in missing_numbers:
        Day.objects.create(city=city, day_number=day_number)


def normalize_city_orders(itinerary):
    for order, city in enumerate(itinerary.cities.order_by('order', 'pk')):
        if city.order != order:
            city.order = order
            city.save(update_fields=['order'])


def normalize_task_orders(day):
    for order, task in enumerate(day.tasks.order_by('order', 'pk')):
        if task.order != order:
            task.order = order
            task.save(update_fields=['order'])


def normalize_candidate_task_orders(city):
    for order, candidate in enumerate(city.candidate_tasks.order_by('order', 'pk')):
        if candidate.order != order:
            candidate.order = order
            candidate.save(update_fields=['order'])


def consume_candidate_task(request, day, task_type):
    candidate_pk = request.POST.get('candidate_task')
    if not candidate_pk:
        return False

    try:
        candidate_pk = int(candidate_pk)
    except (TypeError, ValueError):
        return False

    candidate = CandidateTask.objects.filter(
        pk=candidate_pk,
        city=day.city,
        task_type=task_type,
    ).first()
    if not candidate:
        return False

    city = candidate.city
    candidate.delete()
    normalize_candidate_task_orders(city)
    return True


def build_cities_data(itinerary):
    cities_data = []
    cities = itinerary.cities.all().prefetch_related('days__tasks')
    for city in cities:
        city_days = []
        for day in city.days.all():
            day_tasks = []
            for task in day.tasks.all():
                task_data = {
                    'id': task.pk,
                    'type': task.task_type,
                    'description': task.description,
                    'estimated_cost': money_or_blank(task.estimated_cost),
                }
                if task.task_type == 'spot':
                    try:
                        specific_task = task.touristspot
                        task_data['name'] = specific_task.name
                        task_data['latitude'] = str(specific_task.latitude)
                        task_data['longitude'] = str(specific_task.longitude)
                    except TouristSpot.DoesNotExist:
                        pass
                elif task.task_type == 'fb':
                    try:
                        specific_task = task.fandb
                        task_data['name'] = specific_task.name
                        task_data['latitude'] = str(specific_task.latitude)
                        task_data['longitude'] = str(specific_task.longitude)
                    except FandB.DoesNotExist:
                        pass
                elif task.task_type == 'transport':
                    try:
                        specific_task = task.transportation
                        task_data['mode'] = specific_task.mode
                        task_data['mode_label'] = specific_task.get_mode_display()
                        task_data['transportation_mode_id'] = specific_task.transportation_mode_id
                        task_data['start_location_name'] = specific_task.start_location_name
                        task_data['end_location_name'] = specific_task.end_location_name
                        task_data['departure_time'] = format_task_time(specific_task.departure_time)
                        task_data['arrival_time'] = format_task_time(specific_task.arrival_time)
                        task_data['start_latitude'] = str(specific_task.start_latitude)
                        task_data['start_longitude'] = str(specific_task.start_longitude)
                        task_data['end_latitude'] = str(specific_task.end_latitude)
                        task_data['end_longitude'] = str(specific_task.end_longitude)
                    except Transportation.DoesNotExist:
                        pass
                day_tasks.append(task_data)
            city_days.append({
                'id': day.pk,
                'day_number': day.day_number,
                'accommodation_name': day.accommodation_name,
                'accommodation_address': day.accommodation_address,
                'accommodation_notes': day.accommodation_notes,
                'accommodation_price': format_money(day.accommodation_price) if day.accommodation_price is not None else '',
                'accommodation_latitude': str(day.accommodation_latitude) if day.accommodation_latitude is not None else '',
                'accommodation_longitude': str(day.accommodation_longitude) if day.accommodation_longitude is not None else '',
                'tasks': day_tasks
            })
        cities_data.append({
            'id': city.pk,
            'name': city.name,
            'days_spent': city.days_spent,
            'days': city_days
        })
    return cities_data


def decimal_or_blank(value):
    return str(value) if value is not None else ''


def money_or_blank(value):
    return format_money(value) if value is not None else ''


def candidate_task_data(candidate):
    fields = {
        'description': candidate.description,
        'estimated_cost': money_or_blank(candidate.estimated_cost),
    }

    if candidate.task_type in ['spot', 'fb']:
        fields.update({
            'name': candidate.name,
            'latitude': decimal_or_blank(candidate.latitude),
            'longitude': decimal_or_blank(candidate.longitude),
            'address': candidate.address,
        })
    elif candidate.task_type == 'transport':
        fields.update({
            'mode': candidate.mode,
            'transportation_mode_id': candidate.transportation_mode_id,
            'description': candidate.description or candidate.name,
            'start_location_name': candidate.start_location_name,
            'end_location_name': candidate.end_location_name,
            'departure_time': format_task_time(candidate.departure_time),
            'arrival_time': format_task_time(candidate.arrival_time),
            'start_latitude': decimal_or_blank(candidate.start_latitude),
            'start_longitude': decimal_or_blank(candidate.start_longitude),
            'end_latitude': decimal_or_blank(candidate.end_latitude),
            'end_longitude': decimal_or_blank(candidate.end_longitude),
        })

    return {
        'id': candidate.pk,
        'type': candidate.task_type,
        'type_label': candidate.get_task_type_display(),
        'label': candidate.name,
        'fields': fields,
    }


def build_candidate_tasks_data(itinerary):
    candidates_by_city = {}
    cities = itinerary.cities.all().prefetch_related('candidate_tasks')
    for city in cities:
        candidates_by_city[str(city.pk)] = [
            candidate_task_data(candidate)
            for candidate in city.candidate_tasks.all()
        ]
    return candidates_by_city


def format_money(value):
    return f'{value:.2f}' if value is not None else ''


def format_task_time(value):
    return value.strftime('%H:%M') if value else ''


def itinerary_total_cost(itinerary):
    task_total = Task.objects.filter(day__city__itinerary=itinerary).aggregate(total=Sum('estimated_cost'))['total']
    accommodation_total = Day.objects.filter(city__itinerary=itinerary).aggregate(total=Sum('accommodation_price'))['total']
    return (task_total or Decimal('0.00')) + (accommodation_total or Decimal('0.00'))


def task_response_data(task):
    estimated_cost = format_money(task.estimated_cost)
    data = {
        'id': task.pk,
        'type': task.task_type,
        'description': task.description or '',
        'title': task.get_task_type_display(),
        'coords': '',
        'details': [f'Estimated cost: {estimated_cost}'] if estimated_cost else [],
        'estimated_cost': estimated_cost,
    }

    if task.task_type == 'spot':
        specific_task = task if isinstance(task, TouristSpot) else task.touristspot
        data['title'] = specific_task.name
        data['coords'] = f'{specific_task.latitude}, {specific_task.longitude}'
    elif task.task_type == 'fb':
        specific_task = task if isinstance(task, FandB) else task.fandb
        data['title'] = specific_task.name
        data['coords'] = f'{specific_task.latitude}, {specific_task.longitude}'
    elif task.task_type == 'transport':
        specific_task = task if isinstance(task, Transportation) else task.transportation
        data['title'] = specific_task.get_mode_display()
        data['details'] = [
            f'Transportation mode ID: {specific_task.transportation_mode_id}' if specific_task.transportation_mode_id else '',
            f'Start: {specific_task.start_location_name}' if specific_task.start_location_name else '',
            f'End: {specific_task.end_location_name}' if specific_task.end_location_name else '',
            f'Departure: {format_task_time(specific_task.departure_time)}' if specific_task.departure_time else '',
            f'Arrival: {format_task_time(specific_task.arrival_time)}' if specific_task.arrival_time else '',
            f'Estimated cost: {estimated_cost}' if estimated_cost else '',
        ]
        data['coords'] = (
            f'From {specific_task.start_latitude}, {specific_task.start_longitude} '
            f'to {specific_task.end_latitude}, {specific_task.end_longitude}'
        )

    data['details'] = [detail for detail in data['details'] if detail]
    return data


def form_error_response(form):
    errors = []
    for field_name, field_errors in form.errors.items():
        if field_name == '__all__':
            label = 'Task'
        else:
            label = form.fields[field_name].label or field_name.replace('_', ' ').title()
        errors.append(f'{label}: {" ".join(field_errors)}')
    return '; '.join(errors) if errors else 'Check the task details and try again.'


def is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'


def itinerary_list(request):
    itineraries = Itinerary.objects.all().order_by('-created_at')
    return render(request, 'itinerary_app/itinerary_list.html', {'itineraries': itineraries})


def place_data(place):
    return {
        'id': place.pk, 'name': place.name, 'latitude': str(place.latitude),
        'longitude': str(place.longitude),
        'visited_on': place.visited_on.isoformat() if place.visited_on else '',
        'activities': place.activities, 'impression': place.impression,
    }


@require_http_methods(['GET', 'POST', 'DELETE'])
def places(request, pk=None):
    if pk is None and request.method == 'GET':
        return JsonResponse({'places': [place_data(place) for place in Place.objects.all()]})
    if pk is None and request.method == 'DELETE':
        return JsonResponse({'error': 'A place is required.'}, status=400)
    place = get_object_or_404(Place, pk=pk) if pk is not None else None
    if request.method == 'GET':
        return JsonResponse(place_data(place))
    if request.method == 'DELETE':
        place.delete()
        return JsonResponse({'deleted': True})
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Expected a place object.'}, status=400)
    form = PlaceForm(data, instance=place)
    if not form.is_valid():
        return JsonResponse({'error': form_error_response(form), 'fields': form.errors}, status=400)
    return JsonResponse(place_data(form.save()), status=200 if place else 201)

def itinerary_create(request):
    if request.method == 'POST':
        form = ItineraryForm(request.POST)
        if form.is_valid():
            itinerary = form.save()
            # New itineraries start in 'city_planning' mode
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)
    else:
        form = ItineraryForm()
    return render(request, 'itinerary_app/itinerary_create.html', {'form': form})


def itinerary_context(itinerary, include_forms=False):
    for city in itinerary.cities.all():
        ensure_city_day_slots(city)

    cities = itinerary.cities.all().prefetch_related('days__tasks', 'candidate_tasks')
    context = {
        'itinerary': itinerary,
        'cities': cities,
        'cities_json': json.dumps(build_cities_data(itinerary)),
        'candidate_tasks_json': json.dumps(build_candidate_tasks_data(itinerary)),
        'total_estimated_cost': itinerary_total_cost(itinerary),
    }

    if include_forms:
        context.update({
            'trip_info_form': ItineraryInfoForm(instance=itinerary),
            'city_form': CityForm(),
            'tourist_spot_form': TouristSpotForm(auto_id='id_spot_%s'),
            'fandb_form': FandBForm(auto_id='id_fb_%s'),
            'transportation_form': TransportationForm(auto_id='id_transport_%s'),
            'transportation_mode_choices': Transportation.MODE_CHOICES,
            'transportation_mode_values': [value for value, _label in Transportation.MODE_CHOICES],
        })

    return context


def update_itinerary(request, pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        form = ItineraryInfoForm(request.POST, instance=itinerary)
        if form.is_valid():
            form.save()
            messages.success(request, 'Trip information updated.')
        else:
            add_form_error_message(request, form, 'Check the trip information and try again.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def itinerary_detail(request, pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    return render(request, 'itinerary_app/itinerary_detail.html', itinerary_context(itinerary, include_forms=True))


def itinerary_print_preview(request, pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    return render(request, 'itinerary_app/itinerary_print.html', itinerary_context(itinerary))

def add_city(request, pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        form = CityForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                city = form.save(commit=False)
                city.itinerary = itinerary
                city.order = itinerary.cities.count() # Simple ordering
                city.save()
                # Create days for the new city
                for i in range(1, city.days_spent + 1):
                    Day.objects.create(city=city, day_number=i)
            messages.success(request, f'{city.name} was added to this itinerary.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)
        messages.error(request, 'City name and number of days are required.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk) # Redirect back on GET or invalid form

def update_city(request, pk, city_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    city = get_object_or_404(City, pk=city_pk, itinerary=itinerary)
    if request.method == 'POST':
        form = CityForm(request.POST, instance=city)
        if form.is_valid():
            with transaction.atomic():
                days_spent = form.cleaned_data['days_spent']
                synced, error_message = sync_city_days(city, days_spent)
                if not synced:
                    messages.error(request, error_message)
                    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

                city.name = form.cleaned_data['name']
                city.days_spent = days_spent
                city.save(update_fields=['name', 'days_spent'])

            messages.success(request, f'{city.name} was updated.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)
        add_form_error_message(request, form, 'City name and number of days are required.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def move_city(request, pk, city_pk, direction):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    city = get_object_or_404(City, pk=city_pk, itinerary=itinerary)
    if request.method == 'POST':
        with transaction.atomic():
            normalize_city_orders(itinerary)
            ordered_cities = list(itinerary.cities.order_by('order', 'pk'))
            current_index = ordered_cities.index(city)
            target_index = current_index

            if direction == 'up' and current_index > 0:
                target_index = current_index - 1
            elif direction == 'down' and current_index < len(ordered_cities) - 1:
                target_index = current_index + 1

            if target_index != current_index:
                ordered_cities[current_index], ordered_cities[target_index] = ordered_cities[target_index], ordered_cities[current_index]
                for order, ordered_city in enumerate(ordered_cities):
                    if ordered_city.order != order:
                        ordered_city.order = order
                        ordered_city.save(update_fields=['order'])
                messages.success(request, f'{city.name} was moved.')
            else:
                messages.info(request, f'{city.name} is already in that position.')

    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)


def add_candidate_task(request, pk, city_pk, task_type):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    city = get_object_or_404(City, pk=city_pk, itinerary=itinerary)
    valid_task_types = {value for value, _label in CandidateTask.TASK_TYPE_CHOICES}
    if task_type not in valid_task_types:
        messages.error(request, 'Choose a valid candidate task type.')
        return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

    if request.method == 'POST':
        form = CandidateTaskForm(request.POST, task_type=task_type)
        if form.is_valid():
            candidate = form.save(commit=False)
            candidate.city = city
            candidate.task_type = task_type
            candidate.order = city.candidate_tasks.count()
            candidate.save()
            messages.success(request, f'{candidate.name} was saved as a candidate task for {city.name}.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        add_form_error_message(request, form, 'Check the candidate task details and try again.')

    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)


def update_candidate_task(request, pk, candidate_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    candidate = get_object_or_404(CandidateTask, pk=candidate_pk, city__itinerary=itinerary)

    if request.method == 'POST':
        form = CandidateTaskForm(request.POST, instance=candidate, task_type=candidate.task_type)
        if form.is_valid():
            form.save()
            messages.success(request, f'{candidate.name} candidate was updated.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        add_form_error_message(request, form, 'Check the candidate task details and try again.')

    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)


def delete_candidate_task(request, pk, candidate_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        candidate = get_object_or_404(CandidateTask, pk=candidate_pk, city__itinerary=itinerary)
        city = candidate.city
        candidate_name = candidate.name
        candidate.delete()
        normalize_candidate_task_orders(city)
        messages.success(request, f'{candidate_name} was removed from candidate tasks.')

    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)


def add_task(request, pk, task_type):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    # Ensure tasks can only be added if status is 'task_planning'
    if itinerary.status != 'task_planning':
        messages.error(request, 'Switch to task planning before adding daily tasks.')
        return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk) # Or show an error

    form_class = TASK_FORMS.get(task_type)
    if form_class is None:
        return JsonResponse({'error': 'Invalid task type'}, status=400)

    if request.method == 'POST':
        day_id = request.POST.get('day')
        if not day_id:
            messages.error(request, 'Choose a day before adding a task.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        day = get_object_or_404(Day, pk=day_id, city__itinerary=itinerary)
        form = form_class(request.POST)

        if form.is_valid():
            with transaction.atomic():
                task = form.save(commit=False)
                task.day = day
                task.task_type = task_type
                task.order = day.tasks.count()
                task.save()
                candidate_consumed = consume_candidate_task(request, day, task_type)

            if candidate_consumed:
                messages.success(request, 'Task added to the selected day and removed from candidate tasks.')
            else:
                messages.success(request, 'Task added to the selected day.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        add_form_error_message(request, form, 'Complete the required task fields and choose a map location.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def update_task(request, pk, task_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    task = get_object_or_404(Task, pk=task_pk, day__city__itinerary=itinerary)
    form_class = TASK_FORMS.get(task.task_type)
    model_class = TASK_MODELS.get(task.task_type)
    if form_class is None or model_class is None:
        messages.error(request, 'This task type cannot be edited.')
        return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

    if request.method == 'POST':
        specific_task = get_object_or_404(model_class, pk=task.pk)
        form = form_class(request.POST, instance=specific_task)
        if form.is_valid():
            specific_task = form.save()
            if is_ajax(request):
                return JsonResponse({
                    'message': 'Task updated.',
                    'task': task_response_data(specific_task),
                    'cities': build_cities_data(itinerary),
                    'total_estimated_cost': format_money(itinerary_total_cost(itinerary)),
                })
            messages.success(request, 'Task updated.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        if is_ajax(request):
            return JsonResponse({'error': form_error_response(form)}, status=400)
        add_form_error_message(request, form, 'Check the task details and try again.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def move_task(request, pk, task_pk, direction):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    task = get_object_or_404(Task, pk=task_pk, day__city__itinerary=itinerary)
    if request.method == 'POST':
        day = task.day
        with transaction.atomic():
            normalize_task_orders(day)
            ordered_tasks = list(day.tasks.order_by('order', 'pk'))
            current_index = next(index for index, ordered_task in enumerate(ordered_tasks) if ordered_task.pk == task.pk)
            target_index = current_index

            if direction == 'up' and current_index > 0:
                target_index = current_index - 1
            elif direction == 'down' and current_index < len(ordered_tasks) - 1:
                target_index = current_index + 1

            if target_index != current_index:
                ordered_tasks[current_index], ordered_tasks[target_index] = ordered_tasks[target_index], ordered_tasks[current_index]
                for order, ordered_task in enumerate(ordered_tasks):
                    if ordered_task.order != order:
                        ordered_task.order = order
                        ordered_task.save(update_fields=['order'])
                messages.success(request, 'Task order updated.')
            else:
                messages.info(request, 'Task is already in that position.')

    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def change_task_day(request, pk, task_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    task = get_object_or_404(Task, pk=task_pk, day__city__itinerary=itinerary)
    if request.method == 'POST':
        target_day_id = request.POST.get('target_day')
        if not target_day_id:
            messages.error(request, 'Choose a day before moving the task.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        old_day = task.day
        target_day = get_object_or_404(Day, pk=target_day_id, city=old_day.city, city__itinerary=itinerary)
        if target_day.pk == old_day.pk:
            messages.info(request, 'Task is already on that day.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

        with transaction.atomic():
            normalize_task_orders(old_day)
            normalize_task_orders(target_day)
            task.day = target_day
            task.order = target_day.tasks.count()
            task.save(update_fields=['day', 'order'])
            normalize_task_orders(old_day)
            normalize_task_orders(target_day)

        messages.success(request, f'Task moved to day {target_day.day_number}.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def delete_task(request, pk, task_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        task = get_object_or_404(Task, pk=task_pk, day__city__itinerary=itinerary)
        day = task.day
        task_label = task.get_task_type_display()
        task.delete()

        normalize_task_orders(day)

        messages.success(request, f'{task_label} removed from the day.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def update_accommodation(request, pk, day_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        day = get_object_or_404(Day, pk=day_pk, city__itinerary=itinerary)
        form = DayAccommodationForm(request.POST, instance=day)
        if form.is_valid():
            form.save()
            messages.success(request, f'Accommodation updated for {day.city.name} day {day.day_number}.')
        else:
            add_form_error_message(request, form, 'Check the accommodation details and try again.')
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)

def set_itinerary_status(request, pk, status):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    if request.method == 'POST':
        if status in ['city_planning', 'task_planning']:
            itinerary.status = status
            itinerary.save()
            messages.success(request, f'Itinerary moved to {itinerary.get_status_display()}.')
            return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)
    return redirect('itinerary_app:itinerary_detail', pk=itinerary.pk)


def geocode_location(request):
    if request.method == 'POST' and request.headers.get('x-requested-with') == 'XMLHttpRequest':
        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)

        query = data.get('query')
        if query:
            # Using OpenStreetMap Nominatim API
            nominatim_url = f"https://nominatim.openstreetmap.org/search?q={query}&format=json&limit=5"
            headers = {'User-Agent': 'TravelItineraryApp/1.0'}
            try:
                response = requests.get(nominatim_url, headers=headers, timeout=10)
                response.raise_for_status() # Raise an exception for HTTP errors
                results = response.json()
                return JsonResponse({'results': results})
            except requests.exceptions.RequestException as e:
                return JsonResponse({'error': str(e)}, status=500)
        return JsonResponse({'error': 'No query provided'}, status=400)
    return JsonResponse({'error': 'Invalid request'}, status=400)


def parse_inspiration_suggestions(raw_content):
    if not raw_content:
        return []

    payload = raw_content
    if isinstance(payload, str):
        payload = payload.strip()

    if isinstance(payload, str):
        try:
            decoded = json.loads(payload)
            payload = decoded
        except json.JSONDecodeError:
            payload = payload

    if isinstance(payload, dict):
        payload = payload.get('suggestions', [])

    if isinstance(payload, list):
        return payload[:12]

    suggestions = []
    for raw_line in str(raw_content).splitlines():
        cleaned = re.sub(r'^\s*(?:[-*]|\d+[.)])\s*', '', raw_line).strip()
        if cleaned:
            suggestions.append({'task_type': 'spot', 'name': cleaned})
    return suggestions[:12]


def serialize_suggestion_value(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, 'strftime'):
        return value.strftime('%H:%M')
    return value


def validated_inspiration_suggestions(raw_content):
    raw_suggestions = parse_inspiration_suggestions(raw_content)
    valid_task_types = {value for value, _label in CandidateTask.TASK_TYPE_CHOICES}
    cleaned_suggestions = []

    for raw_item in raw_suggestions:
        if not isinstance(raw_item, dict):
            continue

        task_type = str(raw_item.get('task_type', 'spot')).strip().lower()
        if task_type not in valid_task_types:
            continue

        form_data = {
            'name': raw_item.get('name', ''),
            'description': raw_item.get('description', ''),
            'estimated_cost': raw_item.get('estimated_cost', ''),
        }

        if task_type in ['spot', 'fb']:
            form_data.update({
                'latitude': raw_item.get('latitude', ''),
                'longitude': raw_item.get('longitude', ''),
                'address': raw_item.get('address', ''),
            })
        elif task_type == 'transport':
            form_data.update({
                'mode': raw_item.get('mode', ''),
                'transportation_mode_id': raw_item.get('transportation_mode_id', ''),
                'start_location_name': raw_item.get('start_location_name', ''),
                'end_location_name': raw_item.get('end_location_name', ''),
                'departure_time': raw_item.get('departure_time', ''),
                'arrival_time': raw_item.get('arrival_time', ''),
                'start_latitude': raw_item.get('start_latitude', ''),
                'start_longitude': raw_item.get('start_longitude', ''),
                'end_latitude': raw_item.get('end_latitude', ''),
                'end_longitude': raw_item.get('end_longitude', ''),
            })

        form = CandidateTaskForm(form_data, task_type=task_type)
        if not form.is_valid():
            continue

        cleaned = form.cleaned_data
        suggestion = {
            'task_type': task_type,
            'name': cleaned['name'],
            'description': cleaned.get('description', '') or '',
            'estimated_cost': serialize_suggestion_value(cleaned.get('estimated_cost')),
        }

        if task_type in ['spot', 'fb']:
            suggestion.update({
                'latitude': serialize_suggestion_value(cleaned.get('latitude')),
                'longitude': serialize_suggestion_value(cleaned.get('longitude')),
                'address': cleaned.get('address', '') or '',
            })
        elif task_type == 'transport':
            suggestion.update({
                'mode': cleaned.get('mode', '') or '',
                'transportation_mode_id': cleaned.get('transportation_mode_id', '') or '',
                'start_location_name': cleaned.get('start_location_name', '') or '',
                'end_location_name': cleaned.get('end_location_name', '') or '',
                'departure_time': serialize_suggestion_value(cleaned.get('departure_time')),
                'arrival_time': serialize_suggestion_value(cleaned.get('arrival_time')),
                'start_latitude': serialize_suggestion_value(cleaned.get('start_latitude')),
                'start_longitude': serialize_suggestion_value(cleaned.get('start_longitude')),
                'end_latitude': serialize_suggestion_value(cleaned.get('end_latitude')),
                'end_longitude': serialize_suggestion_value(cleaned.get('end_longitude')),
            })

        cleaned_suggestions.append(suggestion)
        if len(cleaned_suggestions) >= 8:
            break

    return cleaned_suggestions


def inspire_city(request, pk):
    get_object_or_404(Itinerary, pk=pk)

    if request.method != 'POST' or not is_ajax(request):
        return JsonResponse({'error': 'Invalid request'}, status=400)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({'error': 'Invalid request body'}, status=400)
    city_name = (data.get('city') or '').strip()
    if not city_name:
        return JsonResponse({'error': 'City name is required.'}, status=400)
    if len(city_name) > 100:
        return JsonResponse({'error': 'City name must be 100 characters or fewer.'}, status=400)

    schema = {
        'type': 'object',
        'properties': {
            'suggestions': {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'task_type': {'type': 'string', 'enum': ['spot', 'fb', 'transport']},
                        'name': {'type': 'string'},
                        'description': {'type': 'string'},
                        'estimated_cost': {'type': ['number', 'null']},
                        'mode': {'type': 'string', 'enum': [value for value, _ in Transportation.MODE_CHOICES]},
                    },
                    'required': ['task_type', 'name'],
                    'additionalProperties': False,
                },
            },
        },
        'required': ['suggestions'],
        'additionalProperties': False,
    }
    instructions = (
        'You are a travel-planning assistant. Suggest up to six concise candidate activities for the given city. '
        'Return only valid JSON matching the supplied schema. Suggestions are ideas, not verified facts. '
        'Do not invent coordinates, addresses, prices, or schedules.'
    )
    prompt = f"Suggest candidate tourist spots, food stops, and transport ideas for this city: {city_name}"

    try:
        from chat import ask

        content = ask(instructions, prompt, schema)
    except OSError as exc:
        return JsonResponse({'error': f"Could not reach PAI's configured Ollama model: {exc}"}, status=502)
    except (ValueError, KeyError) as exc:
        return JsonResponse({'error': f'Ollama returned an invalid response: {exc}'}, status=502)

    suggestions = validated_inspiration_suggestions(content)
    if not suggestions:
        return JsonResponse({'error': 'No valid Ollama suggestions were returned. Please try again.'}, status=502)

    return JsonResponse({
        'city': city_name,
        'suggestions': suggestions,
        'activities': [suggestion['name'] for suggestion in suggestions],
    })


def save_inspired_candidates(request, pk, city_pk):
    itinerary = get_object_or_404(Itinerary, pk=pk)
    city = get_object_or_404(City, pk=city_pk, itinerary=itinerary)

    if request.method != 'POST' or not is_ajax(request):
        return JsonResponse({'error': 'Invalid request'}, status=400)

    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    suggestions = data.get('suggestions', [])
    if not isinstance(suggestions, list) or not suggestions:
        return JsonResponse({'error': 'No suggestions were provided.'}, status=400)

    existing_keys = {
        (task_type, name.strip().casefold())
        for task_type, name in city.candidate_tasks.values_list('task_type', 'name')
    }

    created_candidates = []
    next_order = city.candidate_tasks.count()

    with transaction.atomic():
        for suggestion in suggestions:
            if not isinstance(suggestion, dict):
                continue

            task_type = str(suggestion.get('task_type', '')).strip().lower()
            if task_type not in {value for value, _label in CandidateTask.TASK_TYPE_CHOICES}:
                continue

            form_data = {
                'name': suggestion.get('name', ''),
                'description': suggestion.get('description', ''),
                'estimated_cost': suggestion.get('estimated_cost', ''),
                'latitude': suggestion.get('latitude', ''),
                'longitude': suggestion.get('longitude', ''),
                'address': suggestion.get('address', ''),
                'mode': suggestion.get('mode', ''),
                'transportation_mode_id': suggestion.get('transportation_mode_id', ''),
                'start_location_name': suggestion.get('start_location_name', ''),
                'end_location_name': suggestion.get('end_location_name', ''),
                'departure_time': suggestion.get('departure_time', ''),
                'arrival_time': suggestion.get('arrival_time', ''),
                'start_latitude': suggestion.get('start_latitude', ''),
                'start_longitude': suggestion.get('start_longitude', ''),
                'end_latitude': suggestion.get('end_latitude', ''),
                'end_longitude': suggestion.get('end_longitude', ''),
            }

            form = CandidateTaskForm(form_data, task_type=task_type)
            if not form.is_valid():
                continue

            name_key = form.cleaned_data['name'].strip().casefold()
            dedupe_key = (task_type, name_key)
            if dedupe_key in existing_keys:
                continue

            candidate = form.save(commit=False)
            candidate.city = city
            candidate.task_type = task_type
            candidate.order = next_order
            candidate.save()

            existing_keys.add(dedupe_key)
            next_order += 1
            created_candidates.append(candidate_task_data(candidate))

    if not created_candidates:
        return JsonResponse({'error': 'No new valid suggestions to save.'}, status=400)

    return JsonResponse({
        'city_id': str(city.pk),
        'created_count': len(created_candidates),
        'candidates': created_candidates,
    })
