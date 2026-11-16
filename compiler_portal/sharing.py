import logging
from django import forms
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from django.db.models import Q
from workbench.models import SharedCompilerCode, ClassSection, PortalUser, TeacherAssignment, Enrollment


logger=logging.getLogger(__name__)

def can_publish(user):
    return user.is_superuser or user.has_portal_role('ADMIN') or user.has_portal_role('TEACHER')


def global_codes():
    return SharedCompilerCode.objects.filter(all_students=True,class_section__isnull=True,lab__isnull=True,student__isnull=True)


def visible_codes(user):
    records=SharedCompilerCode.objects.all()
    if user.is_superuser or user.has_portal_role('ADMIN'):
        return records
    if can_publish(user):
        return records.filter(Q(created_by=user) | Q(published=True))
    return records.filter(published=True)



class SharedCodeForm(forms.ModelForm):
    class Meta:
        model=SharedCompilerCode
        fields=('title','code')
        widgets={'code':forms.Textarea(attrs={'rows':12,'spellcheck':'false'})}
    def __init__(self,*args,user=None,**kwargs):
        super().__init__(*args,**kwargs)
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
            code.editor_kind=SharedCompilerCode.EditorKind.SQLCL
            code.all_students=True
            code.class_section=None
            code.student=None
            code.lab=None
            code.published=True
            code.save()
            from django.urls import reverse
            return redirect(reverse('compiler_shared_page') + '?published=' + str(code.pk))
        logger.warning('Shared code publish validation failed fields=%s', ','.join(sorted(form.errors)))
    items=list(visible_codes(request.user).select_related('created_by','class_section','student')[:100])
    for item in items:
        item.can_manage=allowed and (request.user.is_superuser or request.user.has_portal_role('ADMIN') or item.created_by_id==request.user.pk)
    published_id=request.GET.get('published','')
    published_ok=published_id.isdigit() and SharedCompilerCode.objects.filter(pk=int(published_id),created_by=request.user,published=True).exists()
    return render(request,'compiler_shared.html',{'form':form,'items':items,'can_publish':allowed,'published_ok':published_ok})


@login_required
@require_http_methods(['GET'])
def shared_api(request):
    rows=visible_codes(request.user).filter(published=True).select_related('created_by')[:100]
    return JsonResponse({'items':[{'id':row.pk,'title':row.title,'code':row.code,'editorKind':row.editor_kind,'editorLabel':row.get_editor_kind_display(),'teacher':row.created_by.get_full_name() or row.created_by.username,'createdAt':row.created_at.isoformat()} for row in rows]})
