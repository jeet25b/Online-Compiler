from django.test import TestCase, RequestFactory
from django.urls import resolve, reverse
from workbench.models import PortalUser
from workbench.portal_views import teacher_dashboard
from compiler_portal.views import TeacherLogin, AdminLogin

class ManagementModuleTests(TestCase):
    def setUp(self):
        self.teacher=PortalUser.objects.create_user(username='teacher-test',password='Teacher-secret-71832',role='TEACHER')
        self.student=PortalUser.objects.create_user(username='student-test',password='Student-secret-71832',role='STUDENT')
        self.admin=PortalUser.objects.create_superuser(username='admin-test',password='Admin-secret-71832',email='admin@example.test')
    def test_management_routes(self):
        for url in ['/admin/','/admin/workbench/portaluser/','/portal/teacher/','/portal/classes/','/portal/teacher/history/','/portal/teacher/attendance/']:
            self.assertIsNotNone(resolve(url))
    def test_role_landing_pages(self):
        self.assertEqual(TeacherLogin().get_success_url(),'/portal/teacher/')
        self.assertEqual(AdminLogin().get_success_url(),'/admin/')
    def test_teacher_dashboard_renders(self):
        request=RequestFactory().get('/portal/teacher/')
        request.user=self.teacher;request.session={'portal_active_role':'TEACHER'}
        response=teacher_dashboard(request)
        self.assertEqual(response.status_code,200)
        self.assertIn(b'Teacher',response.content)
    def test_student_cannot_open_teacher_dashboard(self):
        request=RequestFactory().get('/portal/teacher/')
        request.user=self.student;request.session={'portal_active_role':'STUDENT'}
        self.assertEqual(teacher_dashboard(request).status_code,302)
    def test_student_and_teacher_cannot_open_admin(self):
        for user in [self.student,self.teacher]:
            self.client.force_login(user)
            response=self.client.get('/admin/')
            self.assertEqual(response.status_code,302)
    def test_admin_user_management_renders(self):
        self.client.force_login(self.admin)
        response=self.client.get('/admin/workbench/portaluser/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'teacher-test')

    def test_nonstaff_admin_login_does_not_redirect_back_to_admin(self):
        self.client.force_login(self.student)
        response=self.client.get('/admin/login/?next=/admin/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'Log in')
    def test_authorized_admin_redirect_chain_finishes(self):
        self.client.force_login(self.admin)
        response=self.client.get('/admin/login/?next=/admin/',follow=True)
        self.assertEqual(response.status_code,200)
        self.assertLessEqual(len(response.redirect_chain),1)
    def test_unauthenticated_admin_redirect_chain_finishes_at_login(self):
        response=self.client.get('/admin/',follow=True)
        self.assertEqual(response.status_code,200)
        self.assertLessEqual(len(response.redirect_chain),1)
