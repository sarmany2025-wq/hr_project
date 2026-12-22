from datetime import date
from decimal import Decimal
from django.core.management.base import BaseCommand
from hr_core.models import Department, Employee


class Command(BaseCommand):
    help = "إضافة إدارات وموظفين تجريبيين (خالد، سارة، وسام، نهى، نهاد) إلى قاعدة البيانات"

    def handle(self, *args, **options):
        departments_data = [
            {"code": "HR-01", "name": "الموارد البشرية"},
            {"code": "IT-02", "name": "تكنولوجيا المعلومات"},
            {"code": "FIN-03", "name": "الحسابات والمالية"},
        ]

        departments = {}
        for dept in departments_data:
            obj, _ = Department.objects.get_or_create(
                code=dept["code"],
                defaults={"name": dept["name"]},
            )
            departments[dept["code"]] = obj

        employees_data = [
            {
                "employee_code": "EMP-1001",
                "full_name": "خالد",
                "national_id": "29501011234001",
                "job_title": "أخصائي موارد بشرية",
                "department": departments["HR-01"],
                "hire_date": date(2022, 3, 1),
                "basic_salary": Decimal("12000.00"),
                "current_vacation_balance": 21,
                "carried_over_vacation": 4,
                "is_active": True,
            },
            {
                "employee_code": "EMP-1002",
                "full_name": "سارة",
                "national_id": "29705121234002",
                "job_title": "مطور برمجيات",
                "department": departments["IT-02"],
                "hire_date": date(2023, 1, 15),
                "basic_salary": Decimal("16500.00"),
                "current_vacation_balance": 21,
                "carried_over_vacation": 2,
                "is_active": True,
            },
            {
                "employee_code": "EMP-1003",
                "full_name": "وسام",
                "national_id": "29409201234003",
                "job_title": "محاسب مالي",
                "department": departments["FIN-03"],
                "hire_date": date(2021, 7, 10),
                "basic_salary": Decimal("14000.00"),
                "current_vacation_balance": 18,
                "carried_over_vacation": 6,
                "is_active": True,
            },
            {
                "employee_code": "EMP-1004",
                "full_name": "نهى",
                "national_id": "29811041234004",
                "job_title": "منسق شؤون إدارية",
                "department": departments["HR-01"],
                "hire_date": date(2024, 2, 1),
                "basic_salary": Decimal("11000.00"),
                "current_vacation_balance": 21,
                "carried_over_vacation": 0,
                "is_active": True,
            },
            {
                "employee_code": "EMP-1005",
                "full_name": "نهاد",
                "national_id": "29603181234005",
                "job_title": "أخصائي دعم فني",
                "department": departments["IT-02"],
                "hire_date": date(2022, 11, 20),
                "basic_salary": Decimal("13000.00"),
                "current_vacation_balance": 15,
                "carried_over_vacation": 3,
                "is_active": False,
            },
        ]

        created_count = 0
        for emp in employees_data:
            _, created = Employee.objects.get_or_create(
                employee_code=emp["employee_code"],
                defaults=emp,
            )
            if created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(f"تمت إضافة {created_count} موظف/موظفين بنجاح.")
        )