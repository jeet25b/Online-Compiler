from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from .models import StoredFile

@deconstructible
class DatabaseStorage(Storage):
    def _open(self, name, mode='rb'):
        try:
            row = StoredFile.objects.get(name=name)
        except StoredFile.DoesNotExist:
            raise FileNotFoundError(name) from None
        return ContentFile(bytes(row.content), name=name)
    def _save(self, name, content):
        data = b''.join(content.chunks())
        StoredFile.objects.update_or_create(name=name, defaults={'content':data})
        return name
    def exists(self, name):
        return StoredFile.objects.filter(name=name).exists()
    def delete(self, name):
        StoredFile.objects.filter(name=name).delete()
    def size(self, name):
        return len(StoredFile.objects.get(name=name).content)
    def url(self, name):
        # Avatars are served by the authenticated portal endpoint, not public media.
        return '/api/portal/avatar'
