"""Forms for uploading and managing PDF books and categories in the admin portal."""

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Book, Category


class BookUploadForm(forms.ModelForm):
    """Form for creating and editing PDF books with optional inline category creation."""

    new_category = forms.CharField(
        max_length=100,
        required=False,
        label=_('Or create a new category'),
        help_text=_('Optional. Leave blank to use the selected category above.'),
    )

    class Meta:
        model = Book
        fields = [
            'title',
            'author',
            'category',
            'published_year',
            'page_count',
            'description',
            'pdf_file',
            'cover_image',
            'is_published',
        ]
        widgets = {
            'title': forms.TextInput(attrs={
                'autocomplete': 'off',
                'placeholder': _('e.g., Clean Architecture'),
            }),
            'author': forms.TextInput(attrs={
                'autocomplete': 'off',
                'placeholder': _('e.g., Robert C. Martin'),
            }),
            'published_year': forms.NumberInput(attrs={
                'min': '1450',
                'max': '2100',
                'inputmode': 'numeric',
                'placeholder': '2026',
            }),
            'page_count': forms.NumberInput(attrs={
                'min': '1',
                'max': '50000',
                'inputmode': 'numeric',
                'placeholder': '320',
            }),
            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': _('Brief summary of what readers will learn from this PDF book...'),
            }),
            'pdf_file': forms.ClearableFileInput(attrs={
                'accept': 'application/pdf,.pdf',
            }),
            'cover_image': forms.FileInput(attrs={
                'accept': 'image/png,image/jpeg,image/webp',
            }),
        }
        labels = {
            'title': _('Title'),
            'author': _('Author'),
            'category': _('Category'),
            'published_year': _('Published year'),
            'page_count': _('Page count'),
            'description': _('Description'),
            'is_published': _('Publish immediately on the public library'),
            'pdf_file': _('PDF Book File (.pdf)'),
            'cover_image': _('Cover Image'),
        }
        help_texts = {
            'pdf_file': _('PDF format only, up to 100 MB.'),
            'cover_image': _('Required PNG, JPG, or WebP cover image (up to 10 MB).'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].empty_label = _('— Uncategorized —')
        self.fields['new_category'].widget.attrs.update({
            'placeholder': _('e.g., Software Engineering'),
            'autocomplete': 'off',
        })
        if self.instance and self.instance.pk:
            self.fields['pdf_file'].required = False
        self.fields['cover_image'].required = not bool(
            self.instance and self.instance.cover_image
        )

    def save(self, commit=True):
        book = super().save(commit=False)
        new_cat_name = self.cleaned_data.get('new_category', '').strip()
        if new_cat_name:
            category, _ = Category.objects.get_or_create(
                name__iexact=new_cat_name,
                defaults={'name': new_cat_name},
            )
            book.category = category
        if commit:
            book.save()
        return book


class CategoryForm(forms.ModelForm):
    """Form for adding a new book category."""

    class Meta:
        model = Category
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': _('e.g., Computer Science'),
                'autocomplete': 'off',
            }),
            'description': forms.Textarea(attrs={
                'rows': 2,
                'placeholder': _('Optional short description for this category'),
            }),
        }
        labels = {
            'name': _('Category Name'),
            'description': _('Description'),
        }
