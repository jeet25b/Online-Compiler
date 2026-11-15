from django import forms
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect
from django.views.decorators.http import require_http_methods
from workbench.models import SharedCompilerCode

class SharedCodeForm(forms.ModelForm):
    class Meta:
        model=SharedCompilerCode
        fields=('title','editor_kind','code')
        widgets={'code':forms.Textarea(attrs={'rows':12,'spellcheck':'false'})}
    def clean_code(self):
        code=self.cleaned_data['code']
        if len(code.encode())>256*1024: raise forms.ValidationError('Code must be at most 256 KB.')
        return code

def global_codes():
    return SharedCompilerCode.objects.filter(all_students=True,class_section__isnull=True,lab__isnull=True,student__isnull=True)

@login_required
@require_http_methods(['GET','POST'])
def shared_code(request):
    admin=request.user.is_superuser
    form=SharedCodeForm(request.POST or None)
    if request.method=='POST':
        if not admin: return HttpResponseForbidden('Only administrators can publish shared code.')
        if request.POST.get('action')=='unpublish':
            try: record_id=int(request.POST.get('id',''))
            except ValueError: return HttpResponseForbidden('Invalid code selection.')
            global_codes().filter(pk=record_id).update(published=False)
            return redirect('compiler_shared_page')
        if form.is_valid():
            code=form.save(commit=False)
            code.created_by=request.user
            code.all_students=True
            code.published=True
            code.save()
            return redirect('compiler_shared_page')
    items=global_codes().select_related('created_by')
    if not admin: items=items.filter(published=True)
    return render(request,'compiler_shared.html',{'form':form,'items':items[:100],'can_publish':admin})

@login_required
@require_http_methods(['GET'])
def shared_api(request):
    rows=global_codes().filter(published=True).select_related('created_by')[:100]
    return JsonResponse({'items':[{'id':row.pk,'title':row.title,'code':row.code,'editorKind':row.editor_kind,'editorLabel':row.get_editor_kind_display(),'teacher':row.created_by.get_full_name() or row.created_by.username,'createdAt':row.created_at.isoformat()} for row in rows]})
