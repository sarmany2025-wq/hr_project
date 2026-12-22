from django import forms
from .models import Employee


class EmployeeRegistrationForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = [
            "full_name",
            "national_id",
            "national_id_image",
            "job_title",
            "department",
        ]
        labels = {
            "full_name": "الاسم الكامل",
            "national_id": "الرقم القومي",
            "national_id_image": "صورة البطاقة الشخصية",
            "job_title": "المسمى الوظيفي",
            "department": "القسم",
        }
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "مثال: أحمد محمد علي"}),
            "national_id": forms.TextInput(attrs={"class": "form-control", "placeholder": "14 رقم"}),
            "national_id_image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
            "job_title": forms.TextInput(attrs={"class": "form-control", "placeholder": "مثال: محاسب"}),
            "department": forms.Select(attrs={"class": "form-select"}),
        }

    def save(self, commit=True):
        employee = super().save(commit=False)
        employee.approval_status = Employee.ApprovalStatus.PENDING
        employee.is_active = False
        if commit:
            employee.save()
        return employee