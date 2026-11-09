import json
from pathlib import Path
from unittest.mock import Mock, patch

from django.test import Client, TestCase
from django.urls import reverse

from .models import CandidateTask, City, Day, FandB, Itinerary, Place, Task, TouristSpot, Transportation


class PlaceTests(TestCase):
    def setUp(self):
        self.url = reverse('itinerary_app:places')
        self.data = {
            'name': '<script>Place</script>', 'latitude': '1.234567', 'longitude': '103.123456',
            'visited_on': '2024-02-29', 'activities': 'Walked around', 'impression': 'Lovely',
        }

    def post_json(self, url, data):
        return self.client.post(url, json.dumps(data), content_type='application/json')

    @patch('chat.ask')
    def test_create_list_update_delete_without_ai_or_itinerary(self, ask):
        response = self.post_json(self.url, self.data)
        self.assertEqual(response.status_code, 201)
        pk = response.json()['id']
        self.assertEqual(Itinerary.objects.count(), 0)
        self.assertEqual(self.client.get(self.url).json()['places'][0], response.json())
        detail = reverse('itinerary_app:place_detail', args=[pk])
        self.assertEqual(self.client.get(detail).json()['impression'], 'Lovely')
        updated = {**self.data, 'impression': 'Great', 'visited_on': ''}
        self.assertEqual(self.post_json(detail, updated).status_code, 200)
        self.assertEqual(Place.objects.get(pk=pk).impression, 'Great')
        self.assertIsNone(Place.objects.get(pk=pk).visited_on)
        self.assertEqual(self.client.delete(detail).status_code, 200)
        self.assertEqual(Place.objects.count(), 0)
        ask.assert_not_called()

    def test_invalid_inputs_and_unknown_place(self):
        for field, value in [('latitude', '91'), ('longitude', '-181'), ('latitude', '1e100'),
                             ('longitude', 'NaN'), ('visited_on', '2024-02-30'), ('name', '')]:
            with self.subTest(field=field, value=value):
                response = self.post_json(self.url, {**self.data, field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json()['fields'])
        self.assertEqual(self.client.post(self.url, '{', content_type='application/json').status_code, 400)
        self.assertEqual(self.post_json(self.url, []).status_code, 400)
        self.assertEqual(self.client.get(reverse('itinerary_app:place_detail', args=[999])).status_code, 404)
        self.assertEqual(Place.objects.count(), 0)

    def test_page_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get(reverse('itinerary_app:itinerary_list'))
        self.assertContains(response, 'Places')
        self.assertContains(response, 'places-map')
        self.assertContains(response, 'Create New Itinerary')
        self.assertEqual(client.post(self.url, json.dumps(self.data), content_type='application/json').status_code, 403)
        token = client.cookies['csrftoken'].value
        response = client.post(self.url, json.dumps(self.data), content_type='application/json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        detail = reverse('itinerary_app:place_detail', args=[response.json()['id']])
        self.assertEqual(client.delete(detail).status_code, 403)
        self.assertEqual(client.delete(detail, HTTP_X_CSRFTOKEN=token).status_code, 200)


class ItineraryFlowTests(TestCase):
    def setUp(self):
        self.itinerary = Itinerary.objects.create(name='Singapore Weekend')
        self.city = City.objects.create(
            itinerary=self.itinerary,
            name='Singapore',
            days_spent=2,
            order=0,
        )
        self.day = Day.objects.create(city=self.city, day_number=1)
        self.second_day = Day.objects.create(city=self.city, day_number=2)

    def test_add_city_creates_matching_day_slots(self):
        response = self.client.post(
            reverse('itinerary_app:add_city', args=[self.itinerary.pk]),
            {'name': 'Kuala Lumpur', 'days_spent': 3},
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        city = City.objects.get(name='Kuala Lumpur')
        self.assertEqual(city.days.count(), 3)
        self.assertEqual(list(city.days.values_list('day_number', flat=True)), [1, 2, 3])

    @patch('chat.ask')
    def test_inspire_city_uses_ollama_with_only_the_requested_city(self, mock_ask):
        Place.objects.create(
            name='Private pin', latitude=1, longitude=103,
            activities='Private activity', impression='Private impression',
        )
        mock_ask.return_value = json.dumps({
            'suggestions': [
                {
                    'task_type': 'spot',
                    'name': 'Gardens by the Bay',
                    'description': 'Explore the conservatories',
                    'estimated_cost': None,
                },
                {
                    'task_type': 'transport',
                    'name': 'Take the MRT',
                    'mode': 'train',
                },
            ]
        })

        response = self.client.post(
            reverse('itinerary_app:inspire_city', args=[self.itinerary.pk]),
            data=json.dumps({'city': 'Singapore'}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload['city'], 'Singapore')
        self.assertEqual(len(payload['suggestions']), 2)
        self.assertEqual(payload['suggestions'][0]['task_type'], 'spot')
        self.assertIn('Gardens by the Bay', payload['activities'])
        instructions, prompt, schema = mock_ask.call_args.args
        self.assertIn('ideas, not verified facts', instructions)
        self.assertEqual(prompt, 'Suggest candidate tourist spots, food stops, and transport ideas for this city: Singapore')
        self.assertEqual(schema['type'], 'object')
        self.assertEqual(mock_ask.call_count, 1)

    def test_inspire_city_rejects_invalid_city_before_calling_ollama(self):
        with patch('chat.ask') as mock_ask:
            response = self.client.post(
                reverse('itinerary_app:inspire_city', args=[self.itinerary.pk]),
                data=json.dumps({'city': 'S' * 101}),
                content_type='application/json',
                HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            )

        self.assertEqual(response.status_code, 400)
        mock_ask.assert_not_called()

    @patch('chat.ask', return_value='{"suggestions":[{"task_type":"invalid","name":"Nope"}]}')
    def test_inspire_city_rejects_when_no_valid_suggestions(self, mock_ask):
        response = self.client.post(
            reverse('itinerary_app:inspire_city', args=[self.itinerary.pk]),
            data=json.dumps({'city': 'Singapore'}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 502)
        self.assertIn('No valid Ollama suggestions', payload['error'])

    def test_save_inspired_candidates_creates_candidate_tasks(self):
        response = self.client.post(
            reverse('itinerary_app:save_inspired_candidates', args=[self.itinerary.pk, self.city.pk]),
            data=json.dumps({
                'suggestions': [
                    {
                        'task_type': 'spot',
                        'name': 'Kellie Castle',
                        'description': 'Historic mansion',
                        'estimated_cost': '12.00',
                    },
                    {
                        'task_type': 'fb',
                        'name': 'Ipoh White Coffee',
                        'description': 'Try local coffee',
                    },
                ]
            }),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload['created_count'], 2)
        self.assertEqual(CandidateTask.objects.filter(city=self.city).count(), 2)
        self.assertTrue(CandidateTask.objects.filter(city=self.city, name='Kellie Castle', task_type='spot').exists())
        self.assertTrue(CandidateTask.objects.filter(city=self.city, name='Ipoh White Coffee', task_type='fb').exists())

    def test_save_inspired_candidates_skips_duplicates(self):
        CandidateTask.objects.create(city=self.city, task_type='spot', name='Kellie Castle', description='Existing')

        response = self.client.post(
            reverse('itinerary_app:save_inspired_candidates', args=[self.itinerary.pk, self.city.pk]),
            data=json.dumps({
                'suggestions': [
                    {
                        'task_type': 'spot',
                        'name': 'Kellie Castle',
                        'description': 'Duplicate item',
                    },
                ]
            }),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 400)
        self.assertIn('No new valid suggestions', payload['error'])

    def test_update_city_increases_stay_and_creates_day_slots(self):
        response = self.client.post(
            reverse('itinerary_app:update_city', args=[self.itinerary.pk, self.city.pk]),
            {'name': 'Singapore Extended', 'days_spent': 4},
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.city.refresh_from_db()
        self.assertEqual(self.city.name, 'Singapore Extended')
        self.assertEqual(self.city.days_spent, 4)
        self.assertEqual(list(self.city.days.values_list('day_number', flat=True)), [1, 2, 3, 4])

    def test_detail_page_recreates_missing_city_day_slots(self):
        self.city.days.all().delete()
        self.itinerary.status = 'task_planning'
        self.itinerary.save()

        response = self.client.get(reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(self.city.days.order_by('day_number').values_list('day_number', flat=True)), [1, 2])

    def test_update_city_decreases_stay_when_removed_days_are_empty(self):
        response = self.client.post(
            reverse('itinerary_app:update_city', args=[self.itinerary.pk, self.city.pk]),
            {'name': 'Singapore', 'days_spent': 1},
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.city.refresh_from_db()
        self.assertEqual(self.city.days_spent, 1)
        self.assertEqual(list(self.city.days.values_list('day_number', flat=True)), [1])

    def test_update_city_blocks_shortening_when_removed_day_has_plans(self):
        self.second_day.accommodation_name = 'Airport Hotel'
        self.second_day.save()

        response = self.client.post(
            reverse('itinerary_app:update_city', args=[self.itinerary.pk, self.city.pk]),
            {'name': 'Singapore', 'days_spent': 1},
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.city.refresh_from_db()
        self.assertEqual(self.city.days_spent, 2)
        self.assertTrue(self.city.days.filter(day_number=2).exists())

    def test_move_city_changes_city_order(self):
        second_city = City.objects.create(
            itinerary=self.itinerary,
            name='Kuala Lumpur',
            days_spent=1,
            order=1,
        )
        Day.objects.create(city=second_city, day_number=1)

        response = self.client.post(
            reverse('itinerary_app:move_city', args=[self.itinerary.pk, second_city.pk, 'up']),
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertEqual(
            list(self.itinerary.cities.order_by('order').values_list('name', flat=True)),
            ['Kuala Lumpur', 'Singapore'],
        )

    def test_add_candidate_task_saves_city_level_idea_without_task_planning(self):
        response = self.client.post(
            reverse('itinerary_app:add_candidate_task', args=[self.itinerary.pk, self.city.pk, 'spot']),
            {
                'name': 'Gardens by the Bay',
                'description': 'Good evening option if there is time',
                'estimated_cost': '18.50',
                'latitude': '1.281600',
                'longitude': '103.863600',
                'address': '18 Marina Gardens Drive',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        candidate = CandidateTask.objects.get()
        self.assertEqual(candidate.city, self.city)
        self.assertEqual(candidate.task_type, 'spot')
        self.assertEqual(candidate.name, 'Gardens by the Bay')
        self.assertEqual(str(candidate.estimated_cost), '18.50')
        self.assertEqual(str(candidate.latitude), '1.281600')
        self.assertEqual(Task.objects.count(), 0)

    def test_add_transport_candidate_can_be_incomplete(self):
        response = self.client.post(
            reverse('itinerary_app:add_candidate_task', args=[self.itinerary.pk, self.city.pk, 'transport']),
            {
                'name': 'Airport transfer',
                'description': 'Decide timing after flights are booked',
                'mode': 'train',
                'estimated_cost': '',
                'start_location_name': 'Changi Airport',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        candidate = CandidateTask.objects.get()
        self.assertEqual(candidate.task_type, 'transport')
        self.assertEqual(candidate.mode, 'train')
        self.assertIsNone(candidate.estimated_cost)
        self.assertEqual(candidate.start_location_name, 'Changi Airport')

    def test_update_candidate_task_edits_existing_city_level_idea(self):
        candidate = CandidateTask.objects.create(
            city=self.city,
            task_type='spot',
            name='Gardens by the Bay',
            description='Maybe at night',
            estimated_cost='18.50',
            latitude='1.281600',
            longitude='103.863600',
            address='18 Marina Gardens Drive',
        )

        response = self.client.post(
            reverse('itinerary_app:update_candidate_task', args=[self.itinerary.pk, candidate.pk]),
            {
                'name': 'Singapore Botanic Gardens',
                'description': 'Morning walk candidate',
                'estimated_cost': '0.00',
                'latitude': '1.313800',
                'longitude': '103.815900',
                'address': '1 Cluny Road',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        candidate.refresh_from_db()
        self.assertEqual(candidate.name, 'Singapore Botanic Gardens')
        self.assertEqual(candidate.description, 'Morning walk candidate')
        self.assertEqual(str(candidate.estimated_cost), '0.00')
        self.assertEqual(str(candidate.latitude), '1.313800')
        self.assertEqual(candidate.task_type, 'spot')
        self.assertEqual(candidate.city, self.city)

    def test_delete_candidate_task_removes_city_level_idea(self):
        candidate = CandidateTask.objects.create(
            city=self.city,
            task_type='fb',
            name='Maxwell Food Centre',
            description='Lunch option',
        )

        response = self.client.post(
            reverse('itinerary_app:delete_candidate_task', args=[self.itinerary.pk, candidate.pk]),
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertFalse(CandidateTask.objects.exists())

    def test_add_task_requires_task_planning_status(self):
        response = self.client.post(
            reverse('itinerary_app:add_task', args=[self.itinerary.pk, 'spot']),
            {
                'day': self.day.pk,
                'name': 'Merlion Park',
                'description': 'Evening walk',
                'estimated_cost': '12.50',
                'latitude': '1.286920',
                'longitude': '103.854570',
                'address': 'Merlion Park, Singapore',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(TouristSpot.objects.count(), 0)

    def test_add_tourist_spot_creates_task_and_child_row(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()

        response = self.client.post(
            reverse('itinerary_app:add_task', args=[self.itinerary.pk, 'spot']),
            {
                'day': self.day.pk,
                'name': 'Merlion Park',
                'description': 'Evening walk',
                'estimated_cost': '12.50',
                'latitude': '1.286920',
                'longitude': '103.854570',
                'address': 'Merlion Park, Singapore',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        task = Task.objects.get()
        spot = TouristSpot.objects.get(pk=task.pk)
        self.assertEqual(task.day, self.day)
        self.assertEqual(task.task_type, 'spot')
        self.assertEqual(task.description, 'Evening walk')
        self.assertEqual(spot.name, 'Merlion Park')
        self.assertEqual(str(spot.estimated_cost), '12.50')
        self.assertEqual(str(spot.latitude), '1.286920')

    def test_add_food_and_transport_tasks(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()

        self.client.post(
            reverse('itinerary_app:add_task', args=[self.itinerary.pk, 'fb']),
            {
                'day': self.day.pk,
                'name': 'Maxwell Food Centre',
                'description': 'Lunch',
                'estimated_cost': '8.75',
                'latitude': '1.280300',
                'longitude': '103.844900',
                'address': 'Maxwell Food Centre, Singapore',
            },
        )
        self.client.post(
            reverse('itinerary_app:add_task', args=[self.itinerary.pk, 'transport']),
            {
                'day': self.day.pk,
                'mode': 'walking',
                'description': 'Walk to the waterfront',
                'estimated_cost': '0.00',
                'start_location_name': 'Maxwell Food Centre',
                'end_location_name': 'Merlion Park',
                'departure_time': '14:30',
                'arrival_time': '14:55',
                'start_latitude': '1.280300',
                'start_longitude': '103.844900',
                'end_latitude': '1.286920',
                'end_longitude': '103.854570',
            },
        )

        self.assertEqual(Task.objects.count(), 2)
        self.assertEqual(FandB.objects.get().name, 'Maxwell Food Centre')
        self.assertEqual(Transportation.objects.get().mode, 'walking')

    def test_transport_mode_must_be_from_choice_list(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()

        response = self.client.post(
            reverse('itinerary_app:add_task', args=[self.itinerary.pk, 'transport']),
            {
                'day': self.day.pk,
                'mode': 'skateboard',
                'description': 'Invalid mode',
                'estimated_cost': '3.00',
                'start_location_name': 'Start',
                'end_location_name': 'End',
                'departure_time': '09:00',
                'arrival_time': '09:30',
                'start_latitude': '1.280300',
                'start_longitude': '103.844900',
                'end_latitude': '1.286920',
                'end_longitude': '103.854570',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(Transportation.objects.count(), 0)

    def test_delete_task_removes_task_and_child_row(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        spot = TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )

        response = self.client.post(
            reverse('itinerary_app:delete_task', args=[self.itinerary.pk, spot.pk]),
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(TouristSpot.objects.count(), 0)

    def test_update_task_edits_existing_task_details(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        spot = TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )

        response = self.client.post(
            reverse('itinerary_app:update_task', args=[self.itinerary.pk, spot.pk]),
            {
                'name': 'Gardens by the Bay',
                'description': 'Night garden walk',
                'estimated_cost': '21.25',
                'latitude': '1.281600',
                'longitude': '103.863600',
                'address': '18 Marina Gardens Drive',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        spot.refresh_from_db()
        self.assertEqual(spot.name, 'Gardens by the Bay')
        self.assertEqual(spot.description, 'Night garden walk')
        self.assertEqual(str(spot.estimated_cost), '21.25')
        self.assertEqual(str(spot.latitude), '1.281600')

    def test_ajax_update_task_returns_updated_task_and_map_data(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        spot = TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )

        response = self.client.post(
            reverse('itinerary_app:update_task', args=[self.itinerary.pk, spot.pk]),
            {
                'name': 'Gardens by the Bay',
                'description': 'Night garden walk',
                'estimated_cost': '21.25',
                'latitude': '1.281600',
                'longitude': '103.863600',
                'address': '18 Marina Gardens Drive',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload['message'], 'Task updated.')
        self.assertEqual(payload['task']['title'], 'Gardens by the Bay')
        self.assertIn('Estimated cost: 21.25', payload['task']['details'])
        self.assertEqual(payload['task']['coords'], '1.281600, 103.863600')
        self.assertEqual(payload['total_estimated_cost'], '21.25')
        self.assertEqual(payload['cities'][0]['days'][0]['tasks'][0]['name'], 'Gardens by the Bay')

    def test_ajax_update_task_returns_validation_errors(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        ride = Transportation.objects.create(
            day=self.day,
            task_type='transport',
            order=0,
            mode='walking',
            description='Walk to the waterfront',
            estimated_cost='0.00',
            start_location_name='Maxwell Food Centre',
            end_location_name='Merlion Park',
            departure_time='14:30',
            arrival_time='14:55',
            start_latitude='1.280300',
            start_longitude='103.844900',
            end_latitude='1.286920',
            end_longitude='103.854570',
        )

        response = self.client.post(
            reverse('itinerary_app:update_task', args=[self.itinerary.pk, ride.pk]),
            {
                'mode': 'skateboard',
                'description': 'Still invalid',
                'estimated_cost': '0.00',
                'start_location_name': 'Maxwell Food Centre',
                'end_location_name': 'Merlion Park',
                'departure_time': '14:30',
                'arrival_time': '14:55',
                'start_latitude': '1.280300',
                'start_longitude': '103.844900',
                'end_latitude': '1.286920',
                'end_longitude': '103.854570',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        payload = json.loads(response.content)
        ride.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertIn('Mode:', payload['error'])
        self.assertEqual(ride.mode, 'walking')

    def test_move_task_reorders_tasks_within_current_day(self):
        spot = TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )
        food = FandB.objects.create(
            day=self.day,
            task_type='fb',
            order=1,
            name='Maxwell Food Centre',
            description='Lunch',
            latitude='1.280300',
            longitude='103.844900',
            address='Maxwell Food Centre, Singapore',
        )

        response = self.client.post(
            reverse('itinerary_app:move_task', args=[self.itinerary.pk, spot.pk, 'down']),
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.assertEqual(
            list(self.day.tasks.order_by('order').values_list('pk', flat=True)),
            [food.pk, spot.pk],
        )

    def test_change_task_day_moves_task_within_same_city(self):
        spot = TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )
        food = FandB.objects.create(
            day=self.second_day,
            task_type='fb',
            order=0,
            name='Maxwell Food Centre',
            description='Lunch',
            latitude='1.280300',
            longitude='103.844900',
            address='Maxwell Food Centre, Singapore',
        )

        response = self.client.post(
            reverse('itinerary_app:change_task_day', args=[self.itinerary.pk, spot.pk]),
            {'target_day': self.second_day.pk},
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        spot.refresh_from_db()
        food.refresh_from_db()
        self.assertEqual(spot.day, self.second_day)
        self.assertEqual(food.order, 0)
        self.assertEqual(spot.order, 1)
        self.assertEqual(list(self.day.tasks.values_list('pk', flat=True)), [])

    def test_update_accommodation_saves_nightly_information(self):
        response = self.client.post(
            reverse('itinerary_app:update_accommodation', args=[self.itinerary.pk, self.day.pk]),
            {
                'accommodation_name': 'Marina Bay Hotel',
                'accommodation_address': '10 Bayfront Avenue',
                'accommodation_notes': 'Check in after 3 PM',
                'accommodation_price': '185.50',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.day.refresh_from_db()
        self.assertEqual(self.day.accommodation_name, 'Marina Bay Hotel')
        self.assertEqual(self.day.accommodation_address, '10 Bayfront Avenue')
        self.assertEqual(self.day.accommodation_notes, 'Check in after 3 PM')
        self.assertEqual(str(self.day.accommodation_price), '185.50')

    def test_update_itinerary_saves_basic_trip_information(self):
        response = self.client.post(
            reverse('itinerary_app:update_itinerary', args=[self.itinerary.pk]),
            {
                'name': 'Singapore Family Trip',
                'travel_dates': '12 Jun 2026 - 18 Jun 2026',
                'travelers': '2 adults, 1 child',
                'overview': 'Slow-paced city break with evening activities.',
            },
        )

        self.assertRedirects(response, reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))
        self.itinerary.refresh_from_db()
        self.assertEqual(self.itinerary.name, 'Singapore Family Trip')
        self.assertEqual(self.itinerary.travel_dates, '12 Jun 2026 - 18 Jun 2026')
        self.assertEqual(self.itinerary.travelers, '2 adults, 1 child')
        self.assertEqual(self.itinerary.overview, 'Slow-paced city break with evening activities.')

    def test_total_estimated_cost_includes_accommodation_price(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            estimated_cost='21.25',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )
        self.day.accommodation_price = '185.50'
        self.day.save(update_fields=['accommodation_price'])

        response = self.client.get(reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))

        self.assertContains(response, '206.75')

    def test_detail_page_loads_leaflet_and_task_controls(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.save()
        TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )
        FandB.objects.create(
            day=self.day,
            task_type='fb',
            order=1,
            name='Maxwell Food Centre',
            description='Lunch',
            latitude='1.280300',
            longitude='103.844900',
            address='Maxwell Food Centre, Singapore',
        )
        Transportation.objects.create(
            day=self.day,
            task_type='transport',
            order=2,
            mode='flight',
            description='Airport transfer',
            start_latitude='1.361951',
            start_longitude='103.990640',
            end_latitude='4.566703',
            end_longitude='101.091022',
        )
        CandidateTask.objects.create(
            city=self.city,
            task_type='spot',
            name='Gardens by the Bay',
            description='Candidate for a flexible evening',
            estimated_cost='18.50',
            latitude='1.281600',
            longitude='103.863600',
            address='18 Marina Gardens Drive',
        )

        response = self.client.get(reverse('itinerary_app:itinerary_detail', args=[self.itinerary.pk]))

        self.assertEqual(response.headers['Referrer-Policy'], 'strict-origin-when-cross-origin')
        self.assertContains(response, 'leaflet@1.9.4')
        self.assertContains(response, 'candidate-tasks-1')
        self.assertContains(response, 'mode_label')
        self.assertContains(response, 'start_latitude')
        self.assertContains(response, 'end_longitude')
        self.assertContains(response, 'day-task-type-selector')
        self.assertContains(response, 'candidate-task-selector')
        self.assertContains(response, 'candidate-task-type-selector')
        self.assertContains(response, 'initialCandidateTasks')
        self.assertContains(response, 'Gardens by the Bay')
        self.assertContains(response, 'Add candidate task')
        self.assertContains(response, 'Edit candidate')
        self.assertContains(response, 'Save Candidate')
        self.assertContains(response, 'update_candidate_task')
        self.assertContains(response, 'Use Candidate')
        self.assertContains(response, 'selected-day-input')
        self.assertContains(response, 'id_spot_latitude')
        self.assertContains(response, 'id_fb_latitude')
        self.assertContains(response, 'id_accommodation_name_')
        self.assertContains(response, 'id_accommodation_price_')
        self.assertContains(response, 'Add accommodation')
        self.assertContains(response, 'Edit city stay')
        self.assertContains(response, 'Edit basic trip information')
        self.assertContains(response, 'Print Preview')
        self.assertContains(response, 'id_city_days_spent_')
        self.assertContains(response, 'detail-layout')
        self.assertContains(response, 'detail-map--sidebar')
        self.assertContains(response, 'day-task-adder')
        self.assertContains(response, 'Add task')
        self.assertContains(response, 'Edit task')
        self.assertContains(response, 'Move Up')
        self.assertContains(response, 'Move Down')
        self.assertContains(response, 'Move to day')
        self.assertContains(response, 'page-header__top')
        self.assertContains(response, 'Back to City Planning')
        self.assertNotContains(response, 'Add New Task')
        self.assertNotContains(response, 'planner-panel--compact')

    def test_print_preview_page_shows_clean_map_first_layout(self):
        self.itinerary.status = 'task_planning'
        self.itinerary.travel_dates = '12 Jun 2026 - 18 Jun 2026'
        self.itinerary.travelers = '2 adults'
        self.itinerary.overview = 'City highlights and food stops.'
        self.itinerary.save()
        TouristSpot.objects.create(
            day=self.day,
            task_type='spot',
            order=0,
            name='Merlion Park',
            description='Evening walk',
            latitude='1.286920',
            longitude='103.854570',
            address='Merlion Park, Singapore',
        )

        response = self.client.get(reverse('itinerary_app:itinerary_print_preview', args=[self.itinerary.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Printable Itinerary Preview')
        self.assertContains(response, 'print-map-canvas')
        self.assertContains(response, 'Trip Plan')
        self.assertContains(response, 'Merlion Park')
        self.assertContains(response, 'Back to Itinerary')
        self.assertNotContains(response, 'Add task')
        self.assertNotContains(response, 'Edit task')
        self.assertNotContains(response, 'Edit basic trip information')

    def test_site_root_remains_pai_and_places_is_available(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '>Places</span>')
        planner = self.client.get(reverse('itinerary_app:itinerary_list'))
        self.assertEqual(planner.status_code, 200)
        self.assertContains(planner, 'itinerary_app/css/pai-theme.css')
        self.assertNotContains(planner, 'Travel planner</span>')

    def test_map_module_uses_esri_tiles_and_custom_markers(self):
        map_js = Path('itinerary_app/static/itinerary_app/js/map.js').read_text()
        places_js = Path('itinerary_app/static/itinerary_app/js/places.js').read_text()

        self.assertIn('server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', map_js)
        self.assertIn('server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', places_js)
        self.assertNotIn('basemaps.cartocdn.com', places_js)
        self.assertNotIn('tile.openstreetmap.org/{z}/{x}/{y}.png', map_js)
        self.assertIn('class ItineraryMap', map_js)
        self.assertIn('L.divIcon', map_js)
        self.assertIn('glass-map-popup', map_js)
        self.assertIn('L.control.layers', map_js)
        self.assertIn('Tourist: this.layers.tourist', map_js)
        self.assertIn("'F&amp;B': this.layers.food", map_js)
        self.assertIn('Transport: this.layers.transport', map_js)
        self.assertIn("this.map.createPane('transportRoutes')", map_js)
        self.assertIn("pane: 'transportRoutes'", map_js)
        self.assertIn('transport-route-halo', map_js)
        self.assertIn('transport-route-line', map_js)
        self.assertIn('this.layers.transport.addLayer(route)', map_js)
        self.assertIn('transport-direction-arrow', map_js)
        self.assertIn('routeArrowIcon', map_js)
        self.assertNotIn('window.printItinerary', map_js)
        self.assertIn('submitTaskEdit', map_js)
        self.assertIn('updateTaskSummary', map_js)
        self.assertIn('updateCities(payload.cities)', map_js)
