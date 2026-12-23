import io

from django.db import transaction
from django.test import TestCase
from PIL import Image

from complaints.images import clean_photo
from complaints.models import Photo, StoredFile

from .base import fast, photo, report, user


@fast
class DatabasePhotoTests(TestCase):
    def setUp(self):
        self.asha = user("asha")
        report(self.asha, photos=[clean_photo(photo(size=(2400, 1200)))])
        self.photo = Photo.objects.get()

    def test_photo_is_served_from_the_database_to_logged_in_users_only(self):
        url = self.photo.image.url
        self.assertRegex(url, r"^/media/photos/[0-9a-f]{32}\.jpg$")
        self.assertRedirects(
            self.client.get(url), f"/login/?next={url}", fetch_redirect_response=False
        )
        self.client.force_login(self.asha)
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        image = Image.open(io.BytesIO(b"".join(response.streaming_content)))
        self.assertEqual(image.size, (1600, 800))

    def test_storage_reports_and_deletes_files(self):
        storage, name = self.photo.image.storage, self.photo.image.name
        self.assertTrue(storage.exists(name))
        self.assertEqual(storage.size(name), len(StoredFile.objects.get().data))
        storage.delete(name)
        self.assertFalse(storage.exists(name))
        self.client.force_login(self.asha)
        self.assertEqual(self.client.get(self.photo.image.url).status_code, 404)

    def test_a_failed_report_leaves_no_photo_behind(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            report(self.asha, title="Broken window latch", photos=[clean_photo(photo())])
            raise RuntimeError
        self.assertEqual(StoredFile.objects.count(), 1)
