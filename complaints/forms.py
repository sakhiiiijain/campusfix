import uuid

from django import forms
from django.core.exceptions import ValidationError

from .images import clean_photos
from .models import Complaint, Location


class PhotoInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PhotosField(forms.FileField):
    """Several photos in one input, each validated and re-encoded."""

    def __init__(self, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("widget", PhotoInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(**kwargs)

    def clean(self, data, initial=None):
        files = [f for f in (data if isinstance(data, list | tuple) else [data]) if f]
        if self.required and not files:
            raise ValidationError("Attach at least one photo.")
        return clean_photos(files)


class ComplaintForm(forms.Form):
    location = forms.ModelChoiceField(
        Location.objects.filter(is_active=True),
        widget=forms.HiddenInput,
        error_messages={
            "required": "Choose where the problem is.",
            "invalid_choice": "Choose a location from the list.",
        },
    )
    category = forms.ChoiceField(
        choices=Complaint.Category,
        widget=forms.RadioSelect,
        error_messages={"required": "Choose a category."},
    )
    title = forms.CharField(
        max_length=120,
        min_length=5,
        label="What is wrong?",
        widget=forms.TextInput(attrs={"placeholder": "Tap in the washroom keeps leaking"}),
    )
    description = forms.CharField(
        max_length=2000,
        label="Details",
        widget=forms.Textarea(
            attrs={"rows": 4, "placeholder": "Since when? Which one exactly? How bad is it?"}
        ),
    )
    danger = forms.TypedChoiceField(
        coerce=int,
        choices=Complaint.Danger,
        initial=2,
        widget=forms.RadioSelect,
        label="How dangerous is it?",
    )
    photos = PhotosField(label="Photos")
    submission_key = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)


class SupportForm(forms.Form):
    description = forms.CharField(max_length=2000, required=False)
    photos = PhotosField()
    title = forms.CharField(max_length=120, required=False)


class NoteForm(forms.Form):
    notes = forms.CharField(max_length=2000, required=False, widget=forms.Textarea({"rows": 3}))
    photos = PhotosField()


class StatusForm(NoteForm):
    status = forms.ChoiceField(choices=Complaint.Status)


class FeedbackForm(forms.Form):
    rating = forms.IntegerField(min_value=1, max_value=5)
    comment = forms.CharField(max_length=500, required=False)


class DangerForm(forms.Form):
    danger = forms.TypedChoiceField(coerce=int, choices=Complaint.Danger)
    reason = forms.CharField(max_length=200, required=False)


class PriorityForm(forms.Form):
    value = forms.IntegerField(min_value=0, max_value=999, required=False)
    reason = forms.CharField(max_length=200, required=False)


class SplitForm(forms.Form):
    reports = forms.TypedMultipleChoiceField(coerce=int)
    title = forms.CharField(max_length=120, min_length=5)
    category = forms.ChoiceField(choices=Complaint.Category)
    danger = forms.TypedChoiceField(coerce=int, choices=Complaint.Danger)

    def __init__(self, *args, report_ids=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reports"].choices = [(i, i) for i in report_ids]


class LocationForm(forms.ModelForm):
    class Meta:
        model = Location
        fields = ["building", "block", "floor", "room"]

    def _post_clean(self):
        super()._post_clean()
        if not self.errors:
            try:
                self.instance.validate_constraints()
            except ValidationError:
                self.add_error(None, "That location already exists.")
