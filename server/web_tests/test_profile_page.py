"""Profile page (owner's choice): tapping your name in the top bar opens /profile/, with your photo,
name, bio, school details, academic snapshot and account. Photos are owner-only, checked by their
bytes, cleaned of hidden metadata and served safely. Synthetic data only."""
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from academics import photos, services
from academics.models import MAX_PHOTO_BYTES
from security_tests.photo_samples import jpeg, png, png_chunk, webp
from .base import WebsiteCase


def upload(client, content, name='me.png', content_type='image/png'):
    return client.post(reverse('student_web:profile-photo-upload'),
                       {'photo': SimpleUploadedFile(name, content, content_type=content_type)})


class PhotoCheckTests(WebsiteCase):
    def test_hidden_metadata_is_removed_from_every_type(self):
        cases = (
            (jpeg(b'Exif\x00\x00GPS 6.5244N 3.3792E'), 'image/jpeg', b'GPS'),
            (png(png_chunk(b'tEXt', b'Location\x00Lagos') + png_chunk(b'eXIf', b'GPS data')), 'image/png', b'Lagos'),
            (webp(b'GPS 6.5244N'), 'image/webp', b'GPS'),
        )
        for content, kind, secret in cases:
            with self.subTest(kind=kind):
                self.assertIn(secret, content)
                found, cleaned = photos.clean(content)
                self.assertEqual(found, kind)
                self.assertNotIn(secret, cleaned)
                self.assertEqual(photos.clean(cleaned), (kind, cleaned))  # already clean: unchanged
        self.assertEqual(photos.clean(webp(b'GPS'))[1][20] & 0x0C, 0)  # VP8X no longer claims EXIF

    def test_wrong_type_damaged_and_too_large_are_refused(self):
        for content, reason in ((b'', 'type'), (b'GIF89a', 'type'), (b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'type'),
                                (b'%PDF-1.7', 'type'), (jpeg()[:-6], 'damaged'), (png()[:-12], 'damaged'),
                                (png().replace(b'IDAT', b'IDAX'), 'damaged'), (webp()[:-3], 'damaged'),
                                (b'\xff\xd8\xff' + b'\x00' * MAX_PHOTO_BYTES, 'size')):
            with self.subTest(reason=reason, start=content[:6]), self.assertRaises(photos.PhotoRejected) as caught:
                photos.clean(content)
            self.assertEqual(caught.exception.reason, reason)


class ProfilePageTests(WebsiteCase):
    def export(self, client=None):
        return (client or self.client_a).get(reverse('student_web:data-export'))

    def test_signed_out_visitors_are_sent_to_login(self):
        for name in ('profile', 'profile-photo'):
            self.assertRedirects(self.client.get(reverse(f'student_web:{name}')), reverse('accounts:login'),
                                 fetch_redirect_response=False)
        self.assertRedirects(upload(self.client, png()), reverse('accounts:login'), fetch_redirect_response=False)

    def test_the_name_chip_opens_the_profile_and_shows_the_photo(self):
        self.seed()
        page = self.client_a.get(reverse('student_web:course-list')).content.decode()
        self.assertIn(f'<a class="user-chip" href="{reverse("student_web:profile")}"><img class="chip-avatar" '
                      f'src="{reverse("student_web:profile-photo")}"', page)
        self.assertIn('<span class="chip-name">alpha</span>', page)

    def test_profile_shows_details_snapshot_and_account_only_to_its_owner(self):
        self.seed()
        services.profiles.create(self.identity_a, display_name='Ada', institution='Synthetic University',
                                 programme='B.Sc. Testing', level='300', bio='Synthetic bio line.')
        page = self.client_a.get(reverse('student_web:profile'))
        self.assertEqual(page.status_code, 200)
        for text in ('Synthetic University', 'B.Sc. Testing', '300 level', 'Synthetic bio line.', '@alpha',
                     'Academic snapshot', 'Study streak', 'Member since', 'Change email', 'Verified',
                     'Change it in'):
            self.assertContains(page, text)
        self.assertContains(page, reverse('student_web:email-change'))
        self.assertContains(page, reverse('student_web:profile-edit') + '?from=profile')
        other = self.client_b.get(reverse('student_web:profile'))
        self.assertNotContains(other, 'Synthetic University')
        self.assertNotContains(other, 'Synthetic bio line.')
        self.assertIn('no-store', page['Cache-Control'])

    def test_photo_upload_is_owner_only_cleaned_and_safely_served(self):
        self.seed()
        without = self.client_a.get(reverse('student_web:profile-photo'))
        self.assertEqual(without['Content-Type'], 'image/svg+xml')
        self.assertIn(b'>A</text>', without.content)  # alpha's initial
        self.assertNotIn(b'<script', without.content)
        response = upload(self.client_a, jpeg(b'Exif\x00\x00GPS 6.5244N'), 'IMG_1.jpg', 'image/jpeg')
        self.assertRedirects(response, reverse('student_web:profile'), fetch_redirect_response=False)
        served = self.client_a.get(reverse('student_web:profile-photo'))
        self.assertEqual(served['Content-Type'], 'image/jpeg')
        self.assertNotIn(b'GPS', served.content)
        self.assertEqual(served['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(served['Content-Security-Policy'], "default-src 'none'; sandbox")
        self.assertEqual(served['Cross-Origin-Resource-Policy'], 'same-origin')
        self.assertEqual(served['Cache-Control'], 'private, no-cache')
        self.assertIn('Cookie', served['Vary'])
        again = self.client_a.get(reverse('student_web:profile-photo'), HTTP_IF_NONE_MATCH=served['ETag'])
        self.assertEqual(again.status_code, 304)
        # Student B never gets A's photo: B sees their own initials.
        other = self.client_b.get(reverse('student_web:profile-photo'))
        self.assertEqual(other['Content-Type'], 'image/svg+xml')
        self.assertContains(self.client_a.get(reverse('student_web:profile')), 'Remove photo')
        self.assertRedirects(self.client_a.post(reverse('student_web:profile-photo-remove')), reverse('student_web:profile'),
                             fetch_redirect_response=False)
        self.assertEqual(self.client_a.get(reverse('student_web:profile-photo'))['Content-Type'], 'image/svg+xml')

    def test_bad_photos_are_refused_with_a_clear_message(self):
        self.seed()
        for content, message in ((b'GIF89a not allowed', 'Choose a JPG, PNG or WebP photo.'),
                                 (png()[:-12], 'This photo could not be read.'),
                                 (b'\x89PNG\r\n\x1a\n' + b'\x00' * MAX_PHOTO_BYTES, 'Choose a photo no larger than 1 MB.')):
            with self.subTest(message=message):
                response = upload(self.client_a, content)
                self.assertEqual(response.status_code, 400)
                self.assertContains(response, message, status_code=400)
        self.assertIsNone(services.profile_photos.current(self.identity_a))
        self.assertEqual(self.client_a.get(reverse('student_web:profile-photo'))['Content-Type'], 'image/svg+xml')
        self.assertEqual(self.client_a.post(reverse('student_web:profile-photo-upload'), {}).status_code, 400)
        self.assertEqual(self.client_a.get(reverse('student_web:profile-photo-upload')).status_code, 405)

    def test_upload_and_remove_need_csrf(self):
        self.seed()
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.client_a.cookies
        self.assertEqual(upload(strict, png()).status_code, 403)
        self.assertEqual(strict.post(reverse('student_web:profile-photo-remove')).status_code, 403)

    def test_bio_is_edited_with_the_profile_and_returns_to_the_profile_page(self):
        self.seed()
        url = reverse('student_web:profile-edit') + '?from=profile'
        response = self.client_a.post(url, {'display_name': '', 'institution': '', 'programme': '', 'level': '',
                                            'bio': '  Loves statistics.  '})
        self.assertRedirects(response, reverse('student_web:profile'), fetch_redirect_response=False)
        self.assertEqual(services.profiles.current(self.identity_a).bio, 'Loves statistics.')
        for bad in ('x' * 161, 'tab\there'):
            with self.subTest(bad=bad):
                self.assertEqual(self.client_a.post(url, {'bio': bad, 'version': 1}).status_code, 400)
        full_name = self.client_a.post(reverse('student_web:full-name') + '?from=profile',
                                       {'full_name': 'Synthetic Alpha', 'previous_name': ''})
        self.assertRedirects(full_name, reverse('student_web:profile'), fetch_redirect_response=False)

    def test_download_my_data_has_the_bio_and_notes_the_photo_without_the_picture(self):
        self.seed()
        services.profiles.create(self.identity_a, bio='Synthetic bio.')
        upload(self.client_a, png())
        data = json.loads(self.export().content)
        self.assertEqual(data['profile']['bio'], 'Synthetic bio.')
        self.assertEqual(data['profile_photo']['content_type'], 'image/png')
        self.assertEqual(data['profile_photo']['size_bytes'], len(photos.clean(png())[1]))
        self.assertNotIn('content', data['profile_photo'])
        self.assertIsNone(json.loads(self.export(self.client_b).content)['profile_photo'])

    def test_privacy_notice_names_the_photo_and_bio(self):
        page = self.client.get(reverse('accounts:privacy'))
        self.assertContains(page, 'Profile photo:')
        self.assertContains(page, 'a short bio')
