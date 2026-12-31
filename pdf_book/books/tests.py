"""Tests for the PDF Book public library and staff admin upload portal."""

import shutil
import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import Book, Category, DailyPageView
from .validators import validate_pdf_file

User = get_user_model()

SAMPLE_PDF_BYTES = (
    b'%PDF-1.4\n'
    b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n'
    b'2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n'
    b'trailer\n<< /Root 1 0 R >>\n%%EOF\n'
)


def make_pdf_upload(name='sample.pdf', content=SAMPLE_PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type='application/pdf')


def make_cover_upload(name='cover.png'):
    image = Image.new('RGB', (1, 1), color='white')
    image_bytes = BytesIO()
    image.save(image_bytes, format='PNG')
    return SimpleUploadedFile(name, image_bytes.getvalue(), content_type='image/png')


class TempMediaMixin:
    """Isolate uploaded media files per test class in a temporary directory."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._temp_media_dir = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._temp_media_dir)
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        shutil.rmtree(cls._temp_media_dir, ignore_errors=True)
        super().tearDownClass()


class BookModelAndValidatorTests(TempMediaMixin, TestCase):
    def test_validate_pdf_file_accepts_valid_pdf(self):
        uploaded = make_pdf_upload('guide.pdf')
        validate_pdf_file(uploaded)

    def test_validate_pdf_file_rejects_non_pdf_extension(self):
        uploaded = SimpleUploadedFile('notes.txt', SAMPLE_PDF_BYTES, content_type='text/plain')
        with self.assertRaises(ValidationError):
            validate_pdf_file(uploaded)

    def test_validate_pdf_file_rejects_spoofed_extension_without_magic_header(self):
        uploaded = SimpleUploadedFile('fake.pdf', b'not really a pdf', content_type='application/pdf')
        with self.assertRaises(ValidationError):
            validate_pdf_file(uploaded)

    def test_unique_slug_generation_for_duplicate_and_non_ascii_titles(self):
        b1 = Book.objects.create(title='Python Guide', author='Alice', pdf_file=make_pdf_upload('p1.pdf'))
        b2 = Book.objects.create(title='Python Guide', author='Bob', pdf_file=make_pdf_upload('p2.pdf'))
        b3 = Book.objects.create(title='日本語の本', author='Ken', pdf_file=make_pdf_upload('p3.pdf'))

        self.assertEqual(b1.slug, 'python-guide')
        self.assertEqual(b2.slug, 'python-guide-2')
        self.assertTrue(b3.slug.startswith('book-'))
        self.assertGreater(b1.file_size_bytes, 0)


class PublicLibraryViewsTests(TempMediaMixin, TestCase):
    def setUp(self):
        self.cat_prog = Category.objects.create(name='Programming')
        self.cat_design = Category.objects.create(name='Design')

        self.published_book = Book.objects.create(
            title='Django Deep Dive',
            author='Jane Doe',
            category=self.cat_prog,
            description='Comprehensive Django patterns.',
            pdf_file=make_pdf_upload('django.pdf'),
            download_count=10,
            is_published=True,
        )
        self.second_book = Book.objects.create(
            title='Typography Basics',
            author='John Roe',
            category=self.cat_design,
            description='Editorial grid systems.',
            pdf_file=make_pdf_upload('type.pdf'),
            download_count=3,
            is_published=True,
        )
        self.draft_book = Book.objects.create(
            title='Secret Draft',
            author='Hidden Author',
            category=self.cat_prog,
            pdf_file=make_pdf_upload('draft.pdf'),
            is_published=False,
        )

    def test_home_lists_only_published_books_and_supports_filters(self):
        resp = self.client.get(reverse('library:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '/static/images/math-logo.jpg')
        self.assertContains(resp, 'data-favorite-toggle')
        self.assertContains(resp, f'data-book-id="{self.published_book.pk}"')
        self.assertContains(resp, reverse('library:favorites'))
        self.assertContains(resp, 'Django Deep Dive')
        self.assertContains(resp, 'Typography Basics')
        self.assertNotContains(resp, 'Secret Draft')

        search_resp = self.client.get(reverse('library:home'), {'q': 'Typography'})
        self.assertNotContains(search_resp, 'Django Deep Dive')
        self.assertContains(search_resp, 'Typography Basics')

        cat_resp = self.client.get(reverse('library:home'), {'category': self.cat_prog.slug})
        self.assertContains(cat_resp, 'Django Deep Dive')
        self.assertNotContains(cat_resp, 'Typography Basics')

    def test_favorites_page_shows_only_requested_published_books(self):
        response = self.client.get(
            reverse('library:favorites'),
            {'ids': f'{self.second_book.pk},invalid,{self.published_book.pk},{self.draft_book.pk}'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Typography Basics')
        self.assertContains(response, 'Django Deep Dive')
        self.assertNotContains(response, 'Secret Draft')
        self.assertLess(
            response.content.index(b'Typography Basics'),
            response.content.index(b'Django Deep Dive'),
        )

    def test_favorites_page_shows_empty_state_without_saved_ids(self):
        response = self.client.get(reverse('library:favorites'))

        self.assertContains(response, 'data-favorites-empty')
        self.assertContains(response, reverse('library:home'))

    def test_public_page_views_are_aggregated_and_staff_views_are_excluded(self):
        detail_url = reverse('library:book_detail', kwargs={'slug': self.published_book.slug})
        self.client.get(reverse('library:home'))
        self.client.get(reverse('library:home'))
        self.client.get(detail_url)

        today = timezone.localdate()
        home_views = DailyPageView.objects.get(view_date=today, page_key='home')
        book_views = DailyPageView.objects.get(
            view_date=today,
            page_key=f'book:{self.published_book.pk}',
        )
        self.assertEqual(home_views.view_count, 2)
        self.assertEqual(book_views.view_count, 1)
        self.assertEqual(DailyPageView.objects.count(), 2)

        staff = User.objects.create_user(username='viewer', password='Password123!', is_staff=True)
        self.client.force_login(staff)
        self.client.get(reverse('library:home'))
        self.client.get(detail_url)

        home_views.refresh_from_db()
        book_views.refresh_from_db()
        self.assertEqual(home_views.view_count, 2)
        self.assertEqual(book_views.view_count, 1)

    @override_settings(ALLOWED_HOSTS=['lightweight-workforce-roommate-workflow.trycloudflare.com'])
    def test_cloudflare_tunnel_host_is_allowed(self):
        response = self.client.get(
            reverse('library:home'),
            HTTP_HOST='lightweight-workforce-roommate-workflow.trycloudflare.com',
        )

        self.assertEqual(response.status_code, 200)

    def test_language_switch_translates_page_and_remembers_choice(self):
        home_url = reverse('library:home')
        default_resp = self.client.get(home_url, HTTP_ACCEPT_LANGUAGE='en-US,en;q=0.9')
        self.assertContains(default_resp, 'lang="km"')
        self.assertContains(default_resp, 'រកមើលសៀវភៅ')

        switch_resp = self.client.post(
            reverse('set_language'),
            {'language': 'km', 'next': home_url},
        )
        self.assertEqual(switch_resp.status_code, 302)

        khmer_resp = self.client.get(home_url)
        self.assertContains(khmer_resp, 'lang="km"')
        self.assertContains(khmer_resp, 'រកមើលសៀវភៅ')
        self.assertContains(khmer_resp, 'id="site-language"')
        self.assertNotContains(khmer_resp, 'Change language')
        detail_resp = self.client.get(
            reverse('library:book_detail', kwargs={'slug': self.published_book.slug})
        )
        self.assertContains(detail_resp, 'Django Deep Dive — បណ្ណាល័យសៀវភៅ PDF')
        self.assertContains(detail_resp, 'មើល PDF តាមអ៊ីនធឺណិត')

        self.client.post(
            reverse('set_language'),
            {'language': 'en', 'next': home_url},
        )
        english_resp = self.client.get(home_url, HTTP_ACCEPT_LANGUAGE='km-KH,km;q=0.9')
        self.assertContains(english_resp, 'lang="en"')
        self.assertContains(english_resp, 'Browse Books')

    def test_draft_book_hidden_from_public_but_visible_to_staff(self):
        url = reverse('library:book_detail', kwargs={'slug': self.draft_book.slug})
        self.assertEqual(self.client.get(url).status_code, 404)

        staff = User.objects.create_user(username='editor', password='Password123!', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_download_serves_pdf_attachment_and_increments_count(self):
        url = reverse('library:book_download', kwargs={'slug': self.published_book.slug})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('attachment;', resp['Content-Disposition'])
        self.assertIn('django-deep-dive.pdf', resp['Content-Disposition'])
        body = b''.join(resp.streaming_content)
        self.assertTrue(body.startswith(b'%PDF-'))

        self.published_book.refresh_from_db()
        self.assertEqual(self.published_book.download_count, 11)

    def test_preview_serves_inline_pdf(self):
        url = reverse('library:book_preview', kwargs={'slug': self.published_book.slug})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('inline;', resp['Content-Disposition'])


class AdminPortalViewsTests(TempMediaMixin, TestCase):
    def setUp(self):
        self.regular_user = User.objects.create_user(
            username='reader',
            password='Password123!',
            is_staff=False,
        )
        self.staff_user = User.objects.create_user(
            username='adminuser',
            password='Password123!',
            is_staff=True,
        )

    def test_portal_requires_staff_authentication(self):
        dashboard_url = reverse('portal:dashboard')
        anon_resp = self.client.get(dashboard_url)
        self.assertRedirects(anon_resp, f"{reverse('portal:login')}?next={dashboard_url}")

        self.client.force_login(self.regular_user)
        non_staff_resp = self.client.get(dashboard_url)
        self.assertEqual(non_staff_resp.status_code, 403)

    def test_portal_forms_use_selected_khmer_language(self):
        self.client.force_login(self.staff_user)
        self.client.post(
            reverse('set_language'),
            {'language': 'km', 'next': reverse('portal:upload')},
        )

        upload_resp = self.client.get(reverse('portal:upload'))
        self.assertContains(upload_resp, 'ចំណងជើង')
        self.assertContains(upload_resp, 'រូបភាពគម្រប')

        dashboard_resp = self.client.get(reverse('portal:dashboard'))
        self.assertContains(dashboard_resp, 'សៀវភៅសរុប')

    def test_dashboard_shows_recent_page_views_and_top_viewed_books(self):
        book = Book.objects.create(
            title='Most Viewed Guide',
            author='Reader',
            pdf_file=make_pdf_upload('most-viewed.pdf'),
        )
        today = timezone.localdate()
        DailyPageView.objects.create(view_date=today, page_key='home', view_count=5)
        DailyPageView.objects.create(
            view_date=today,
            page_key=f'book:{book.pk}',
            book=book,
            view_count=3,
        )
        DailyPageView.objects.create(
            view_date=today - timedelta(days=30),
            page_key='book:old',
            book=book,
            view_count=20,
        )
        self.client.force_login(self.staff_user)

        response = self.client.get(reverse('portal:dashboard'))

        self.assertEqual(response.context['stats']['today_page_views'], 8)
        self.assertEqual(response.context['stats']['last_30_days_page_views'], 8)
        self.assertEqual(
            list(response.context['top_viewed_books']),
            [{'book__title': 'Most Viewed Guide', 'book__slug': book.slug, 'view_count': 3}],
        )
        self.assertContains(response, 'ចំនួនមើលទំព័រថ្ងៃនេះ')

    def test_staff_can_upload_edit_toggle_and_delete_pdf_book(self):
        self.client.force_login(self.staff_user)

        upload_resp = self.client.post(
            reverse('portal:upload'),
            {
                'title': 'PostgreSQL Internals',
                'author': 'Egor Rogov',
                'new_category': 'Databases',
                'published_year': '2024',
                'page_count': '410',
                'description': 'How PostgreSQL executes queries.',
                'pdf_file': make_pdf_upload('pg-internals.pdf'),
                'cover_image': make_cover_upload('pg-internals.png'),
                'is_published': 'on',
            },
            follow=True,
        )
        self.assertEqual(upload_resp.status_code, 200)
        book = Book.objects.get(title='PostgreSQL Internals')
        self.assertEqual(book.uploaded_by, self.staff_user)
        self.assertEqual(book.category.name, 'Databases')
        self.assertTrue(book.is_published)
        stored_name = book.pdf_file.name
        self.assertTrue(book.pdf_file.storage.exists(stored_name))
        cover_name = book.cover_image.name
        self.assertTrue(book.cover_image.storage.exists(cover_name))

        # Edit metadata
        edit_resp = self.client.post(
            reverse('portal:edit', kwargs={'pk': book.pk}),
            {
                'title': 'PostgreSQL Internals Revised',
                'author': 'Egor Rogov',
                'category': book.category_id,
                'description': 'Updated edition.',
                'is_published': 'on',
            },
            follow=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        book.refresh_from_db()
        self.assertEqual(book.title, 'PostgreSQL Internals Revised')

        # Toggle publish off
        toggle_resp = self.client.post(
            reverse('portal:toggle_publish', kwargs={'pk': book.pk}),
            follow=True,
        )
        self.assertEqual(toggle_resp.status_code, 200)
        book.refresh_from_db()
        self.assertFalse(book.is_published)

        # Delete book and ensure stored PDF file is removed
        storage = book.pdf_file.storage
        delete_resp = self.client.post(
            reverse('portal:delete', kwargs={'pk': book.pk}),
            follow=True,
        )
        self.assertEqual(delete_resp.status_code, 200)
        self.assertFalse(Book.objects.filter(pk=book.pk).exists())
        self.assertFalse(storage.exists(stored_name))
        self.assertFalse(storage.exists(cover_name))

    def test_book_upload_requires_cover_image(self):
        self.client.force_login(self.staff_user)
        response = self.client.post(
            reverse('portal:upload'),
            {
                'title': 'Image Required',
                'author': 'Test Author',
                'pdf_file': make_pdf_upload('image-required.pdf'),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('cover_image', response.context['form'].errors)
        self.assertFalse(Book.objects.filter(title='Image Required').exists())

    def test_book_upload_form_has_cover_image_file_input(self):
        self.client.force_login(self.staff_user)
        self.client.post(
            reverse('set_language'),
            {'language': 'en', 'next': reverse('portal:upload')},
        )
        response = self.client.get(reverse('portal:upload'))

        self.assertContains(response, 'id="cover-dropzone"')
        self.assertContains(response, 'id="id_cover_image"')
        self.assertContains(response, 'type="file"')
        self.assertContains(response, 'Choose a cover image or drop it here')

    def test_staff_can_manage_categories(self):
        self.client.force_login(self.staff_user)
        create_resp = self.client.post(
            reverse('portal:categories'),
            {'name': 'Algorithms', 'description': 'Data structures and algorithms'},
            follow=True,
        )
        self.assertEqual(create_resp.status_code, 200)
        cat = Category.objects.get(name='Algorithms')

        del_resp = self.client.post(
            reverse('portal:category_delete', kwargs={'pk': cat.pk}),
            follow=True,
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(Category.objects.filter(pk=cat.pk).exists())


@override_settings(DEBUG=False)
class ProductionMediaTests(TempMediaMixin, TestCase):
    def test_cover_is_served_but_pdf_path_is_not_public(self):
        book = Book.objects.create(
            title='Guide',
            author='A',
            pdf_file=make_pdf_upload(),
            cover_image=make_cover_upload(),
        )

        self.assertEqual(self.client.get(book.cover_image.url).status_code, 200)
        self.assertEqual(self.client.get(book.pdf_file.url).status_code, 404)
        preview = reverse('library:book_preview', args=[book.slug])
        self.assertEqual(self.client.get(preview).status_code, 200)
