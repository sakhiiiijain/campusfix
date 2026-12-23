import cloudinary
import cloudinary.uploader
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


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
