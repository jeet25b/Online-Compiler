from django.test import TestCase, RequestFactory
from workbench.models import PortalUser, SharedCompilerCode
from compiler_portal.sharing import shared_code, visible_codes, SharedCodeForm

class SharingRoleTests(TestCase):
    def setUp(self):
        self.teacher=PortalUser.objects.create_user(username='teacher',role='TEACHER')
        self.other=PortalUser.objects.create_user(username='other',role='TEACHER')
        self.student=PortalUser.objects.create_user(username='student',role='STUDENT')
        self.stranger=PortalUser.objects.create_user(username='stranger',role='STUDENT')
    def post(self,user,data):
        request=RequestFactory().post('/compiler/shared-code/',data);request.user=user
        return shared_code(request)
    def test_teacher_publish_visible_to_student(self):
        response=self.post(self.teacher,{'title':'Example','editor_kind':'worksheet','code':'select 1 from dual'})
        self.assertEqual(response.status_code,302)
        record=SharedCompilerCode.objects.get()
        self.assertTrue(record.all_students)
        self.assertEqual(record.created_by,self.teacher)
        self.assertIn(record,visible_codes(self.student))
    def test_student_cannot_publish_and_teacher_cannot_unpublish_others(self):
        self.assertEqual(self.post(self.student,{'title':'No'}).status_code,403)
        record=SharedCompilerCode.objects.create(created_by=self.other,title='Other',code='select 1 from dual',editor_kind='worksheet',all_students=True)
        self.assertEqual(self.post(self.teacher,{'action':'unpublish','id':record.pk}).status_code,403)
        record.refresh_from_db();self.assertTrue(record.published)
    def test_targeted_and_unpublished_visibility(self):
        target=SharedCompilerCode.objects.create(created_by=self.teacher,title='Private',code='select 1 from dual',editor_kind='worksheet',student=self.student)
        hidden=SharedCompilerCode.objects.create(created_by=self.teacher,title='Draft',code='select 1 from dual',editor_kind='worksheet',all_students=True,published=False)
        self.assertIn(target,visible_codes(self.student))
        self.assertNotIn(target,visible_codes(self.stranger))
        self.assertNotIn(hidden,visible_codes(self.student))
    def test_teacher_cannot_target_unassigned_student(self):
        form=SharedCodeForm({'title':'Private','editor_kind':'worksheet','code':'select 1 from dual','student':self.stranger.pk},user=self.teacher)
        self.assertFalse(form.is_valid())
        self.assertIn('student',form.errors)
