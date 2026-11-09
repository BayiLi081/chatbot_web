from decimal import Decimal, ROUND_HALF_UP

from django import forms
from .models import Itinerary, City, Day, TouristSpot, FandB, Transportation, CandidateTask, Place


COORDINATE_INPUT = {
    'step': '0.000001',
    'placeholder': '1.2869',
}

COST_INPUT = {
    'min': '0',
    'step': '0.01',
    'placeholder': '0.00',
}

TIME_INPUT = {
    'type': 'time',
}

COORDINATE_PRECISION = Decimal('0.000001')


class CoordinateFormField(forms.DecimalField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('max_digits', 9)
        kwargs.setdefault('decimal_places', 6)
        super().__init__(*args, **kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        if value is None:
            return value
        return value.quantize(COORDINATE_PRECISION, rounding=ROUND_HALF_UP)

class PlaceForm(forms.ModelForm):
    latitude = forms.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = forms.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    activities = forms.CharField(required=False, max_length=20000)
    impression = forms.CharField(required=False, max_length=20000)

    class Meta:
        model = Place
        fields = ['name', 'latitude', 'longitude', 'visited_on', 'activities', 'impression']


class ItineraryForm(forms.ModelForm):
    class Meta:
        model = Itinerary
        fields = ['name']


class ItineraryInfoForm(forms.ModelForm):
    class Meta:
        model = Itinerary
        fields = ['name', 'travel_dates', 'travelers', 'overview']
        labels = {
            'name': 'Trip Name',
            'travel_dates': 'Travel Dates',
            'travelers': 'Travelers',
            'overview': 'Overview',
        }
        widgets = {
            'travel_dates': forms.TextInput(attrs={'placeholder': '12 Jun 2026 - 18 Jun 2026'}),
            'travelers': forms.TextInput(attrs={'placeholder': '2 adults, 1 child'}),
            'overview': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Trip purpose, pace, and key notes'}),
        }


class CityForm(forms.ModelForm):
    class Meta:
        model = City
        fields = ['name', 'days_spent']
        widgets = {
            'days_spent': forms.NumberInput(attrs={'min': 1}),
        }

    def clean_days_spent(self):
        days_spent = self.cleaned_data['days_spent']
        if days_spent < 1:
            raise forms.ValidationError('Stay length must be at least 1 day.')
        return days_spent

class DayAccommodationForm(forms.ModelForm):
    accommodation_latitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    accommodation_longitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8546'}))

    class Meta:
        model = Day
        fields = ['accommodation_name', 'accommodation_address', 'accommodation_notes', 'accommodation_price', 'accommodation_latitude', 'accommodation_longitude']
        labels = {
            'accommodation_name': 'Accommodation',
            'accommodation_address': 'Address',
            'accommodation_notes': 'Notes',
            'accommodation_price': 'Price for the day',
        }
        widgets = {
            'accommodation_address': forms.Textarea(attrs={'rows': 2}),
            'accommodation_notes': forms.Textarea(attrs={'rows': 2}),
            'accommodation_price': forms.NumberInput(attrs=COST_INPUT),
        }

class TouristSpotForm(forms.ModelForm):
    latitude = CoordinateFormField(widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    longitude = CoordinateFormField(widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8546'}))

    class Meta:
        model = TouristSpot
        fields = ['name', 'description', 'estimated_cost', 'latitude', 'longitude', 'address']
        widgets = {
            'estimated_cost': forms.NumberInput(attrs=COST_INPUT),
            'address': forms.Textarea(attrs={'rows': 2}),
        }

class FandBForm(forms.ModelForm):
    latitude = CoordinateFormField(widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    longitude = CoordinateFormField(widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8449'}))

    class Meta:
        model = FandB
        fields = ['name', 'description', 'estimated_cost', 'latitude', 'longitude', 'address']
        widgets = {
            'estimated_cost': forms.NumberInput(attrs=COST_INPUT),
            'address': forms.Textarea(attrs={'rows': 2}),
        }

class TransportationForm(forms.ModelForm):
    start_latitude = CoordinateFormField(widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    start_longitude = CoordinateFormField(widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8449'}))
    end_latitude = CoordinateFormField(widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    end_longitude = CoordinateFormField(widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8546'}))

    class Meta:
        model = Transportation
        fields = [
            'mode',
            'transportation_mode_id',
            'description',
            'estimated_cost',
            'start_location_name',
            'end_location_name',
            'departure_time',
            'arrival_time',
            'start_latitude',
            'start_longitude',
            'end_latitude',
            'end_longitude',
        ]
        labels = {
            'transportation_mode_id': 'Transportation Mode ID',
        }
        widgets = {
            'estimated_cost': forms.NumberInput(attrs=COST_INPUT),
            'transportation_mode_id': forms.TextInput(attrs={'placeholder': 'Flight no., coach no., train no.'}),
            'departure_time': forms.TimeInput(attrs=TIME_INPUT, format='%H:%M'),
            'arrival_time': forms.TimeInput(attrs=TIME_INPUT, format='%H:%M'),
        }


class CandidateTaskForm(forms.ModelForm):
    latitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    longitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8546'}))
    start_latitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    start_longitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8449'}))
    end_latitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs=COORDINATE_INPUT))
    end_longitude = CoordinateFormField(required=False, widget=forms.NumberInput(attrs={**COORDINATE_INPUT, 'placeholder': '103.8546'}))

    class Meta:
        model = CandidateTask
        fields = [
            'name',
            'description',
            'estimated_cost',
            'latitude',
            'longitude',
            'address',
            'mode',
            'transportation_mode_id',
            'start_location_name',
            'end_location_name',
            'departure_time',
            'arrival_time',
            'start_latitude',
            'start_longitude',
            'end_latitude',
            'end_longitude',
        ]
        labels = {
            'name': 'Candidate Name',
            'description': 'Notes',
            'estimated_cost': 'Estimated Cost',
            'address': 'Address',
            'mode': 'Mode',
            'transportation_mode_id': 'Transportation Mode ID',
            'start_location_name': 'Start Location Name',
            'end_location_name': 'End Location Name',
            'departure_time': 'Departure Time',
            'arrival_time': 'Arrival Time',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
            'estimated_cost': forms.NumberInput(attrs=COST_INPUT),
            'address': forms.Textarea(attrs={'rows': 2}),
            'transportation_mode_id': forms.TextInput(attrs={'placeholder': 'Flight no., coach no., train no.'}),
            'departure_time': forms.TimeInput(attrs=TIME_INPUT, format='%H:%M'),
            'arrival_time': forms.TimeInput(attrs=TIME_INPUT, format='%H:%M'),
        }

    def __init__(self, *args, task_type=None, **kwargs):
        self.task_type = task_type
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False
        self.fields['name'].required = True

    def clean(self):
        cleaned_data = super().clean()
        valid_task_types = {value for value, _label in CandidateTask.TASK_TYPE_CHOICES}
        if self.task_type not in valid_task_types:
            raise forms.ValidationError('Choose a valid candidate task type.')
        return cleaned_data
