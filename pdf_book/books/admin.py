"""Django Admin registrations for Category and Book."""

from django.contrib import admin

from .models import Book, Category


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'created_at')
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'author',
        'category',
        'file_size_display',
        'download_count',
        'is_published',
        'created_at',
    )
    list_filter = ('is_published', 'category', 'created_at')
    search_fields = ('title', 'author', 'description')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('file_size_bytes', 'download_count', 'created_at', 'updated_at')
