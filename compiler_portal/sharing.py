from django import forms
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from django.db.models import Q
from workbench.models import SharedCompilerCode, ClassSection, PortalUser, TeacherAssignment, Enrollment


def can_publish(user):
    return user.is_superuser or user.has_portal_role('ADMIN') or user.has_portal_role('TEACHER')


def global_codes():
    return SharedCompilerCode.objects.filter(all_students=True,class_section__isnull=True,lab__isnull=True,student__isnull=True)


def visible_codes(user):
    records=SharedCompilerCode.objects.all()
    if user.is_superuser or user.has_portal_role('ADMIN'):
        return records
    classes=Enrollment.objects.filter(student=user,active=True).values('class_section_id')
    audience=Q(all_students=True,class_section__isnull=True,lab__isnull=True,student__isnull=True) | Q(student=user) | Q(class_section_id__in=classes,student__isnull=True,lab__isnull=True)
    if can_publish(user):
        return records.filter(Q(created_by=user) | (audience & Q(published=True)))
    return records.filter(audience,published=True)


class SharedCodeForm(forms.ModelForm):
    class Meta:
        model=SharedCompilerCode
        fields=('title','editor_kind','code','class_section','student')
        widgets={'code':forms.Textarea(attrs={'rows':12,'spellcheck':'false'})}
    def __init__(self,*args,user=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['class_section'].help_text='Optional: choose a class, or leave both recipient fields empty to share with all students.'
        self.fields['student'].help_text='Optional: choose one student. Choose either a class or a student.'
        admin=user and (user.is_superuser or user.has_portal_role('ADMIN'))
        classes=ClassSection.objects.all() if admin else ClassSection.objects.filter(pk__in=TeacherAssignment.objects.filter(teacher=user).values('class_section_id'))
        self.fields['class_section'].queryset=classes.distinct()
        self.fields['student'].queryset=PortalUser.objects.filter(role='STUDENT') if admin else PortalUser.objects.filter(role='STUDENT',pk__in=Enrollment.objects.filter(class_section__in=classes,active=True).values('student_id')).distinct()
    def clean_code(self):
        code=self.cleaned_data['code']
        if len(code.encode())>256*1024:raise forms.ValidationError('Code must be at most 256 KB.')
        return code
    def clean(self):
        cleaned=super().clean()
        if cleaned.get('class_section') and cleaned.get('student'):
            raise forms.ValidationError('Choose a class or a student, not both.')
        return cleaned


@login_required
@require_http_methods(['GET','POST'])
def shared_code(request):
    allowed=can_publish(request.user)
    form=SharedCodeForm(request.POST or None,user=request.user)
    if request.method=='POST':
        if not allowed:return HttpResponseForbidden('Only administrators and teachers can publish shared code.')
        if request.POST.get('action')=='unpublish':
            try:record_id=int(request.POST.get('id',''))
            except ValueError:return HttpResponseForbidden('Invalid code selection.')
            records=SharedCompilerCode.objects.filter(pk=record_id)
            if not (request.user.is_superuser or request.user.has_portal_role('ADMIN')):
                records=records.filter(created_by=request.user)
            if not records.exists():return HttpResponseForbidden('You cannot manage another publisher’s code.')
            records.update(published=False)
            return redirect('compiler_shared_page')
        if form.is_valid():
            code=form.save(commit=False)
            code.created_by=request.user
            code.all_students=not (code.class_section_id or code.student_id)
            code.published=True
            code.save()
            return redirect('compiler_shared_page')
    items=list(visible_codes(request.user).select_related('created_by','class_section','student')[:100])
    for item in items:
        item.can_manage=allowed and (request.user.is_superuser or request.user.has_portal_role('ADMIN') or item.created_by_id==request.user.pk)
    return render(request,'compiler_shared.html',{'form':form,'items':items,'can_publish':allowed})


@login_required
@require_http_methods(['GET'])
def shared_api(request):
    rows=visible_codes(request.user).filter(published=True).select_related('created_by')[:100]
    return JsonResponse({'items':[{'id':row.pk,'title':row.title,'code':row.code,'editorKind':row.editor_kind,'editorLabel':row.get_editor_kind_display(),'teacher':row.created_by.get_full_name() or row.created_by.username,'createdAt':row.created_at.isoformat()} for row in rows]})
