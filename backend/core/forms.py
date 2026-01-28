from django import forms

class UploadFileForm(forms.Form):
    source = forms.CharField(max_length=128, required=False)
    file = forms.FileField()
