import csv
from datetime import date
from io import BytesIO

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Department, Employee, OperationalEfficiencyLog, VacationRecord


def is_admin_user(user):
    """يتحقق أن المستخدم مسجل دخول وله صلاحية إدارة (is_staff)."""
    return user.is_authenticated and user.is_staff


def login_view(request):
    """تسجيل الدخول للأدمن (User) أو للموظف المعتمد (employee_code أو full_name + pin_code)."""
    if request.method == "POST":
        username_or_code = (
            request.POST.get("username")
            or request.POST.get("employee_code")
            or ""
        ).strip()
        password_or_pin = (
            request.POST.get("password")
            or request.POST.get("pin_code")
            or ""
        ).strip()

        # 1) أولوية دخول الموظف إذا بدأ الكود بـ EMP-
        if username_or_code.upper().startswith("EMP-"):
            employee = Employee.objects.filter(
                employee_code__iexact=username_or_code,
                pin_code=password_or_pin,
                approval_status="approved",
            ).first()
            if employee:
                if request.user.is_authenticated:
                    logout(request)
                request.session["employee_id"] = employee.id
                return redirect("employee_portal")

        # 2) محاولة تسجيل دخول الأدمن / مستخدم Django
        user = authenticate(request, username=username_or_code, password=password_or_pin)
        if user is not None:
            request.session.pop("employee_id", None)
            login(request, user)
            if user.is_staff:
                return redirect("admin_dashboard")
            return redirect("employee_portal")

        # 3) محاولة دخول الموظف بالكود أو بالاسم الكامل للمعتمدين
        employee = Employee.objects.filter(
            employee_code__iexact=username_or_code,
            pin_code=password_or_pin,
            approval_status="approved",
        ).first()
        if not employee and username_or_code:
            employee = Employee.objects.filter(
                full_name__iexact=username_or_code,
                pin_code=password_or_pin,
                approval_status="approved",
            ).first()
        if employee:
            if request.user.is_authenticated:
                logout(request)
            request.session["employee_id"] = employee.id
            return redirect("employee_portal")

        messages.error(request, "الرقم الوظيفي أو الرقم السري غير صحيح أو الحساب لم يُعتمد بعد.")

    return render(request, "hr_core/login.html")


def logout_view(request):
    """تسجيل الخروج ومسح جلسة الموظف والأدمن."""
    request.session.pop("employee_id", None)
    if request.user.is_authenticated:
        logout(request)
    return redirect("login")


def admin_logout(request):
    """توافق مع مسار admin_logout في urls.py."""
    return logout_view(request)


def employee_register(request):
    """استقبال طلبات تسجيل الموظفين الجدد بحالة قيد المراجعة."""
    departments = Department.objects.all().order_by("name")

    if request.method == "POST":
        full_name = request.POST.get("full_name", "").strip()
        national_id = request.POST.get("national_id", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        job_title = request.POST.get("job_title", "").strip()
        department_id = request.POST.get("department", "").strip()
        id_card_image = request.FILES.get("id_card_image")

        if not all([full_name, national_id, job_title, department_id]):
            messages.error(request, "يرجى استكمال جميع الحقول المطلوبة.")
            return render(request, "hr_core/employee_register.html", {"departments": departments})

        if Employee.objects.filter(national_id=national_id).exists():
            messages.error(request, "هذا الرقم القومي مسجل بالفعل.")
            return render(request, "hr_core/employee_register.html", {"departments": departments})

        department = get_object_or_404(Department, id=department_id)
        Employee.objects.create(
            full_name=full_name,
            national_id=national_id,
            phone=phone,
            address=address,
            job_title=job_title,
            department=department,
            id_card_image=id_card_image,
            approval_status="pending",
        )
        messages.success(request, "تم إرسال طلب التسجيل بنجاح وهو الآن قيد المراجعة.")
        return redirect("login")

    return render(request, "hr_core/employee_register.html", {"departments": departments})


def _get_session_employee(request):
    emp_id = request.session.get("employee_id")
    if not emp_id:
        return None
    return (
        Employee.objects.filter(id=emp_id, approval_status="approved")
        .select_related("department")
        .first()
    )


def employee_portal(request):
    """بوابة الموظف لعرض بياناته وسجل الإجازات والمأموريات والكفاءة التشغيلية."""
    employee = _get_session_employee(request)
    if not employee:
        return redirect("login")

    active_tab = request.GET.get("tab", "profile").strip()
    if active_tab not in ("profile", "vacations", "new-vacation", "efficiency"):
        active_tab = "profile"

    today = date.today()
    vacations = employee.vacations.order_by("-start_date", "-created_at")
    current_vacations = vacations.filter(start_date__year=today.year)
    efficiency_logs = employee.efficiency_logs.order_by("-work_date", "-created_at")
    avg_efficiency = efficiency_logs.aggregate(avg=Avg("completion_percentage"))["avg"]

    return render(
        request,
        "hr_core/employee_portal.html",
        {
            "employee": employee,
            "active_tab": active_tab,
            "current_year": today.year,
            "today_str": today.isoformat(),
            "vacations": vacations,
            "current_vacations": current_vacations,
            "efficiency_logs": efficiency_logs,
            "avg_efficiency": avg_efficiency,
        },
    )


def submit_vacation(request):
    """تقديم طلب إجازة أو مأمورية من الموظف."""
    employee = _get_session_employee(request)
    if not employee:
        return redirect("login")

    if request.method == "POST":
        vacation_type = request.POST.get("vacation_type", "").strip()
        start_str = request.POST.get("start_date", "").strip()
        end_str = request.POST.get("end_date", "").strip()
        notes = request.POST.get("notes", "").strip()

        try:
            start_date = date.fromisoformat(start_str)
            end_date = date.fromisoformat(end_str)
            record = VacationRecord(
                employee=employee,
                vacation_type=vacation_type,
                start_date=start_date,
                end_date=end_date,
                notes=notes,
                status="pending",
            )
            record.save()
            messages.success(request, "تم إرسال الطلب بنجاح.")
        except (ValueError, ValidationError) as exc:
            msg = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            messages.error(request, msg or "تعذر حفظ الطلب.")

    return redirect("employee_portal")


def submit_efficiency(request):
    """إضافة سجل كفاءة تشغيلية يومي للموظف."""
    employee = _get_session_employee(request)
    if not employee:
        return redirect("login")

    if request.method == "POST":
        work_date_str = request.POST.get("work_date", "").strip()
        task_title = request.POST.get("task_title", "").strip()
        completion_str = request.POST.get("completion_percentage", "").strip()
        daily_notes = request.POST.get("daily_notes", "").strip()

        try:
            work_date = date.fromisoformat(work_date_str) if work_date_str else date.today()
            completion_percentage = int(completion_str)
            if not task_title:
                raise ValidationError("يرجى إدخال عنوان المهمة.")
            if not (0 <= completion_percentage <= 100):
                raise ValidationError("نسبة التنفيذ يجب أن تكون بين 0 و 100.")

            OperationalEfficiencyLog.objects.create(
                employee=employee,
                work_date=work_date,
                task_title=task_title,
                completion_percentage=completion_percentage,
                daily_notes=daily_notes,
            )
            messages.success(request, "تم تسجيل الكفاءة التشغيلية بنجاح.")
        except (ValueError, ValidationError) as exc:
            msg = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            messages.error(request, msg or "تعذر تسجيل الكفاءة التشغيلية.")

    return redirect("employee_portal")


@user_passes_test(is_admin_user, login_url="login")
def admin_dashboard(request):
    """لوحة تحكم الإدارة لمراجعة طلبات الموظفين والإجازات وعرض المعتمدين."""
    pending_employees = Employee.objects.filter(approval_status="pending").select_related("department")
    pending_vacations = VacationRecord.objects.filter(status="pending").select_related(
        "employee", "employee__department"
    )
    approved_employees = (
        Employee.objects.filter(approval_status="approved")
        .select_related("department")
        .order_by("id")
    )
    return render(
        request,
        "hr_core/admin_dashboard.html",
        {
            "pending_employees": pending_employees,
            "pending_vacations": pending_vacations,
            "approved_employees": approved_employees,
        },
    )


@user_passes_test(is_admin_user, login_url="login")
def admin_review_employee(request, employee_id, action=None):
    """اعتماد أو رفض طلب تسجيل موظف."""
    emp = get_object_or_404(Employee, id=employee_id)
    if request.method == "POST":
        action = (action or request.POST.get("action", "")).strip()
        if action == "approve":
            emp.approval_status = "approved"
            emp.employee_code = (
                (request.POST.get("employee_code") or "").strip()
                or emp.employee_code
                or f"EMP-{emp.id:04d}"
            )
            emp.pin_code = (
                (request.POST.get("pin_code") or "").strip()
                or emp.pin_code
                or "1234"
            )
            hire_date_str = (request.POST.get("hire_date") or "").strip()
            if hire_date_str:
                try:
                    emp.hire_date = date.fromisoformat(hire_date_str)
                except ValueError:
                    pass
            emp.save()
            messages.success(request, f"تم اعتماد الموظف {emp.full_name}.")
        elif action == "reject":
            emp.approval_status = "rejected"
            emp.save()
            messages.warning(request, f"تم رفض طلب الموظف {emp.full_name}.")
    return redirect("admin_dashboard")


@user_passes_test(is_admin_user, login_url="login")
def admin_review_vacation(request, vacation_id, action=None):
    """اعتماد أو رفض طلب إجازة أو مأمورية مع خصم الرصيد عند الاعتماد."""
    vac = get_object_or_404(VacationRecord, id=vacation_id)
    if request.method == "POST":
        action = (action or request.POST.get("action", "")).strip()
        with transaction.atomic():
            if action == "approve" and vac.status != "approved":
                if vac.vacation_type in ("annual", "casual"):
                    emp = vac.employee
                    if emp.current_vacation_balance < vac.days_count:
                        messages.error(request, "رصيد الإجازات المتبقي غير كافٍ.")
                        return redirect("admin_dashboard")
                    emp.current_vacation_balance -= vac.days_count
                    emp.save(update_fields=["current_vacation_balance"])
                vac.status = "approved"
                vac.save(update_fields=["status"])
                messages.success(request, "تم اعتماد الطلب.")
            elif action == "reject" and vac.status != "rejected":
                vac.status = "rejected"
                vac.save(update_fields=["status"])
                messages.warning(request, "تم رفض الطلب.")
    return redirect("admin_dashboard")


@user_passes_test(is_admin_user, login_url="login")
def admin_reports(request):
    """تقارير الإدارة (قراءة فقط): الكفاءة التشغيلية، الإجازات والمأموريات، الموظفون."""
    tab = request.GET.get("tab", "efficiency").strip()
    if tab not in ("efficiency", "vacations", "employees"):
        tab = "efficiency"

    dept_id = request.GET.get("department", "").strip()
    status = request.GET.get("status", "").strip()
    vacation_type = request.GET.get("vacation_type", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    search = request.GET.get("q", "").strip()
    export = request.GET.get("export", "").strip()
    print_mode = request.GET.get("print", "").strip() == "1"

    departments = Department.objects.all().order_by("name")

    efficiency_qs = OperationalEfficiencyLog.objects.select_related(
        "employee", "employee__department"
    ).order_by("-work_date", "-created_at")
    vacations_qs = VacationRecord.objects.select_related(
        "employee", "employee__department"
    ).order_by("-start_date", "-created_at")
    employees_qs = Employee.objects.select_related("department").order_by("-id")

    if dept_id:
        efficiency_qs = efficiency_qs.filter(employee__department_id=dept_id)
        vacations_qs = vacations_qs.filter(employee__department_id=dept_id)
        employees_qs = employees_qs.filter(department_id=dept_id)

    if search:
        efficiency_qs = efficiency_qs.filter(
            Q(employee__full_name__icontains=search)
            | Q(employee__national_id__icontains=search)
            | Q(task_title__icontains=search)
        )
        vacations_qs = vacations_qs.filter(
            Q(employee__full_name__icontains=search)
            | Q(employee__national_id__icontains=search)
            | Q(notes__icontains=search)
        )
        employees_qs = employees_qs.filter(
            Q(full_name__icontains=search)
            | Q(national_id__icontains=search)
            | Q(job_title__icontains=search)
            | Q(employee_code__icontains=search)
        )

    if date_from:
        efficiency_qs = efficiency_qs.filter(work_date__gte=date_from)
        vacations_qs = vacations_qs.filter(start_date__gte=date_from)

    if date_to:
        efficiency_qs = efficiency_qs.filter(work_date__lte=date_to)
        vacations_qs = vacations_qs.filter(end_date__lte=date_to)

    if vacation_type:
        vacations_qs = vacations_qs.filter(vacation_type=vacation_type)

    if status:
        vacations_qs = vacations_qs.filter(status=status)
        employees_qs = employees_qs.filter(approval_status=status)

    if export == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        filename = f"report_{tab}_{date.today().isoformat()}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        writer = csv.writer(response)

        if tab == "vacations":
            writer.writerow(
                ["الموظف", "الرقم القومي", "الإدارة", "النوع", "من", "إلى", "الأيام", "الحالة", "ملاحظات"]
            )
            for v in vacations_qs:
                writer.writerow(
                    [
                        v.employee.full_name,
                        v.employee.national_id,
                        v.employee.department.name if v.employee.department else "",
                        v.get_vacation_type_display(),
                        v.start_date,
                        v.end_date,
                        v.days_count,
                        v.get_status_display(),
                        v.notes,
                    ]
                )
        elif tab == "employees":
            writer.writerow(
                [
                    "الاسم الكامل",
                    "الرقم القومي",
                    "الرقم الوظيفي",
                    "المسمى الوظيفي",
                    "الإدارة",
                    "الموبايل",
                    "الرصيد المتبقي",
                    "الحالة",
                ]
            )
            for e in employees_qs:
                writer.writerow(
                    [
                        e.full_name,
                        e.national_id,
                        e.employee_code or "",
                        e.job_title,
                        e.department.name if e.department else "",
                        e.phone,
                        e.current_vacation_balance,
                        e.get_approval_status_display(),
                    ]
                )
        else:
            writer.writerow(
                ["الموظف", "الرقم القومي", "الإدارة", "التاريخ", "المهمة", "نسبة التنفيذ (%)", "ملاحظات"]
            )
            for log in efficiency_qs:
                writer.writerow(
                    [
                        log.employee.full_name,
                        log.employee.national_id,
                        log.employee.department.name if log.employee.department else "",
                        log.work_date,
                        log.task_title,
                        log.completion_percentage,
                        log.daily_notes,
                    ]
                )
        return response

    if export == "excel":
        wb = Workbook()
        ws = wb.active
        ws.views.sheetView[0].rightToLeft = True

        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell_font = Font(name="Calibri", size=11)
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell_align = Alignment(horizontal="right", vertical="center", wrap_text=True)

        if tab == "vacations":
            ws.title = "الإجازات والمأموريات"
            headers = ["الموظف", "الرقم القومي", "الإدارة", "النوع", "من", "إلى", "الأيام", "الحالة", "ملاحظات"]
            rows = [
                [
                    v.employee.full_name,
                    v.employee.national_id,
                    v.employee.department.name if v.employee.department else "",
                    v.get_vacation_type_display(),
                    v.start_date.isoformat() if v.start_date else "",
                    v.end_date.isoformat() if v.end_date else "",
                    v.days_count,
                    v.get_status_display(),
                    v.notes or "",
                ]
                for v in vacations_qs
            ]
        elif tab == "employees":
            ws.title = "الموظفون"
            headers = [
                "الاسم الكامل",
                "الرقم القومي",
                "الرقم الوظيفي",
                "المسمى الوظيفي",
                "الإدارة",
                "الموبايل",
                "الرصيد المتبقي",
                "الحالة",
            ]
            rows = [
                [
                    e.full_name,
                    e.national_id,
                    e.employee_code or "",
                    e.job_title,
                    e.department.name if e.department else "",
                    e.phone or "",
                    e.current_vacation_balance,
                    e.get_approval_status_display(),
                ]
                for e in employees_qs
            ]
        else:
            ws.title = "الكفاءة التشغيلية"
            headers = ["الموظف", "الرقم القومي", "الإدارة", "التاريخ", "المهمة", "نسبة التنفيذ (%)", "ملاحظات"]
            rows = [
                [
                    log.employee.full_name,
                    log.employee.national_id,
                    log.employee.department.name if log.employee.department else "",
                    log.work_date.isoformat() if log.work_date else "",
                    log.task_title,
                    log.completion_percentage,
                    log.daily_notes or "",
                ]
                for log in efficiency_qs
            ]

        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_align
        ws.row_dimensions[1].height = 24

        for row in rows:
            ws.append(row)
            current_row = ws.max_row
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=current_row, column=col_idx)
                cell.font = cell_font
                cell.alignment = cell_align

        for col_idx in range(1, len(headers) + 1):
            col_letter = get_column_letter(col_idx)
            max_len = max(
                len(str(ws.cell(row=r, column=col_idx).value or ""))
                for r in range(1, ws.max_row + 1)
            )
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 45)

        output = BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"report_{tab}_{date.today().isoformat()}.xlsx"
        response = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    avg_efficiency = efficiency_qs.aggregate(avg=Avg("completion_percentage"))["avg"]

    context = {
        "active_tab": tab,
        "departments": departments,
        "efficiency_logs": efficiency_qs,
        "vacations": vacations_qs,
        "employees": employees_qs,
        "avg_efficiency": avg_efficiency,
        "filters": {
            "department": dept_id,
            "status": status,
            "vacation_type": vacation_type,
            "date_from": date_from,
            "date_to": date_to,
            "q": search,
        },
        "print_mode": print_mode,
        "read_only": True,
    }
    return render(request, "hr_core/admin_reports.html", context)