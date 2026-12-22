from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class Department(models.Model):
    name = models.CharField(max_length=150, unique=True, verbose_name="اسم الإدارة")
    code = models.CharField(max_length=20, blank=True, verbose_name="كود الإدارة")

    class Meta:
        verbose_name = "إدارة"
        verbose_name_plural = "الإدارات"

    def __str__(self):
        return self.name


class Employee(models.Model):
    STATUS_CHOICES = [
        ("pending", "قيد المراجعة"),
        ("approved", "معتمد"),
        ("rejected", "مرفوض"),
    ]

    full_name = models.CharField(max_length=200, verbose_name="الاسم الكامل")
    national_id = models.CharField(max_length=14, unique=True, verbose_name="الرقم القومي")
    phone = models.CharField(max_length=20, blank=True, verbose_name="رقم الموبايل")
    address = models.CharField(max_length=255, blank=True, verbose_name="العنوان")
    id_card_image = models.ImageField(
        upload_to="id_cards/", blank=True, null=True, verbose_name="صورة البطاقة"
    )
    job_title = models.CharField(max_length=150, verbose_name="المسمى الوظيفي")
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="employees", verbose_name="الإدارة"
    )
    employee_code = models.CharField(
        max_length=50, unique=True, null=True, blank=True, verbose_name="الرقم الوظيفي"
    )
    hire_date = models.DateField(null=True, blank=True, verbose_name="تاريخ التعيين")
    pin_code = models.CharField(max_length=20, blank=True, verbose_name="الرقم السري (PIN)")
    approval_status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="pending", verbose_name="حالة الاعتماد"
    )
    current_vacation_balance = models.PositiveIntegerField(
        default=30, verbose_name="الرصيد الحالي المتبقي من الإجازات"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "موظف"
        verbose_name_plural = "الموظفون"

    def __str__(self):
        return f"{self.full_name} ({self.employee_code or 'بدون رقم وظيفي'})"

    @property
    def previous_years_carried_days(self):
        current_year = timezone.now().year
        return (
            self.vacations.filter(
                vacation_year__lt=current_year,
                vacation_type__in=["annual", "casual"],
                status="approved",
            ).aggregate(total=Sum("days_count"))["total"]
            or 0
        )

    @property
    def current_year_annual_used(self):
        current_year = timezone.now().year
        return (
            self.vacations.filter(
                vacation_year=current_year,
                vacation_type="annual",
                status="approved",
            ).aggregate(total=Sum("days_count"))["total"]
            or 0
        )

    @property
    def current_year_casual_used(self):
        current_year = timezone.now().year
        return (
            self.vacations.filter(
                vacation_year=current_year,
                vacation_type="casual",
                status="approved",
            ).aggregate(total=Sum("days_count"))["total"]
            or 0
        )

    @property
    def current_year_sick_used(self):
        current_year = timezone.now().year
        return (
            self.vacations.filter(
                vacation_year=current_year,
                vacation_type="sick",
                status="approved",
            ).aggregate(total=Sum("days_count"))["total"]
            or 0
        )

    @property
    def current_year_mission_days(self):
        current_year = timezone.now().year
        return (
            self.vacations.filter(
                vacation_year=current_year,
                vacation_type="mission",
                status="approved",
            ).aggregate(total=Sum("days_count"))["total"]
            or 0
        )


class VacationRecord(models.Model):
    VACATION_TYPE_CHOICES = [
        ("annual", "إجازة اعتيادية"),
        ("casual", "إجازة عارضة"),
        ("sick", "إجازة مرضية"),
        ("mission", "مأمورية"),
    ]

    STATUS_CHOICES = [
        ("pending", "قيد المراجعة"),
        ("approved", "معتمدة"),
        ("rejected", "مرفوضة"),
    ]

    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="vacations", verbose_name="الموظف"
    )
    vacation_type = models.CharField(
        max_length=20, choices=VACATION_TYPE_CHOICES, verbose_name="نوع الطلب"
    )
    start_date = models.DateField(verbose_name="تاريخ البداية")
    end_date = models.DateField(verbose_name="تاريخ النهاية")
    days_count = models.PositiveIntegerField(editable=False, verbose_name="عدد الأيام")
    vacation_year = models.PositiveIntegerField(editable=False, verbose_name="السنة")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="pending", verbose_name="حالة الطلب"
    )
    notes = models.CharField(max_length=255, blank=True, verbose_name="ملاحظات")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "سجل إجازة / مأمورية"
        verbose_name_plural = "سجلات الإجازات والمأموريات"
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.employee.full_name} - {self.get_vacation_type_display()} ({self.days_count} يوم)"

    def clean(self):
        super().clean()
        if not self.start_date or not self.end_date:
            return

        if self.end_date < self.start_date:
            raise ValidationError("تاريخ النهاية يجب أن يكون بعد أو مساوياً لتاريخ البداية.")

        computed_days = (self.end_date - self.start_date).days + 1
        year = self.start_date.year

        overlapping = (
            VacationRecord.objects.filter(
                employee=self.employee,
                status__in=["pending", "approved"],
                start_date__lte=self.end_date,
                end_date__gte=self.start_date,
            )
            .exclude(pk=self.pk)
            .exists()
        )
        if overlapping:
            raise ValidationError("توجد إجازة أو مأمورية مسجلة أو قيد المراجعة تتداخل مع هذه الفترة.")

        if self.vacation_type == "casual":
            if computed_days > 2:
                raise ValidationError("الإجازة العارضة بحد أقصى يومان متتاليان في المرة الواحدة.")

            used_casual = (
                VacationRecord.objects.filter(
                    employee=self.employee,
                    vacation_type="casual",
                    vacation_year=year,
                    status__in=["pending", "approved"],
                )
                .exclude(pk=self.pk)
                .aggregate(total=Sum("days_count"))["total"]
                or 0
            )
            if used_casual + computed_days > 7:
                raise ValidationError(
                    f"تجاوزت الحد السنوي للإجازة العارضة (7 أيام). المستخدم/قيد المراجعة حالياً: {used_casual} يوم."
                )

    def save(self, *args, **kwargs):
        self.days_count = (self.end_date - self.start_date).days + 1
        self.vacation_year = self.start_date.year
        self.full_clean()
        super().save(*args, **kwargs)


class OperationalEfficiencyLog(models.Model):
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="efficiency_logs", verbose_name="الموظف"
    )
    work_date = models.DateField(default=timezone.now, verbose_name="تاريخ اليوم")
    task_title = models.CharField(max_length=255, verbose_name="العمل / المهمة")
    completion_percentage = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="نسبة التنفيذ (%)",
    )
    daily_notes = models.TextField(blank=True, verbose_name="ملاحظات الإنجاز")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "سجل كفاءة تشغيلية"
        verbose_name_plural = "سجلات الكفاءة التشغيلية"
        ordering = ["-work_date", "-created_at"]

    def __str__(self):
        return f"{self.employee.full_name} - {self.work_date} ({self.completion_percentage}%)"