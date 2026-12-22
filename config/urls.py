from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path

from hr_core import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", views.login_view, name="login"),
    path("register/", views.employee_register, name="employee_register"),
    path("logout/", views.admin_logout, name="admin_logout"),
    path("employee-portal/", views.employee_portal, name="employee_portal"),
    path("employee-portal/vacation/submit/", views.submit_vacation, name="submit_vacation"),
    path("employee-portal/efficiency/submit/", views.submit_efficiency, name="submit_efficiency"),
    path("hr-admin/", views.admin_dashboard, name="admin_dashboard"),
    path("hr-admin/employees/", views.admin_dashboard, name="employee_list"),
    path("hr-admin/reports/", views.admin_reports, name="admin_reports"),
    path("hr-admin/employee/review/<int:employee_id>/", views.admin_review_employee, name="admin_review_employee"),
    path("hr-admin/vacation/review/<int:vacation_id>/", views.admin_review_vacation, name="admin_review_vacation"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)