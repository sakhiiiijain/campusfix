import cloudinary
import cloudinary.uploader
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    """Keeps photos in PostgreSQL, so they survive restarts and need no extra service.

    Uploads are re-encoded to at most 1600 px first, which keeps rows small. The `media` view
    serves them, so a photo always needs a login.
    """

    @staticmethod
    def _files():
        from .models import StoredFile  # models are not loaded when settings build the storage

        return StoredFile.objects

    def _save(self, name, content):
        content.seek(0)
        self._files().create(name=name, data=content.read())
        return name

    def _open(self, name, mode="rb"):
        data = self._files().filter(name=name).values_list("data", flat=True).first()
        if data is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(data), name=name)

    def exists(self, name):
        return self._files().filter(name=name).exists()

    def delete(self, name):
        self._files().filter(name=name).delete()

    def size(self, name):
        return self._open(name).size

    def url(self, name):
        return settings.MEDIA_URL + name


@deconstructible
class CloudinaryStorage(Storage):
    """Small Django storage for Cloudinary. The SDK reads CLOUDINARY_URL itself."""

    folder = "campusfix"

    def _public_id(self, name):
        return f"{self.folder}/{name.rsplit('.', 1)[0]}"

    def _save(self, name, content):
        content.seek(0)
        cloudinary.uploader.upload(
            content, public_id=self._public_id(name), resource_type="image", overwrite=False
        )
        return name

    def exists(self, name):
        return False  # names are random UUIDs

    def delete(self, name):
        cloudinary.uploader.destroy(self._public_id(name))

    def url(self, name):
        return cloudinary.CloudinaryImage(self._public_id(name)).build_url(
            secure=True, format="jpg"
        )
