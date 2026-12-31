"""Database models for the PDF Book library."""

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils.text import slugify

from .validators import validate_cover_image, validate_pdf_file


def _generate_unique_slug(instance, source_text, fallback_prefix):
    """Generate a unique slug for a model instance, handling collisions and non-ASCII titles."""
    base = slugify(source_text) or f'{fallback_prefix}-{uuid.uuid4().hex[:8]}'
    max_len = instance._meta.get_field('slug').max_length
    base = base[:max_len]
    candidate = base
    counter = 2
    model_cls = instance.__class__
    while model_cls.objects.filter(slug=candidate).exclude(pk=instance.pk).exists():
        suffix = f'-{counter}'
        candidate = f'{base[: max_len - len(suffix)]}{suffix}'
        counter += 1
    return candidate


class Category(models.Model):
    """Subject category for organizing PDF books."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'categories'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(self, self.name, 'category')
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Book(models.Model):
    """A downloadable PDF book managed through the admin portal."""

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    author = models.CharField(max_length=255)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='books',
    )
    description = models.TextField(blank=True)
    published_year = models.PositiveIntegerField(null=True, blank=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    pdf_file = models.FileField(
        upload_to='pdfs/%Y/%m/',
        validators=[validate_pdf_file],
    )
    cover_image = models.ImageField(
        upload_to='covers/%Y/%m/',
        blank=True,
        null=True,
        validators=[validate_cover_image],
    )
    file_size_bytes = models.PositiveBigIntegerField(default=0, editable=False)
    download_count = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True, db_index=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_books',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(self, self.title, 'book')
        if self.pdf_file:
            try:
                self.file_size_bytes = self.pdf_file.size
            except (OSError, ValueError):
                pass
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('library:book_detail', kwargs={'slug': self.slug})

    @property
    def pdf_filename(self):
        """Return a clean download filename ending in .pdf."""
        clean_title = slugify(self.title) or Path(self.pdf_file.name).stem
        return f'{clean_title}.pdf'

    @property
    def file_size_display(self):
        """Format file_size_bytes into a human-readable string."""
        size = float(self.file_size_bytes or 0)
        for unit in ('B', 'KB', 'MB', 'GB'):
            if size < 1024.0 or unit == 'GB':
                return f'{int(size)} {unit}' if unit == 'B' else f'{size:.1f} {unit}'
            size /= 1024.0
        return '0 B'

    def __str__(self):
        return f'{self.title} — {self.author}'


class DailyPageView(models.Model):
    """Aggregate public page views by date and page without storing visitor identity."""

    view_date = models.DateField(db_index=True)
    page_key = models.CharField(max_length=100)
    book = models.ForeignKey(
        Book,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='daily_page_views',
    )
    view_count = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['view_date', 'page_key'],
                name='daily_page_view_unique_day_key',
            ),
        ]
        ordering = ['-view_date', '-view_count']


@receiver(post_delete, sender=Book)
def delete_book_files_on_remove(sender, instance, **kwargs):
    """Remove stored PDF and cover image files from media storage when a Book is deleted."""
    if instance.pdf_file:
        instance.pdf_file.close()
        instance.pdf_file.delete(save=False)
    if instance.cover_image:
        instance.cover_image.close()
        instance.cover_image.delete(save=False)
