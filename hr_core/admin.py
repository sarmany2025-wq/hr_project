import csv

from django.contrib import admin
from django.http import HttpResponse
from django.urls import reverse
from django.utils.html import format_html

from .models import Department, Employee, OperationalEfficiencyLog, VacationRecord


def export_as_csv_action(description, headers, row_builder, filename):
    @admin.action(description=description)
    def action(modeladmin, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.write("\ufeff")

        writer = csv.writer(response)
        writer.writerow(headers)
        for obj in queryset:
            writer.writerow(row_builder(obj))
        return response

    return action


export_employees_csv = export_as_csv_action(
    description="تصدير تقرير الموظفين المحددين (CSV)",
    headers=[
        "ID",
        "الاسم الكامل",
        "الرقم القومي",
        "الموبايل",
        "العنوان",
        "الرقم الوظيفي",
        "المسمى الوظيفي",
        "القسم",
        "تاريخ التعيين",
        "رصيد الإجازات",
        "حالة الاعتماد",
    ],
    row_builder=lambda e: [
        e.id,
        e.full_name,
        e.national_id,
        e.phone or "",
        e.address or "",
        e.employee_code or "",
        e.job_title,
        e.department.name if e.department else "",
        e.hire_date or "",
        e.current_vacation_balance,
        e.approval_status,
    ],
    filename="employees_report.csv",
)

export_vacations_csv = export_as_csv_action(
    description="تصدير تقرير الإجازات والمأموريات (CSV)",
    headers=[
        "ID",
        "الموظف",
        "الرقم الوظيفي",
        "النوع",
        "من",
        "إلى",
        "الأيام",
        "السنة",
        "الحالة",
        "ملاحظات",
    ],
    row_builder=lambda v: [
        v.id,
        v.employee.full_name,
        v.employee.employee_code or "",
        v.get_vacation_type_display(),
        v.start_date,
        v.end_date,
        v.days_count,
        v.vacation_year,
        v.get_status_display(),
        v.notes or "",
    ],
    filename="vacations_report.csv",
)

export_efficiency_csv = export_as_csv_action(
    description="تصدير تقرير الكفاءة التشغيلية (CSV)",
    headers=[
        "ID",
        "الموظف",
        "الرقم الوظيفي",
        "القسم",
        "التاريخ",
        "المهمة",
        "نسبة التنفيذ (%)",
        "ملاحظات",
    ],
    row_builder=lambda log: [
        log.id,
        log.employee.full_name,
        log.employee.employee_code or "",
        log.employee.department.name if log.employee.department else "",
        log.work_date,
        log.task_title,
        log.completion_percentage,
        log.daily_notes or "",
    ],
    filename="efficiency_report.csv",
)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code")
    search_fields = ("name", "code")


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "full_name",
        "national_id",
        "employee_code",
        "job_title",
        "department",
        "hire_date",
        "current_vacation_balance",
        "approval_status",
    )
    list_filter = ("department", "approval_status")
    search_fields = ("full_name", "national_id", "employee_code")
    actions = [export_employees_csv]
    readonly_fields = ("id_card_preview",)
    fields = (
        "full_name",
        "national_id",
        "phone",
        "address",
        "id_card_image",
        "id_card_preview",
        "job_title",
        "department",
        "employee_code",
        "hire_date",
        "pin_code",
        "approval_status",
        "current_vacation_balance",
    )

    def id_card_preview(self, obj):
        if obj.id_card_image:
            return format_html(
                '<img src="{}" style="max-height: 220px; border-radius: 6px; border: 1px solid #ddd;" />',
                obj.id_card_image.url,
            )
        return "لا توجد صورة"

    id_card_preview.short_description = "معاينة صورة البطاقة"


@admin.register(VacationRecord)
class VacationRecordAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "employee",
        "vacation_type",
        "start_date",
        "end_date",
        "days_count",
        "vacation_year",
        "status",
    )
    list_filter = ("vacation_type", "status", "vacation_year")
    search_fields = ("employee__full_name", "employee__employee_code", "notes")
    actions = [export_vacations_csv]


@admin.register(OperationalEfficiencyLog)
class OperationalEfficiencyLogAdmin(admin.ModelAdmin):
    change_list_template = "admin/hr_core/operationalefficiencylog/change_list.html"
    list_display = ("id", "employee", "work_date", "task_title", "completion_percentage")
    list_filter = ("work_date",)
    search_fields = ("employee__full_name", "task_title")
    actions = [export_efficiency_csv]

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["reports_url"] = reverse("admin_reports")
        return super().changelist_view(request, extra_context=extra_context)